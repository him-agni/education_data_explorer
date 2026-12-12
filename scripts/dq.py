"""Data-quality rules for every layer, and the pure logic that grades a measured value.

Each rule measures one number (usually a count of bad rows or years) and compares it with two limits:
    observed > fail_above  -> fail   the job stops before the next layer is built
    observed > warn_above  -> warn   recorded in ops.dq_results, the job goes on
    otherwise              -> pass
A rule whose measurement cannot be taken (None, for example the query errored) fails, so a broken check can
never pass silently. Limits and their reasons are in docs/decision_log.md (D-020).

Rules are built from the same constants the earlier check scripts used (check_bronze, check_silver,
check_gold), so there is one definition of "what is checked". Table names take an optional schema prefix
so the rules can run against scratch schemas (test_bronze, ...).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

import bronze_ledger
import check_bronze
import check_gold
import check_silver

Query = Callable[[str], list[list]]  # runs one SELECT, returns its rows
Measure = Callable[[Query], tuple[float | None, str]]  # returns (observed value, detail)

STATUSES = ("pass", "warn", "fail")


@dataclass(frozen=True)
class Rule:
    rule_id: str
    layer: str
    table: str
    description: str
    measure: Measure
    fail_above: float | None = 0.0
    warn_above: float | None = None


def grade(observed: float | None, fail_above: float | None, warn_above: float | None) -> str:
    """pass, warn or fail for one measured value."""
    if observed is None:
        return "fail"
    if fail_above is not None and observed > fail_above:
        return "fail"
    if warn_above is not None and observed > warn_above:
        return "warn"
    return "pass"


def worst(statuses: list[str]) -> str:
    """The most severe status in a list (pass when the list is empty)."""
    return max(statuses, key=STATUSES.index, default="pass")


def qualify(name: str, prefix: str) -> str:
    """'silver.enrollment' -> 'test_silver.enrollment' for prefix 'test_'. Works for bare schema names too."""
    return f"{prefix}{name}"


def number(query: Query, sql: str) -> float | None:
    rows = query(sql)
    if not rows or rows[0][0] is None:
        return None
    return float(rows[0][0])


def count_rule(rule_id, layer, table, description, sql, fail_above=0.0, warn_above=None, detail="") -> Rule:
    """A rule whose measurement is a single SELECT returning one number."""

    def measure(query: Query):
        return number(query, sql), detail

    return Rule(rule_id, layer, table, description, measure, fail_above, warn_above)


def short(name: str) -> str:
    """'silver.enrollment_total' -> 'enrollment_total' (for rule IDs)."""
    return name.split(".", 1)[1]


# ---------------------------------------------------------------- bronze


def bronze_rules(prefix: str, manifest: dict) -> list[Rule]:
    """Rules for the bronze tables of the manifest's sources (check_bronze.load_manifests; default Urban)."""
    rules = []
    for table in check_bronze.tables_for(manifest.get("sources", ["urban"])):
        name = qualify(table, prefix)
        spec = check_bronze.BRONZE[table]

        def measure(query: Query, name=name, dataset=spec.dataset, source=spec.source):
            expected = check_bronze.expected_counts(manifest, dataset)
            rows = query(f"SELECT _source_file, COUNT(*) FROM {name} GROUP BY _source_file")
            loaded = {check_bronze.relative_file_key(path, source): int(count) for path, count in rows}
            problems = check_bronze.compare_counts(expected, loaded)
            if problems:
                return float(len(problems)), "; ".join(problems[:5])
            return 0.0, f"{len(loaded)} files, {sum(loaded.values())} rows, all equal to the manifest"

        rules.append(
            Rule(
                f"bronze.manifest_match.{short(table)}",
                "bronze",
                name,
                "Rows per raw file in bronze equal the pull manifest (files with a problem)",
                measure,
            )
        )

    ledger = qualify(bronze_ledger.LEDGER_TABLE, prefix)

    def ledger_measure(query: Query):
        files = bronze_ledger.manifest_files(manifest)
        loaded = {path: sha for path, sha in query(bronze_ledger.ledger_query(ledger))}
        stale = bronze_ledger.mismatched_files(files, loaded)
        if stale:
            return float(len(stale)), "loaded checksum differs from the manifest: " + "; ".join(stale[:5])
        return 0.0, f"all {len(files)} files loaded with the manifest's checksum"

    rules.append(
        Rule(
            "bronze.checksums_match_manifest",
            "bronze",
            ledger,
            "Every manifest file is in bronze with the same content (files whose checksum differs)",
            ledger_measure,
        )
    )
    return rules


# ---------------------------------------------------------------- silver

# Percent of a bronze table's rows that may be quarantined. Real Virginia data quarantines 0 rows, so any
# rejection is worth a look (warn); more than 1% means the source changed shape (fail).
QUARANTINE_WARN_PCT = 0.0
QUARANTINE_FAIL_PCT = 1.0
# Rows known to be quarantined, per bronze table; only rows beyond these count. HRSA's spreadsheet repeats
# 3 rows exactly (ZIPs 42223 TN, 57638 SD, 65761 MO), which silver quarantines as duplicates (D-043).
KNOWN_QUARANTINED = {"bronze.hrsa_zip_zcta": 3}

# Percent of school totals with no reported enrollment, worst year. Observed: 0.80% (2022, 15 of 1,884).
MISSING_TOTAL_WARN_PCT = 1.0
MISSING_TOTAL_FAIL_PCT = 5.0

# A box around Virginia, Maryland and DC (latitude from, to; longitude from, to). A school outside it has
# wrong coordinates. 7 school-years have none: DC and Virginia schools listed the year before they opened
# (D-042).
STATES_BOX = (36.5, 39.8, -83.7, -75.0)
KNOWN_SCHOOLS_WITHOUT_COORDINATES = 7

# School-years whose race groups do not add up to the total. 8 are known (D-041): DC 2019-20, at the
# all-grades level only, where Urban's race groups exceed the total by 1 or 2 students (9 in all; the grades
# match). They are a source quirk and left as delivered. A new mismatch fails.
KNOWN_RACE_SUM_MISMATCHES = 8


# Census 2010 and 2020 resident population of each state (official counts). The block tables must match.
STATE_POPULATION = {
    2010: {11: 601_723, 24: 5_773_552, 51: 8_001_024},
    2020: {11: 689_545, 24: 6_177_224, 51: 8_631_393},
}
# Residents the 2010-to-2020 ZIP area weights leave out: 8 in 2010 blocks in neighbor states and 7 in 2020
# blocks with no ZIP area (D-043). A larger gap means blocks were lost.
CROSSWALK_LEFT_OUT_FAIL = 100.0
SHARE_TOLERANCE = 1e-6  # the shares of a ZIP area add up to 1 within rounding


def silver_rules(prefix: str) -> list[Rule]:
    q = lambda name: qualify(name, prefix)  # noqa: E731
    quarantine = q("silver.quarantine")
    rules = []

    for bronze, (silvers, source) in check_silver.BALANCES.items():

        def measure(query: Query, bronze=bronze, silvers=silvers, source=source):
            b = int(number(query, f"SELECT COUNT(*) FROM {q(bronze)}"))
            s = sum(int(number(query, f"SELECT COUNT(*) FROM {q(t)}")) for t in silvers)
            n = int(number(query, f"SELECT COUNT(*) FROM {quarantine} WHERE source_table = '{q(source)}'"))
            problem = check_silver.balance_problem(b, s, n)
            return float(abs(b - s - n)), problem or f"{b} bronze = {s} silver + {n} quarantined"

        rules.append(
            Rule(
                f"silver.balance.{short(bronze)}",
                "silver",
                q(bronze),
                "Bronze rows = silver rows + quarantined rows (rows unaccounted for)",
                measure,
            )
        )

        rules.append(
            count_rule(
                f"silver.quarantine_share.{short(bronze)}",
                "silver",
                q(bronze),
                "Percent of bronze rows rejected into quarantine"
                + (f", beyond {KNOWN_QUARANTINED[bronze]} known" if bronze in KNOWN_QUARANTINED else ""),
                f"SELECT 100.0 * GREATEST("
                f"(SELECT COUNT(*) FROM {quarantine} WHERE source_table = '{q(source)}')"
                f" - {KNOWN_QUARANTINED.get(bronze, 0)}, 0)"
                f" / GREATEST((SELECT COUNT(*) FROM {q(bronze)}), 1)",
                fail_above=QUARANTINE_FAIL_PCT,
                warn_above=QUARANTINE_WARN_PCT,
            )
        )

    for table, cols in check_silver.KEYS.items():
        key = ", ".join(cols)
        rules.append(
            count_rule(
                f"silver.unique_key.{short(table)}",
                "silver",
                q(table),
                f"No duplicate ({key}) keys",
                f"SELECT COUNT(*) FROM (SELECT {key} FROM {q(table)} GROUP BY {key} HAVING COUNT(*) > 1)",
            )
        )

    by_table: dict[str, list[tuple[str, int]]] = {}
    for table, column, length in check_silver.ID_LENGTHS:
        by_table.setdefault(table, []).append((column, length))
    for table, checks in by_table.items():
        bad = " OR ".join(f"{c} IS NULL OR length({c}) <> {n}" for c, n in checks)
        rules.append(
            count_rule(
                f"silver.id_length.{short(table)}",
                "silver",
                q(table),
                "IDs are present and exactly 12 (school) or 7 (district) characters (bad rows)",
                f"SELECT COUNT(*) FROM {q(table)} WHERE {bad}",
            )
        )

    rules.append(
        count_rule(
            "silver.grades_sum_to_total",
            "silver",
            q("silver.enrollment"),
            "Grades other than adult education add up to the total, per state (state-years that differ)",
            f"""SELECT COUNT(*) FROM
                (SELECT state_fips, year, SUM(enrollment) AS s FROM {q("silver.enrollment")}
                 WHERE grade_code <> 14 GROUP BY state_fips, year) AS g
                FULL JOIN (SELECT state_fips, year, SUM(total_enrollment) AS s
                           FROM {q("silver.enrollment_total")} GROUP BY state_fips, year) AS t
                  ON g.state_fips = t.state_fips AND g.year = t.year
                WHERE NOT (g.s <=> t.s)""",
        )
    )
    rules.append(
        count_rule(
            "silver.races_sum_to_total",
            "silver",
            q("silver.enrollment_race"),
            "Race groups add up to the total, school by school and grade by grade (rows that differ). "
            "All grades: "
            "the school total without adult education, which DC's race breakdown leaves out "
            f"(D-041; fail above {KNOWN_RACE_SUM_MISMATCHES} known)",
            f"""WITH r AS (SELECT ncessch, year, grade_code, SUM(enrollment) AS s
                           FROM {q("silver.enrollment_race")} GROUP BY ncessch, year, grade_code),
                expected AS (
                  SELECT ncessch, year, grade_code, total_enrollment
                  FROM {q("silver.enrollment_race_total")} WHERE grade_code <> 99
                  UNION ALL
                  SELECT t.ncessch, t.year, 99, t.total_enrollment
                  FROM {q("silver.enrollment_total")} AS t
                  JOIN {q("silver.enrollment_race_total")} AS rt
                    ON rt.ncessch = t.ncessch AND rt.year = t.year AND rt.grade_code = 99)
                SELECT COUNT(*) FROM expected AS t
                LEFT JOIN r ON r.ncessch = t.ncessch AND r.year = t.year AND r.grade_code = t.grade_code
                WHERE NOT (r.s <=> t.total_enrollment)""",
            fail_above=KNOWN_RACE_SUM_MISMATCHES,
        )
    )
    rules.append(
        count_rule(
            "silver.race_total_matches_grade_total",
            "silver",
            q("silver.enrollment_race_total"),
            "Race-endpoint total equals Urban's grade-endpoint total, school by school "
            "(school-years that differ)",
            f"""SELECT COUNT(*)
                FROM (SELECT * FROM {q("silver.enrollment_race_total")} WHERE grade_code = 99) AS r
                FULL JOIN {q("silver.enrollment_total")} AS t ON r.ncessch = t.ncessch AND r.year = t.year
                WHERE NOT (r.total_enrollment <=> t.reported_total_enrollment)""",
        )
    )
    rules.append(
        count_rule(
            "silver.race_grade_totals_match_grades",
            "silver",
            q("silver.enrollment_race_total"),
            "Each grade's race-endpoint total equals that grade's enrollment, per school (rows that differ)",
            f"""SELECT COUNT(*)
                FROM (SELECT * FROM {q("silver.enrollment_race_total")} WHERE grade_code <> 99) AS r
                FULL JOIN {q("silver.enrollment")} AS e
                  ON r.ncessch = e.ncessch AND r.year = e.year AND r.grade_code = e.grade_code
                WHERE NOT (r.total_enrollment <=> e.enrollment)""",
        )
    )
    rules.append(
        count_rule(
            "silver.missing_total_share",
            "silver",
            q("silver.enrollment_total"),
            "Percent of schools with no reported total enrollment, worst year",
            f"""SELECT MAX(pct) FROM (
                  SELECT 100.0 * COUNT_IF(enrollment_status <> 'reported') / COUNT(*) AS pct
                  FROM {q("silver.enrollment_total")} GROUP BY year)""",
            fail_above=MISSING_TOTAL_FAIL_PCT,
            warn_above=MISSING_TOTAL_WARN_PCT,
        )
    )
    saipe = q("silver.district_saipe")
    rules.append(
        count_rule(
            "silver.saipe_counts_present",
            "silver",
            saipe,
            "Every SAIPE row has its children and children-in-poverty counts (rows without, D-042)",
            f"SELECT COUNT(*) FROM {saipe} WHERE children_5_17 IS NULL OR children_5_17_poverty IS NULL",
        )
    )
    rules.append(
        count_rule(
            "silver.saipe_areas_have_a_district",
            "silver",
            saipe,
            "Every SAIPE area is a school district or is listed in saipe_area_district "
            "(area-years without, D-042)",
            f"""SELECT COUNT(*) FROM {saipe} AS s
                LEFT JOIN {q("silver.district_year")} AS d
                  ON d.leaid = s.leaid AND d.year = s.year AND d.is_school_district
                LEFT JOIN {q("silver.saipe_area_district")} AS m ON m.saipe_leaid = s.leaid
                WHERE d.leaid IS NULL AND m.saipe_leaid IS NULL""",
        )
    )
    school = q("silver.school_year")
    rules.append(
        count_rule(
            "silver.school_location_in_states",
            "silver",
            school,
            "School coordinates fall inside Virginia, Maryland and DC, and every school has a ZIP "
            "(school-years outside or without, D-042)",
            f"""SELECT COUNT(*) FROM {school}
                WHERE zip IS NULL OR latitude IS NULL OR longitude IS NULL
                   OR NOT (latitude BETWEEN {STATES_BOX[0]} AND {STATES_BOX[1]}
                           AND longitude BETWEEN {STATES_BOX[2]} AND {STATES_BOX[3]})""",
            fail_above=float(KNOWN_SCHOOLS_WITHOUT_COORDINATES),
        )
    )
    rules.extend(neighborhood_silver_rules(q))
    return rules


def neighborhood_silver_rules(q) -> list[Rule]:
    """The neighborhood layer's silver rules (D-043)."""
    crosswalk = q("silver.zcta_crosswalk_2010_2020")
    expected = " UNION ALL ".join(
        f"SELECT {year} AS year, {state} AS state_fips, {people} AS people"
        for year, states in STATE_POPULATION.items()
        for state, people in states.items()
    )
    tracts = " UNION ALL ".join(
        f"SELECT tract_geoid, '{period}' AS period FROM {q(table)}"
        for table, period in (
            ("silver.school_tract_2010", "2015-2019"),
            ("silver.school_tract_2020", "2020-2024"),
            ("silver.school_tract_2024", "2020-2024"),
        )
    )
    return [
        count_rule(
            "silver.block_population_matches_census",
            "silver",
            q("silver.census_block_2020"),
            "The block tables add up to each state's official 2010 and 2020 population "
            "(state-years that differ)",
            f"""SELECT COUNT(*) FROM ({expected}) AS e
                LEFT JOIN (SELECT 2010 AS year, state_fips, SUM(population_2010) AS people
                           FROM {q("silver.census_block_2010")} GROUP BY state_fips
                           UNION ALL
                           SELECT 2020, state_fips, SUM(population_2020)
                           FROM {q("silver.census_block_2020")} GROUP BY state_fips) AS b
                  ON b.year = e.year AND b.state_fips = e.state_fips
                WHERE b.people IS NULL OR b.people <> e.people""",
        ),
        count_rule(
            "silver.crosswalk_shares_add_up",
            "silver",
            crosswalk,
            "Each ZIP area's shares in the 2010-to-2020 weights add up to 1 (ZIP areas that don't)",
            f"""SELECT
                  (SELECT COUNT(*) FROM (SELECT zcta_2010 FROM {crosswalk} GROUP BY zcta_2010
                                         HAVING abs(SUM(share_of_2010) - 1) > {SHARE_TOLERANCE}))
                + (SELECT COUNT(*) FROM (SELECT zcta_2020 FROM {crosswalk} GROUP BY zcta_2020
                                         HAVING abs(SUM(share_of_2020) - 1) > {SHARE_TOLERANCE}))""",
        ),
        count_rule(
            "silver.crosswalk_keeps_residents",
            "silver",
            crosswalk,
            "The 2010-to-2020 ZIP area weights hold every 2020 resident of DC, MD and VA "
            "(residents left out; 15 known)",
            f"""SELECT abs((SELECT SUM(population_2020) FROM {q("silver.census_block_2020")})
                         - (SELECT SUM(population_2020) FROM {crosswalk}))""",
            fail_above=CROSSWALK_LEFT_OUT_FAIL,
        ),
        count_rule(
            "silver.school_tracts_have_acs",
            "silver",
            q("silver.acs_tract"),
            "Every school's tract has an ACS poverty estimate for its period (school-year rows without)",
            f"""SELECT COUNT(*) FROM ({tracts}) AS s
                LEFT ANTI JOIN {q("silver.acs_tract")} AS a
                  ON a.tract_geoid = s.tract_geoid AND a.period = s.period""",
        ),
        count_rule(
            "silver.zillow_values_readable",
            "silver",
            q("silver.zillow_zip"),
            "Every Zillow monthly value is a positive number (values that are not)",
            f"SELECT coalesce(SUM(unreadable_values), 0) FROM {q('silver.zillow_zip')}",
        ),
    ]


# ---------------------------------------------------------------- gold

# Statewide enrollment change from the year before, in percent (absolute). Observed: at most 3.49% (2020, the
# pandemic year). A real statewide change above 10% in one year would be unheard of, so it means a lost or
# doubled load.
STATE_CHANGE_WARN_PCT = 5.0
STATE_CHANGE_FAIL_PCT = 10.0

# Regular district-years with a 15% or larger one-year swing. 11 are known and explained as source issues
# (D-015, data dictionary), all in Virginia; Maryland has none. A new one is worth a look but is not an
# error, so this rule only warns. DC's charter districts are left out: they are small and open, grow and
# close often (105 swings in 2015-2024), so they would drown the signal (D-041).
KNOWN_LARGE_SWINGS = 11


# Race by grade matched exactly in silver on the first load (0 of 106,548 school-grades differ, D-033), so the
# gold sums must match exactly too, apart from known DC source quirks (D-041), which stay as delivered:
#   - DC 2019-20: 9 students in the race data have "grade not specified" (999) and no grade row, so race rows
#     exceed the total in 3 district-years (DCPS by 7, Paul PCS and Stokes PCS by 1). Same quirk as
#     KNOWN_RACE_SUM_MISMATCHES in silver.
#   - The Next Step PCS 2015-16: its total is "not applicable", so 4 all-grades race groups are empty while
#     the same groups by grade are 0.
# A new mismatch fails.
KNOWN_DC_2019_RACE_DISTRICT_YEARS = 3
GRADE_RACE_MISMATCH_FAIL = float(KNOWN_DC_2019_RACE_DISTRICT_YEARS)
GRADE_RACE_MISMATCH_WARN = None
RACE_TOTAL_MISMATCH_FAIL = 4.0
RACE_TOTAL_MISMATCH_WARN = None

# School measures (D-042).
# Students per teacher outside 5 to 30 comes from a misreported teacher count. Known: 11 small DC charter
# district-years and Radford City (Virginia) 2022. Kept and flagged (students_per_teacher_suspect); a new one
# fails.
KNOWN_SUSPECT_RATIOS = 12
# District-years with students but no teacher count (or 0): 25 DC charter districts in 2016-17 and Charlotte
# County (Virginia) 2021-22. A new gap fails.
KNOWN_DISTRICTS_WITHOUT_TEACHERS = 26
# MEPS ends with school year 2022-23 (Urban's metadata). Each state-year up to then must have an estimate for
# at least MEPS_MIN_COVERAGE_PCT of its students. Known below it: Virginia 2020-21 (87.7%), when Virginia
# reported no free-lunch counts.
MEPS_LAST_YEAR = 2022
MEPS_MIN_COVERAGE_PCT = 98.0
KNOWN_LOW_MEPS_COVERAGE = 1

# Neighborhood layer (D-044).
DMV_JURISDICTIONS = 23
# School-years with students whose ZIP code has no ZIP area in DC, MD or VA, in percent, the largest of the
# three states. Observed: Virginia 0.18% (34 of 18,616), Maryland 0.01%, DC 0.
UNMATCHED_SCHOOLS_WARN_PCT = 0.5
UNMATCHED_SCHOOLS_FAIL_PCT = 1.0
# Each state and period: the share of 2020 residents living in ZIP areas with a Zillow value. Observed: 98.0%
# to 99.3% (the rest is PO-box and government ZIP areas and Zillow gaps).
ZILLOW_MIN_RESIDENT_PCT = 97.0
# Share of estimates flagged unreliable, in percent, the larger of the two periods. Observed: ZIP areas 8.1%
# and 11.4% (income, rent, home value and poverty), school tracts 7.1% and 12.1%. A jump past 30% means a
# margin of error formula broke.
UNRELIABLE_WARN_PCT = 15.0
UNRELIABLE_FAIL_PCT = 30.0
# 2020 ZIP areas in DC, MD and VA whose boundary changed (under 95% of residents in the same-code 2010 ZIP
# area). Fixed by the 2010 and 2020 Census, so any other number means the weights or the geography changed.
KNOWN_BOUNDARY_CHANGES = 446


def gold_rules(
    prefix: str, years: list[int], gold_schema: str = "gold", states: list[int] | None = None
) -> list[Rule]:
    """Gold rules. gold_schema="gold_next" checks the staged build before it is published (D-035). states are
    the state FIPS codes every year must be present for (default: Virginia only, as in v1)."""
    states = states or [51]
    q = lambda name: qualify(re.sub(r"^gold\b", gold_schema, name), prefix)  # noqa: E731
    rules = []

    for table, cols in check_gold.KEYS.items():
        schema, name = table.split(".")
        rules.append(
            count_rule(
                f"gold.comments.{name}",
                "gold",
                q(table),
                "Every column has a comment (columns without one)",
                "SELECT COUNT(*) FROM information_schema.columns "
                f"WHERE table_schema = '{q(schema)}' AND table_name = '{name}' "
                "AND (comment IS NULL OR trim(comment) = '')",
            )
        )
        key = ", ".join(cols)
        rules.append(
            count_rule(
                f"gold.primary_key.{name}",
                "gold",
                q(table),
                f"({key}) is unique and declared as the primary key (duplicates, plus 1 if undeclared)",
                f"""SELECT
                      (SELECT COUNT(*) FROM (SELECT {key} FROM {q(table)} GROUP BY {key} HAVING COUNT(*) > 1))
                    + (SELECT CASE WHEN COUNT(*) = 1 THEN 0 ELSE 1 END
                       FROM information_schema.table_constraints
                       WHERE table_schema = '{q(schema)}' AND table_name = '{name}'
                         AND constraint_type = 'PRIMARY KEY')""",
            )
        )

    district = q("gold.district_year_enrollment")
    for label, table in [("grade", "gold.district_year_grade"), ("race", "gold.district_year_demographics")]:
        rules.append(
            count_rule(
                f"gold.{label}_rows_sum_to_district",
                "gold",
                q(table),
                f"{label.capitalize()} rows add up to the district total (district-years that differ)",
                f"""WITH parts AS (SELECT leaid, school_year, SUM(enrollment) AS total FROM {q(table)}
                                   GROUP BY leaid, school_year)
                    SELECT COUNT(*) FROM {district} AS d
                    LEFT JOIN parts AS p ON p.leaid = d.leaid AND p.school_year = d.school_year
                    WHERE NOT (p.total <=> d.total_enrollment)""",
                # race: the known DC 2019-20 quirk (KNOWN_DC_2019_RACE_DISTRICT_YEARS); grades match exactly
                fail_above=float(KNOWN_DC_2019_RACE_DISTRICT_YEARS) if label == "race" else 0.0,
            )
        )

    # Race by grade (D-033) against the two tables it splits: each grade's race rows against the grade total,
    # and each race group over all grades against its all-grades count. Limits set from the first load.
    grade_race = q("gold.district_year_grade_demographics")
    rules.append(
        count_rule(
            "gold.grade_race_rows_sum_to_grade",
            "gold",
            grade_race,
            "Race rows of one grade add up to that grade's enrollment (district-year-grades that differ)",
            f"""WITH parts AS (SELECT leaid, school_year, grade_code, SUM(enrollment) AS total
                               FROM {grade_race} GROUP BY leaid, school_year, grade_code)
                SELECT COUNT(*) FROM {q("gold.district_year_grade")} AS g
                FULL OUTER JOIN parts AS p
                  ON p.leaid = g.leaid AND p.school_year = g.school_year AND p.grade_code = g.grade_code
                WHERE NOT (p.total <=> g.enrollment)""",
            fail_above=GRADE_RACE_MISMATCH_FAIL,
            warn_above=GRADE_RACE_MISMATCH_WARN,
        )
    )
    rules.append(
        count_rule(
            "gold.grade_race_rows_sum_to_race_total",
            "gold",
            grade_race,
            "A race group summed over grades equals its all-grades count (district-year-races that differ)",
            f"""WITH parts AS (SELECT leaid, school_year, race_code, SUM(enrollment) AS total
                               FROM {grade_race} GROUP BY leaid, school_year, race_code)
                SELECT COUNT(*) FROM {q("gold.district_year_demographics")} AS d
                FULL OUTER JOIN parts AS p
                  ON p.leaid = d.leaid AND p.school_year = d.school_year AND p.race_code = d.race_code
                WHERE NOT (p.total <=> d.enrollment)""",
            fail_above=RACE_TOTAL_MISMATCH_FAIL,
            warn_above=RACE_TOTAL_MISMATCH_WARN,
        )
    )

    state = q("gold.state_year_enrollment")

    def gap_measure(query: Query):
        rows = [
            (int(f), int(y), int(s), int(d))
            for f, y, s, d in query(
                "SELECT s.state_fips, s.school_year, s.total_enrollment, SUM(d.total_enrollment) "
                f"FROM {state} AS s JOIN {district} AS d "
                "ON d.state_fips = s.state_fips AND d.school_year = s.school_year "
                "GROUP BY s.state_fips, s.school_year, s.total_enrollment ORDER BY 1, 2"
            )
        ]
        problems = check_gold.gap_problems(rows)
        largest = {}
        for f, _, s, d in rows:
            largest[f] = max(largest.get(f, 0.0), check_gold.percent_gap(s, d))
        summary = ", ".join(f"{f}: {g:.3f}%" for f, g in sorted(largest.items()))
        detail = (
            "; ".join(problems) if problems else f"{len(rows)} state-years, largest gap per state {summary}"
        )
        return float(len(problems)), detail

    rules.append(
        Rule(
            "gold.district_vs_state_gap",
            "gold",
            district,
            "Each state's district total is within its limit of the state total (state-years outside)",
            gap_measure,
        )
    )
    rules.append(
        count_rule(
            "gold.one_name_per_district",
            "gold",
            district,
            "One district name per district ID (IDs with more than one)",
            f"SELECT COUNT(*) FROM (SELECT leaid FROM {district} GROUP BY leaid "
            "HAVING COUNT(DISTINCT district_name) > 1)",
        )
    )

    def years_measure(query: Query):
        present = {
            (int(f), int(y)) for f, y in query(f"SELECT DISTINCT state_fips, school_year FROM {state}")
        }
        missing = [f"{f} {y}" for f in states for y in years if (f, y) not in present]
        if missing:
            return float(len(missing)), "missing: " + ", ".join(missing)
        return 0.0, f"all {len(years)} years present for {len(states)} states ({min(years)}-{max(years)})"

    rules.append(
        Rule(
            "gold.years_present",
            "gold",
            state,
            "Every requested state and year has a statewide total (state-years missing)",
            years_measure,
        )
    )
    rules.append(
        count_rule(
            "gold.state_change_from_prior_year",
            "gold",
            state,
            "Largest one-year statewide enrollment change, in percent (absolute)",
            f"SELECT COALESCE(MAX(ABS(pct_change_from_prior_year)), 0) FROM {state}",
            fail_above=STATE_CHANGE_FAIL_PCT,
            warn_above=STATE_CHANGE_WARN_PCT,
        )
    )
    rules.append(
        count_rule(
            "gold.district_large_swings",
            "gold",
            district,
            "Regular district-years with a 15% or larger one-year swing "
            f"(warn above {KNOWN_LARGE_SWINGS} known)",
            f"SELECT COUNT(*) FROM {district} WHERE large_swing_flag AND district_type = 'Regular'",
            fail_above=None,
            warn_above=KNOWN_LARGE_SWINGS,
        )
    )
    rules.extend(measure_rules(q, years, states))
    rules.extend(neighborhood_gold_rules(q))
    return rules


def measure_rules(q, years: list[int], states: list[int]) -> list[Rule]:
    """Gold rules for teachers, students per teacher, SAIPE and MEPS (D-042)."""
    district = q("gold.district_year_enrollment")
    measures = q("gold.district_year_measures")
    schools = q("gold.school_year_measures")
    profile = q("gold.school_year_profile")
    rules = [
        count_rule(
            "gold.measures_rows_match",
            "gold",
            measures,
            "The measure tables have exactly the rows of the tables they extend (rows that differ)",
            f"""SELECT ABS((SELECT COUNT(*) FROM {measures}) - (SELECT COUNT(*) FROM {district}))
                     + ABS((SELECT COUNT(*) FROM {schools}) - (SELECT COUNT(*) FROM {profile}))""",
        ),
        count_rule(
            "gold.students_per_teacher_suspect",
            "gold",
            measures,
            "District-years with students per teacher outside 5 to 30 "
            f"(fail above {KNOWN_SUSPECT_RATIOS} known)",
            f"SELECT COUNT(*) FROM {measures} WHERE students_per_teacher_suspect",
            fail_above=float(KNOWN_SUSPECT_RATIOS),
        ),
        count_rule(
            "gold.districts_without_teachers",
            "gold",
            measures,
            "District-years with students but no teacher count "
            f"(fail above {KNOWN_DISTRICTS_WITHOUT_TEACHERS} known)",
            f"SELECT COUNT(*) FROM {measures} WHERE total_enrollment > 0 AND teachers_fte IS NULL",
            fail_above=float(KNOWN_DISTRICTS_WITHOUT_TEACHERS),
        ),
        count_rule(
            "gold.saipe_matches_district_type",
            "gold",
            measures,
            "Every regular district has SAIPE child poverty and no charter district has it "
            "(district-years that break this)",
            f"""SELECT COUNT(*) FROM {measures}
                WHERE (district_type = 'Regular') <> (saipe_child_poverty_pct IS NOT NULL)""",
        ),
    ]
    meps_years = [y for y in years if y <= MEPS_LAST_YEAR]
    if meps_years:
        pairs = ", ".join(f"({f}, {y})" for f in states for y in meps_years)
        rules.append(
            count_rule(
                "gold.meps_coverage",
                "gold",
                schools,
                f"State-years up to {MEPS_LAST_YEAR} where schools with an MEPS estimate hold under "
                f"{MEPS_MIN_COVERAGE_PCT:g}% of students (fail above {KNOWN_LOW_MEPS_COVERAGE} known)",
                f"""SELECT COUNT(*) FROM (VALUES {pairs}) AS want(state_fips, school_year)
                    LEFT JOIN (
                      SELECT state_fips, school_year,
                        100.0 * SUM(CASE WHEN meps_poverty_pct IS NOT NULL THEN total_enrollment END)
                          / SUM(total_enrollment) AS covered
                      FROM {schools} GROUP BY state_fips, school_year
                    ) AS c ON c.state_fips = want.state_fips AND c.school_year = want.school_year
                    WHERE NOT COALESCE(c.covered, 0) >= {MEPS_MIN_COVERAGE_PCT}""",
                fail_above=float(KNOWN_LOW_MEPS_COVERAGE),
            )
        )
    return rules


def neighborhood_gold_rules(q) -> list[Rule]:
    """Gold rules for the neighborhood layer (D-044)."""
    jurisdictions = q("gold.dmv_jurisdiction")
    schools = q("gold.school_neighborhood_poverty")
    areas = q("gold.area_profile")
    profile = q("gold.school_year_profile")
    percents = ["poverty", "owner_occupied", "renter_occupied"]
    percents += ["white_nh", "black_nh", "asian_nh", "hispanic", "other_or_multiple_nh"]
    medians = ["median_household_income", "median_gross_rent", "median_home_value"]
    out_of_range = " OR ".join(
        [f"NOT {p}_pct BETWEEN 0 AND 100 OR {p}_pct_moe < 0" for p in percents]
        + [f"{m} <= 0 OR {m}_moe < 0" for m in medians]
        + [
            "NOT zillow_home_value BETWEEN 10000 AND 10000000",
            "NOT dmv_resident_share BETWEEN 0 AND 1",
            "NOT meps_poverty_pct_avg BETWEEN 0 AND 100",
            "NOT tract_poverty_pct_avg BETWEEN 0 AND 100",
            "students_per_year < 0",
        ]
        + [f"NOT students_{g}_pct BETWEEN 0 AND 100" for g in ("white", "black", "hispanic", "asian")]
        + ["NOT students_other_or_multiple_pct BETWEEN 0 AND 100"]
    )
    rated = [*medians, "poverty"]
    unreliable = " + ".join(f"COUNT(CASE WHEN {r}_reliability = 'unreliable' THEN 1 END)" for r in rated)
    estimated = " + ".join(f"COUNT(CASE WHEN {r}_reliability <> 'no_estimate' THEN 1 END)" for r in rated)
    return [
        count_rule(
            "gold.dmv_jurisdictions_complete",
            "gold",
            jurisdictions,
            f"The DMV region has its {DMV_JURISDICTIONS} jurisdictions, each named and served by a district "
            "(jurisdictions missing, extra or incomplete)",
            f"""SELECT ABS(COUNT(*) - {DMV_JURISDICTIONS})
                     + COUNT(CASE WHEN jurisdiction_name IS NULL OR districts = 0 THEN 1 END)
                FROM {jurisdictions}""",
        ),
        count_rule(
            "gold.school_neighborhood_rows",
            "gold",
            schools,
            "One neighborhood row per school and period in gold.school_year_profile, each with a tract "
            "(rows missing, extra or without a tract)",
            f"""SELECT ABS((SELECT COUNT(*) FROM {schools})
                         - (SELECT COUNT(DISTINCT ncessch, school_year <= 2019) FROM {profile}
                            WHERE school_year BETWEEN 2015 AND 2024))
                     + (SELECT COUNT(*) FROM {schools} WHERE tract_geoid IS NULL)""",
        ),
        count_rule(
            "gold.area_profile_rows",
            "gold",
            areas,
            "Two rows (periods) per ZIP area of DC, MD and VA (rows that differ)",
            f"""SELECT ABS((SELECT COUNT(*) FROM {areas})
                         - 2 * (SELECT COUNT(*) FROM {q("silver.zcta_2020_geography")} WHERE in_study))""",
        ),
        count_rule(
            "gold.schools_without_zip_area",
            "gold",
            areas,
            "School-years with students whose ZIP code has no ZIP area in DC, MD or VA, in percent "
            "(the largest state)",
            f"""SELECT COALESCE(MAX(pct), 0) FROM (
                  SELECT 100.0 * COUNT(CASE WHEN g.zcta IS NULL THEN 1 END) / COUNT(*) AS pct
                  FROM {profile} AS p
                  LEFT JOIN {q("silver.zip_zcta")} AS z ON z.zip = p.zip
                  LEFT JOIN {q("silver.zcta_2020_geography")} AS g ON g.zcta = z.zcta AND g.in_study
                  WHERE p.total_enrollment > 0 AND p.school_year BETWEEN 2015 AND 2024
                  GROUP BY p.state_fips)""",
            fail_above=UNMATCHED_SCHOOLS_FAIL_PCT,
            warn_above=UNMATCHED_SCHOOLS_WARN_PCT,
        ),
        count_rule(
            "gold.zillow_coverage",
            "gold",
            areas,
            f"State-periods where ZIP areas with a Zillow value hold under {ZILLOW_MIN_RESIDENT_PCT:g}% "
            "of residents",
            f"""SELECT COUNT(*) FROM (
                  SELECT state_fips, period FROM {areas} GROUP BY state_fips, period
                  HAVING 100.0 * SUM(CASE WHEN zillow_home_value IS NOT NULL THEN population_2020 ELSE 0 END)
                         / SUM(population_2020) < {ZILLOW_MIN_RESIDENT_PCT})""",
        ),
        count_rule(
            "gold.neighborhood_values_in_range",
            "gold",
            areas,
            "ZIP area values outside their possible range: percents 0 to 100, dollars above 0, margins of "
            "error not negative, Zillow 10,000 to 10,000,000 (rows outside)",
            f"SELECT COUNT(*) FROM {areas} WHERE {out_of_range}",
        ),
        count_rule(
            "gold.area_estimates_unreliable",
            "gold",
            areas,
            "ZIP area income, rent, home value and poverty estimates flagged unreliable, in percent "
            "(the larger period)",
            f"""SELECT COALESCE(MAX(pct), 0) FROM (
                  SELECT 100.0 * ({unreliable}) / ({estimated}) AS pct FROM {areas} GROUP BY period)""",
            fail_above=UNRELIABLE_FAIL_PCT,
            warn_above=UNRELIABLE_WARN_PCT,
        ),
        count_rule(
            "gold.school_tract_poverty_unreliable",
            "gold",
            schools,
            "School tract poverty rates flagged unreliable, in percent (the larger period)",
            f"""SELECT COALESCE(MAX(pct), 0) FROM (
                  SELECT 100.0 * AVG(CASE WHEN tract_poverty_reliability = 'unreliable' THEN 1 ELSE 0 END)
                    AS pct
                  FROM {schools} GROUP BY period)""",
            fail_above=UNRELIABLE_FAIL_PCT,
            warn_above=UNRELIABLE_WARN_PCT,
        ),
        count_rule(
            "gold.zip_area_boundary_changes",
            "gold",
            areas,
            f"ZIP areas whose boundary changed in 2020, distance from the {KNOWN_BOUNDARY_CHANGES} known",
            f"""SELECT ABS(COUNT(*) - {KNOWN_BOUNDARY_CHANGES}) FROM {areas}
                WHERE period = '2020-2024' AND boundary_changed""",
        ),
    ]


# ---------------------------------------------------------------- monitor (daily ops-maintenance job, D-032)

EVENT_RETENTION_DAYS = 90  # questions in ops.app_events are deleted after this (D-032)
BACKUP_EVERY_DAYS = 7
# Tables that cannot be rebuilt from the raw files, plus bronze (the raw rows as delivered). App events are
# left out on purpose: a backup would outlive their retention (D-032). ops_maintenance.py backs these up; the
# monitor rule checks each one's newest snapshot (D-035).
BACKED_UP = ["ops.run_log", "ops.dq_results", "ops.genie_eval_runs", "ops.bronze_loads", *check_bronze.TABLES]
MIN_QUESTIONS_FOR_FAILURE_SHARE = 5  # below this a single failure says little


def backup_age_sql(prefix: str = "") -> str:
    """Days since the newest snapshot of the most out-of-date table in BACKED_UP (D-035).

    Judged per table: one fresh snapshot cannot hide another table's stale or missing backup.
    """
    expected = ", ".join(f"'{qualify(name, prefix).replace('.', '__')}'" for name in BACKED_UP)
    return f"""WITH snapshots AS (
  SELECT regexp_extract(table_name, '^(.*)__[0-9]{{8}}$', 1) AS source, MAX(created) AS newest
  FROM information_schema.tables WHERE table_schema = '{qualify("ops_backup", prefix)}' GROUP BY 1
), expected AS (SELECT explode(array({expected})) AS source)
SELECT MAX(COALESCE(DATEDIFF(current_date(), s.newest), 9999))
FROM expected AS e LEFT JOIN snapshots AS s ON s.source = e.source"""


def monitor_rules(prefix: str = "") -> list[Rule]:
    """Rules about the running system rather than the data: the app's answers in the last 24 hours, the
    retention promise, backups, and the pipeline's health. They run daily; a fail sends the failure email."""
    q = lambda name: qualify(name, prefix)  # noqa: E731
    events, run_log, dq_results = q("ops.app_events"), q("ops.run_log"), q("ops.dq_results")
    last_day = "created_at >= current_timestamp() - INTERVAL 24 HOURS"

    def failure_share(query: Query):
        rows = query(
            f"SELECT COUNT(*), COUNT_IF(outcome IN ('error', 'timeout')) FROM {events} "
            f"WHERE event_type = 'question' AND {last_day}"
        )
        asked, failed = (int(rows[0][0] or 0), int(rows[0][1] or 0)) if rows else (0, 0)
        if asked < MIN_QUESTIONS_FOR_FAILURE_SHARE:
            return 0.0, f"{failed} of {asked} questions failed (too few to judge)"
        return round(100.0 * failed / asked, 1), f"{failed} of {asked} questions failed"

    return [
        Rule(
            "monitor.app_failed_answers_24h",
            "monitor",
            events,
            "Share of app questions in the last 24 hours that Genie failed or timed out on, in percent",
            failure_share,
            fail_above=25.0,
            warn_above=10.0,
        ),
        count_rule(
            "monitor.app_withheld_answers_24h",
            "monitor",
            events,
            "Answers withheld in the last 24 hours because Genie's SQL read outside gold (a security signal)",
            f"SELECT COUNT(*) FROM {events} WHERE outcome = 'withheld' AND {last_day}",
        ),
        count_rule(
            "monitor.app_rate_limited_24h",
            "monitor",
            events,
            "Questions refused by a rate limit in the last 24 hours (unusual load or abuse)",
            f"SELECT COUNT(*) FROM {events} WHERE outcome = 'rate_limited' AND {last_day}",
            fail_above=None,
            warn_above=50,
        ),
        count_rule(
            "monitor.app_events_past_retention",
            "monitor",
            events,
            f"Events older than the {EVENT_RETENTION_DAYS}-day retention period (should be deleted daily)",
            f"SELECT COUNT(*) FROM {events} "
            f"WHERE created_at < current_timestamp() - INTERVAL {EVENT_RETENTION_DAYS + 1} DAYS",
        ),
        count_rule(
            "monitor.days_since_backup",
            "monitor",
            q("ops_backup"),
            "Days since the newest snapshot of the most out-of-date backed-up table "
            f"(every {BACKUP_EVERY_DAYS} days; a table with no snapshot counts as 9999)",
            backup_age_sql(prefix),
            fail_above=BACKUP_EVERY_DAYS + 1,
        ),
        count_rule(
            "monitor.failed_rules_7d",
            "monitor",
            dq_results,
            "Data-quality rules that failed in the last 7 days (each failure already sent an email)",
            f"SELECT COUNT(*) FROM {dq_results} WHERE status = 'fail' AND layer <> 'monitor' "
            "AND checked_at >= current_timestamp() - INTERVAL 7 DAYS",
            fail_above=None,
            warn_above=0,
        ),
        count_rule(
            "monitor.days_since_pipeline_success",
            "monitor",
            run_log,
            "Days since the pipeline last published gold (the source changes about once a year)",
            f"SELECT DATEDIFF(current_date(), MAX(ended_at)) FROM {run_log} "
            "WHERE step = 'publish' AND status = 'succeeded'",  # gold is live only once published (D-035)
            fail_above=None,
            warn_above=400,
        ),
    ]


def build_rules(
    layer: str,
    prefix: str = "",
    manifest: dict | None = None,
    years: list[int] | None = None,
    gold_schema: str = "gold",
    states: list[int] | None = None,
):
    if layer == "monitor":
        return monitor_rules(prefix)
    if layer == "bronze":
        if manifest is None:
            raise ValueError("bronze rules need the pull manifest")
        return bronze_rules(prefix, manifest)
    if layer == "silver":
        return silver_rules(prefix)
    if layer == "gold":
        if not years:
            raise ValueError("gold rules need the list of years")
        return gold_rules(prefix, years, gold_schema, states)
    raise ValueError(f"unknown layer: {layer}")
