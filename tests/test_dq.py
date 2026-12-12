"""Unit tests for scripts/dq.py, scripts/run_dq.py and scripts/ops_log.py (no warehouse needed)."""

import pathlib
from datetime import datetime

import pytest

import dq
import ops_log
import run_dq
import run_sql
import run_step

MANIFEST = {
    "files": {
        "directory/fips=51/year=2015": {
            "dataset": "directory",
            "file": "ccd/directory/fips=51/year=2015/part.jsonl",
            "rows": 3,
            "sha256": "aaa",
            "fetched_at": "2026-11-25T13:59:29+00:00",
        },
        "enrollment/fips=51/year=2015": {
            "dataset": "enrollment",
            "file": "ccd/enrollment/fips=51/year=2015/part.jsonl",
            "rows": 5,
            "sha256": "bbb",
            "fetched_at": "2026-11-26T01:00:00+00:00",
        },
        "directory/fips=51/year=2025": {"dataset": "directory", "file": None, "rows": 0, "fetched_at": None},
    }
}


# ---------------------------------------------------------------- grading


@pytest.mark.parametrize(
    "observed, fail_above, warn_above, expected",
    [
        (0, 0, None, "pass"),
        (1, 0, None, "fail"),
        (0.5, 1.0, 0.0, "warn"),
        (1.0, 1.0, 0.0, "warn"),  # equal to the fail limit is not above it
        (1.5, 1.0, 0.0, "fail"),
        (11, None, 11, "pass"),
        (12, None, 11, "warn"),  # a warn-only rule never fails
        (10**9, None, 11, "warn"),
        (None, 0, None, "fail"),  # a measurement that could not be taken fails
        (None, None, 11, "fail"),
    ],
)
def test_grade(observed, fail_above, warn_above, expected):
    assert dq.grade(observed, fail_above, warn_above) == expected


def test_worst_status():
    assert dq.worst(["pass", "warn", "pass"]) == "warn"
    assert dq.worst(["warn", "fail", "pass"]) == "fail"
    assert dq.worst([]) == "pass"


# ---------------------------------------------------------------- rule sets


def all_rules(prefix=""):
    return (
        dq.build_rules("bronze", prefix, manifest=MANIFEST)
        + dq.build_rules("silver", prefix)
        + dq.build_rules("gold", prefix, years=[2015, 2016])
    )


def test_rule_ids_are_unique_and_named_by_layer():
    rules = all_rules()
    ids = [r.rule_id for r in rules]
    assert len(ids) == len(set(ids))
    assert all(r.rule_id.startswith(r.layer + ".") for r in rules)


def test_rule_counts_per_layer():
    assert len(dq.build_rules("bronze", manifest=MANIFEST)) == 9  # Urban's 8 tables (D-043) + the ledger rule
    assert len(dq.build_rules("silver")) == 95  # D-043: 13 balanced tables, 2 derived, 5 neighborhood rules
    assert len(dq.build_rules("gold", years=[2015])) == 47
    assert len(dq.build_rules("gold", years=[2023, 2024])) == 46  # no MEPS after 2022 (D-042)


def test_every_rule_can_fail_or_warn():
    for rule in all_rules():
        assert rule.fail_above is not None or rule.warn_above is not None, rule.rule_id


def test_only_the_known_swings_rule_is_warn_only():
    warn_only = [r.rule_id for r in all_rules() if r.fail_above is None]
    assert warn_only == ["gold.district_large_swings"]


def test_missing_inputs_are_refused():
    with pytest.raises(ValueError):
        dq.build_rules("bronze")
    with pytest.raises(ValueError):
        dq.build_rules("gold")
    with pytest.raises(ValueError):
        dq.build_rules("platinum")


def test_prefix_reaches_every_query():
    """With a prefix, no rule may read an unprefixed real table."""
    seen = []

    def query(sql):
        seen.append(sql)
        return [[0]]

    for rule in all_rules("test_"):
        try:
            rule.measure(query)
        except (ValueError, TypeError):
            pass  # rules that need richer rows than [[0]]; their SQL is still captured
    assert seen
    for sql in seen:
        unprefixed = run_sql.LAYER_NAME.findall(sql.replace("test_", "zz"))
        assert not unprefixed, sql
    assert any("table_schema = 'test_gold'" in sql for sql in seen)
    assert any("source_table = 'test_bronze.ccd_enrollment'" in sql for sql in seen)


def test_bronze_rule_counts_file_problems():
    rule = dq.build_rules("bronze", manifest=MANIFEST)[0]  # ccd_directory
    good = [["dbfs:/Volumes/c/bronze/raw/urban/ccd/directory/fips=51/year=2015/part.jsonl", "3"]]
    assert rule.measure(lambda sql: good)[0] == 0
    half = [["dbfs:/Volumes/c/bronze/raw/urban/ccd/directory/fips=51/year=2015/part.jsonl", "2"]]
    observed, detail = rule.measure(lambda sql: half)
    assert observed == 1 and "row count differs" in detail


def test_years_rule_names_the_missing_years():
    rules = dq.build_rules("gold", years=[2015, 2016, 2017])
    rule = next(r for r in rules if r.rule_id == "gold.years_present")
    observed, detail = rule.measure(lambda sql: [["51", "2015"], ["51", "2017"]])
    assert observed == 1 and "51 2016" in detail


def test_years_rule_checks_every_requested_state():
    # a state that is missing entirely is caught, not just a missing year of a state that is there
    rules = dq.build_rules("gold", years=[2015, 2016], states=[51, 24, 11])
    rule = next(r for r in rules if r.rule_id == "gold.years_present")
    rows = [["51", "2015"], ["51", "2016"], ["24", "2015"], ["24", "2016"]]
    observed, detail = rule.measure(lambda sql: rows)
    assert observed == 2 and "11 2015" in detail and "11 2016" in detail


def test_gap_rule_joins_districts_to_their_own_state():
    rules = dq.build_rules("gold", years=[2024], states=[51, 11])
    rule = next(r for r in rules if r.rule_id == "gold.district_vs_state_gap")
    seen = []

    def query(sql):
        seen.append(sql)
        return [["51", "2024", "1000000", "999900"], ["11", "2024", "100000", "99830"]]

    observed, detail = rule.measure(query)
    assert "d.state_fips = s.state_fips" in seen[0]
    assert observed == 0 and "11: 0.170%" in detail


# ---------------------------------------------------------------- run_dq


def test_a_check_that_raises_is_a_fail_not_a_crash():
    def broken(query):
        raise RuntimeError("table not found")

    rule = dq.Rule("silver.x", "silver", "silver.t", "d", broken)
    observed, status, detail = run_dq.evaluate(rule, lambda sql: [])
    assert (observed, status) == (None, "fail") and "table not found" in detail


def test_format_line_shows_limits():
    rule = dq.Rule("gold.y", "gold", "gold.t", "d", lambda q: (0, ""), fail_above=10, warn_above=5)
    assert "(warn>5, fail>10)" in run_dq.format_line(rule, 3.49, "pass", "")


# ---------------------------------------------------------------- run_sql.redirect


def test_redirect_prefixes_layer_names_only():
    sql = "INSERT INTO silver.x SELECT * FROM bronze.y JOIN gold.z JOIN ops.w JOIN information_schema.columns"
    assert run_sql.redirect(sql, "test_") == (
        "INSERT INTO test_silver.x SELECT * FROM test_bronze.y JOIN test_gold.z JOIN test_ops.w "
        "JOIN information_schema.columns"
    )


def test_redirect_is_idempotent_and_off_by_default():
    sql = "SELECT * FROM test_silver.x, silver.y"
    assert run_sql.redirect(sql, "") == sql
    once = run_sql.redirect("SELECT * FROM silver.y", "test_")
    assert run_sql.redirect(once, "test_") == once


def test_redirect_leaves_volume_paths_alone():
    sql = "COPY INTO bronze.t FROM '/Volumes/workspace/bronze/raw/urban/ccd/x/'"
    assert run_sql.redirect(sql, "test_") == (
        "COPY INTO test_bronze.t FROM '/Volumes/workspace/bronze/raw/urban/ccd/x/'"
    )


# ---------------------------------------------------------------- ops_log


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, "NULL"),
        (True, "true"),
        (42, "42"),
        (3.5, "3.5"),
        (float("nan"), "NULL"),
        (datetime(2026, 12, 2, 9, 5, 7), "TIMESTAMP '2026-12-02 09:05:07'"),
        ("plain", "'plain'"),
        # Databricks reads 'It''s' in a SELECT or INSERT as 'It' 's' = "Its", so quotes are backslash-escaped
        ("division's", "'division\\'s'"),
        ("a\\b", "'a\\\\b'"),
    ],
)
def test_sql_literal(value, expected):
    assert ops_log.sql_literal(value) == expected


def test_long_text_is_cut():
    assert len(ops_log.sql_literal("x" * 5000)) == ops_log.MAX_TEXT + 2


def test_insert_statement_fills_missing_columns_with_null():
    sql = ops_log.run_log_statement({"run_id": "r1", "step": "silver", "rows_in": 10}, "test_")
    assert sql.startswith("INSERT INTO test_ops.run_log (run_id, step, started_at,")
    assert "('r1', 'silver', NULL, NULL, NULL, 10, NULL, NULL, NULL, NULL, NULL)" in sql


def test_dq_insert_has_one_values_row_per_result():
    sql = ops_log.dq_results_statement([{"rule_id": "a"}, {"rule_id": "b"}])
    assert sql.count("\n(") == 2 and "ops.dq_results" in sql


def test_insert_with_no_rows_is_refused():
    with pytest.raises(ValueError):
        ops_log.dq_results_statement([])


# ---------------------------------------------------------------- run_step


def test_pulled_on_is_the_latest_fetch_date():
    assert run_step.pulled_on(MANIFEST) == "2026-11-26"


def test_manifest_rows_skip_empty_pulls():
    assert run_step.manifest_rows(MANIFEST) == 8


def test_steps_run_the_repo_sql_in_order():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    names = [p.name for p in run_step.sql_files(root, "silver")]
    assert names == sorted(names) and names[0] == "005_quarantine.sql"


# ---------------------------------------------------------------- compare_tables


def test_load_time_columns_are_left_out_of_fingerprints():
    import compare_tables as ct

    cols = ["ncessch", "year", "_ingested_at", "_source_file", "quarantined_at", "reason"]
    assert ct.kept_columns(cols) == ["ncessch", "year", "reason"]


def test_compare_reports_differences_and_missing_tables():
    import compare_tables as ct

    left = {"a": (10, "123"), "b": (5, "9"), "c": (1, "1")}
    right = {"a": (10, "123"), "b": (5, "8"), "d": (1, "1")}
    problems = ct.compare(left, right)
    assert len(problems) == 3
    assert problems[0].startswith("b:") and "missing on the right" in problems[1]
    assert ct.compare(left, dict(left)) == []


def test_gold_rules_can_check_the_staged_build():
    """D-035: check_gold runs on gold_next before anything is published."""
    staged = dq.build_rules("gold", years=[2015], gold_schema="gold_next")
    assert len(staged) == len(dq.build_rules("gold", years=[2015]))
    assert all(r.table.startswith("gold_next.") for r in staged)
    assert {r.rule_id for r in staged} == {r.rule_id for r in dq.build_rules("gold", years=[2015])}


# ---------------------------------------------------------------- school measures (D-042)


def test_meps_coverage_checks_each_state_up_to_the_last_meps_year():
    rules = dq.build_rules("gold", years=[2021, 2022, 2023], states=[51, 11])
    rule = next(r for r in rules if r.rule_id == "gold.meps_coverage")
    seen = []
    rule.measure(lambda sql: seen.append(sql) or [[0]])
    assert "(51, 2021), (51, 2022), (11, 2021), (11, 2022)" in seen[0]
    assert "2023" not in seen[0].split("AS want")[0]
    assert rule.fail_above == dq.KNOWN_LOW_MEPS_COVERAGE


def test_measure_rules_fail_on_a_new_case_beyond_the_known_ones():
    rules = {r.rule_id: r for r in dq.build_rules("gold", years=[2015])}
    assert rules["gold.students_per_teacher_suspect"].fail_above == dq.KNOWN_SUSPECT_RATIOS
    assert rules["gold.districts_without_teachers"].fail_above == dq.KNOWN_DISTRICTS_WITHOUT_TEACHERS
    assert rules["gold.saipe_matches_district_type"].fail_above == 0
    assert rules["gold.measures_rows_match"].fail_above == 0


def test_saipe_rule_requires_regular_districts_to_have_it_and_charters_not():
    rules = {r.rule_id: r for r in dq.build_rules("gold", years=[2015])}
    seen = []
    rules["gold.saipe_matches_district_type"].measure(lambda sql: seen.append(sql) or [[0]])
    assert "(district_type = 'Regular') <> (saipe_child_poverty_pct IS NOT NULL)" in seen[0]


def test_location_rule_counts_schools_without_coordinates():
    rule = next(r for r in dq.build_rules("silver") if r.rule_id == "silver.school_location_in_states")
    seen = []
    rule.measure(lambda sql: seen.append(sql) or [[0]])
    assert "latitude IS NULL OR longitude IS NULL" in seen[0]  # NOT (NULL BETWEEN ...) would miss them
    assert rule.fail_above == dq.KNOWN_SCHOOLS_WITHOUT_COORDINATES


def test_bronze_rules_follow_the_manifest_sources_and_their_keys():  # D-043
    manifest = {
        "sources": ["census"],
        "files": {
            "census/zcta_state_2010/part.jsonl": {
                "dataset": "zcta_state_2010",
                "file": "census/zcta_state_2010/part.jsonl",
                "rows": 5,
                "sha256": "h",
            }
        },
    }
    rules = {r.rule_id: r for r in dq.build_rules("bronze", "v2_", manifest)}
    assert "bronze.manifest_match.ccd_directory" not in rules
    rule = rules["bronze.manifest_match.census_zcta_state_2010"]
    loaded = [["dbfs:/Volumes/w/v2_bronze/raw/census/zcta_state_2010/part.jsonl", 5]]
    assert rule.measure(lambda sql: loaded)[0] == 0
    assert rule.measure(lambda sql: [[loaded[0][0], 4]])[0] == 1
    assert rules["bronze.manifest_match.acs_zcta"].measure(lambda sql: [])[0] == 0  # no files, none expected


def test_bronze_sql_runs_urban_first_then_each_source_folder():
    root = pathlib.Path(__file__).resolve().parent.parent
    order = [
        (source, path.parent.name)
        for source, path in run_step.bronze_sql(root, ["urban", "census", "zillow"])
    ]
    assert order[0] == ("urban", "bronze") and order[-1] == ("zillow", "zillow")
    assert {source for source, _ in order} == {"urban", "census", "zillow"}
    assert all(folder == ("bronze" if source == "urban" else source) for source, folder in order)


def test_known_quarantined_rows_are_allowed_only_for_their_table():
    rules = {r.rule_id: r for r in dq.build_rules("silver")}

    def sql_of(rule):
        seen = []
        rule.measure(lambda sql: seen.append(sql) or [[0]])
        return seen[0]

    hrsa = rules["silver.quarantine_share.hrsa_zip_zcta"]
    assert "- 3, 0)" in sql_of(hrsa) and "3 known" in hrsa.description
    assert "- 0, 0)" in sql_of(rules["silver.quarantine_share.meps"])
