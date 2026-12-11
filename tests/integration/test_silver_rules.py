"""Integration test: run the REAL silver SQL against scratch schemas holding deliberately bad rows.

The real Virginia data is clean, so its quarantine is empty. This test proves each cleaning rule fires.
It needs a Databricks warehouse, so it is skipped unless RUN_WAREHOUSE_TESTS=1. Run:
    RUN_WAREHOUSE_TESTS=1 DATABRICKS_CONFIG_PROFILE=<profile> python -m pytest tests/integration -q
It creates two schemas with a unique name per run (it_<random>_bronze and _silver) and drops only those,
so it can never remove someone else's scratch work (D-035). The SQL below says test_bronze and test_silver;
scratch() swaps in the run's names.
The real bronze and silver are never touched.
"""

import os
import pathlib
import re
import uuid

import pytest

import run_sql

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUN_WAREHOUSE_TESTS"),
    reason="needs a Databricks warehouse (set RUN_WAREHOUSE_TESTS=1)",
)

CATALOG = os.environ.get("TEST_CATALOG", "workspace")
SQL_DIR = pathlib.Path(__file__).resolve().parents[2] / "sql" / "silver"
SILVER_FILES = [
    "005_quarantine.sql",
    "010_dimensions.sql",
    "020_district_year.sql",
    "030_school_year.sql",
    "040_enrollment.sql",
    "050_enrollment_race.sql",
]
T_NEW, T_OLD = "2026-01-02 00:00:00", "2026-01-01 00:00:00"
RUN = uuid.uuid4().hex[:8]
SCRATCH = {"test_bronze": f"it_{RUN}_bronze", "test_silver": f"it_{RUN}_silver"}


def scratch(sql: str) -> str:
    """This run's own schema names in place of test_bronze and test_silver."""
    for name, unique in SCRATCH.items():
        sql = re.sub(rf"\b{name}\b", unique, sql)
    return sql


@pytest.fixture(scope="module")
def warehouse():
    from databricks.sdk import WorkspaceClient

    profile = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    client = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
    return client, run_sql.find_warehouse(client)


def run(warehouse, sql):
    client, warehouse_id = warehouse
    return run_sql.run_statement(client, warehouse_id, CATALOG, scratch(sql))


def rows(warehouse, sql):
    client, warehouse_id = warehouse
    return run_sql.query_rows(client, warehouse_id, CATALOG, scratch(sql))


def redirect(sql: str) -> str:
    """Point the silver SQL at the scratch schemas (word-boundary match leaves test_* names alone)."""
    sql = re.sub(r"\bbronze\.", "test_bronze.", sql)
    return re.sub(r"\bsilver\.", "test_silver.", sql)


def insert(warehouse, table, columns, values):
    cols = ", ".join(columns)

    def lit(v):
        return "NULL" if v is None else "'" + v.replace("'", "''") + "'"

    tuples = ",\n".join("(" + ", ".join(lit(v) for v in row) + ")" for row in values)
    run(warehouse, f"INSERT INTO test_bronze.{table} ({cols}) VALUES {tuples}")


@pytest.fixture(scope="module")
def built(warehouse):
    created = []
    try:
        for schema in ("test_bronze", "test_silver"):
            run(warehouse, f"CREATE SCHEMA {schema}")  # no IF NOT EXISTS: fails rather than reuse a schema
            created.append(schema)
        for table in ("ccd_directory", "ccd_district_directory", "ccd_enrollment", "ccd_enrollment_race"):
            run(warehouse, f"CREATE TABLE test_bronze.{table} AS SELECT * FROM bronze.{table} WHERE 1 = 0")

        # (ncessch, leaid, year, fips, grade, race, sex, enrollment, file, ingested_at)
        enrollment_cols = [
            "ncessch",
            "leaid",
            "year",
            "fips",
            "grade",
            "race",
            "sex",
            "enrollment",
            "_source_file",
        ]
        ok = ("510000000001", "5100001", "2022", "51")

        def e(n=ok[0], leaid=ok[1], year=ok[2], fips=ok[3], grade="3", race="99", sex="99", enr="10", f="f1"):
            return (n, leaid, year, fips, grade, race, sex, enr, f)

        good = [
            e(),  # E1: kept
            e(grade="4", enr="-1"),  # status missing
            e(grade="5", enr="-2"),  # status not_applicable
            e(grade="6", enr="-3"),  # status suppressed
            e(grade="7", enr=None),  # null -> status missing
            e(grade="99", enr="500"),  # the total row -> enrollment_total
            e(n="10000000001", leaid="100001", fips="1"),  # 11-digit ID: left-padded to 12, state 1 kept
            # A DC-style school with adult education (D-041): its total is the grades without adult education
            e(n="110000000001", leaid="1100001", fips="11", grade="9", enr="20"),
            e(n="110000000001", leaid="1100001", fips="11", grade="14", enr="30"),  # adult education
            e(n="110000000001", leaid="1100001", fips="11", grade="15", enr="5"),  # ungraded: counted
            e(
                n="110000000001", leaid="1100001", fips="11", grade="99", enr="55"
            ),  # Urban's total includes adults
            e(n="510000000003", grade="99", enr="40"),  # no grade detail: Urban's total is kept
        ]
        bad = [
            e(n=None),  # missing_key
            e(year="1999"),  # bad_year
            e(n="ABC"),  # bad_id_format
            e(n="5100000000019"),  # bad_id_format: 13 digits must not be cut to a valid-looking 12 (D-035)
            e(n="240000000001", leaid="2400001"),  # state_mismatch (ID says 24, fips says 51)
            e(grade="77"),  # unknown_grade
            e(race="1"),  # unexpected_breakdown
            e(enr="abc"),  # bad_enrollment_value
            e(enr="-9"),  # unknown_special_value
        ]
        insert(
            warehouse, "ccd_enrollment", [*enrollment_cols, "_ingested_at"], [(*r, T_NEW) for r in good + bad]
        )
        insert(
            warehouse, "ccd_enrollment", [*enrollment_cols, "_ingested_at"], [(*e(enr="99", f="f0"), T_OLD)]
        )
        # duplicate of E1 (older ingest) -> duplicate_loser; the newer value 10 must win

        # Race fixtures. School A reports; school B has a null total, so its zero race rows are not real.
        race_cols = ["ncessch", "leaid", "year", "fips", "grade", "race", "sex", "enrollment", "_source_file"]

        def r(n="510000000001", race="1", enr="6", sex="99", grade="99", f="f1"):
            return (n, "5100001", "2022", "51", grade, race, sex, enr, f)

        race_rows = [
            r(race="1", enr="6"),
            r(race="2", enr="4"),
            r(race="99", enr="10"),
            r(n="510000000002", race="1", enr="0"),  # zero stands in for a missing total
            r(n="510000000002", race="2", enr="0"),
            r(n="510000000002", race="99", enr=None),
            r(race="3", sex="1"),  # unexpected_breakdown
            r(race="77"),  # unknown_race
        ]
        insert(
            warehouse,
            "ccd_enrollment_race",
            [*race_cols, "_ingested_at"],
            [(*row, T_NEW) for row in race_rows],
        )

        directory_cols = [
            "ncessch", "leaid", "year", "fips", "school_status", "school_level", "charter", "enrollment",
            "_source_file",
        ]  # fmt: skip
        d_good = ("510000000001", "5100001", "2022", "51", "1", "1", "1", "-1", "f1")
        insert(warehouse, "ccd_directory", [*directory_cols, "_ingested_at"], [(*d_good, T_NEW)])
        insert(warehouse, "ccd_directory", [*directory_cols, "_ingested_at"], [(*d_good[:-1], "f0", T_OLD)])
        insert(
            warehouse,
            "ccd_directory",
            [*directory_cols, "_ingested_at"],
            [("510000000002", "5100001", "1999", "51", "1", "1", "0", "5", "f1", T_NEW)],
        )

        district_cols = ["leaid", "year", "fips", "agency_type", "_source_file"]
        insert(
            warehouse,
            "ccd_district_directory",
            [*district_cols, "_ingested_at"],
            [
                ("5100001", "2015", "51", "3", "f1", T_NEW),  # supervisory union in 2015
                ("5100001", "2016", "51", "3", "f1", T_NEW),
                ("5100001", "2017", "51", "1", "f1", T_NEW),  # regular district from 2017
                ("5100002", "2017", "51", "4", "f1", T_NEW),  # regional agency, never a district
                ("1100001", "2015", "11", "1", "f1", T_NEW),  # DC charter listed as regular before opening
                ("1100001", "2016", "11", "7", "f1", T_NEW),  # ... and as a charter district since (D-041)
                ("1100002", "2016", "11", "5", "f1", T_NEW),  # state-operated program, never a district
                ("2400001", "2017", "51", "1", "f1", T_NEW),  # state_mismatch
            ],
        )

        client, warehouse_id = warehouse
        for name in SILVER_FILES:
            for statement in run_sql.split_statements((SQL_DIR / name).read_text(encoding="utf-8")):
                run_sql.run_statement(client, warehouse_id, CATALOG, scratch(redirect(statement)))
        yield warehouse
    finally:
        for schema in created:  # only what this run created
            run(warehouse, f"DROP SCHEMA IF EXISTS {schema} CASCADE")


def quarantine_counts(warehouse):
    result = rows(
        warehouse,
        "SELECT source_table, reason, COUNT(*) FROM test_silver.quarantine GROUP BY 1, 2",
    )
    return {(s.split(".")[-1], r): int(c) for s, r, c in result}


def test_enrollment_rows_land_in_quarantine_with_the_right_reason(built):
    counts = quarantine_counts(built)
    for reason in (
        "missing_key",
        "bad_year",
        "bad_id_format",
        "state_mismatch",
        "unknown_grade",
        "unexpected_breakdown",
        "bad_enrollment_value",
        "unknown_special_value",
        "duplicate_loser",
    ):
        expected = 2 if reason == "bad_id_format" else 1  # "ABC" and the 13-digit ID
        assert counts.get(("ccd_enrollment", reason)) == expected, reason


def test_enrollment_balance_bronze_equals_silver_plus_quarantine(built):
    bronze = int(rows(built, "SELECT COUNT(*) FROM test_bronze.ccd_enrollment")[0][0])
    silver = int(rows(built, "SELECT COUNT(*) FROM test_silver.enrollment")[0][0])
    total = int(rows(built, "SELECT COUNT(*) FROM test_silver.enrollment_total")[0][0])
    quarantined = sum(v for (t, _), v in quarantine_counts(built).items() if t == "ccd_enrollment")
    assert bronze == silver + total + quarantined == 22


def test_latest_ingested_duplicate_wins(built):
    result = rows(
        built, "SELECT enrollment FROM test_silver.enrollment WHERE ncessch='510000000001' AND grade_code=3"
    )
    assert result == [["10"]]


def test_special_values_become_null_with_a_status(built):
    result = rows(
        built,
        "SELECT grade_code, enrollment, enrollment_status FROM test_silver.enrollment "
        "WHERE ncessch='510000000001' AND grade_code IN (4,5,6,7) ORDER BY grade_code",
    )
    assert result == [
        ["4", None, "missing"],
        ["5", None, "not_applicable"],
        ["6", None, "suppressed"],
        ["7", None, "missing"],
    ]


def test_total_row_is_kept_apart_from_the_grades(built):
    total = rows(
        built,
        "SELECT total_enrollment, total_source, reported_total_enrollment FROM test_silver.enrollment_total "
        "WHERE ncessch='510000000001'",
    )
    # the school has grade detail, so its total is the sum of its grades (only grade 3 = 10 is reported);
    # Urban's own total row (500) is kept beside it (D-041)
    assert total == [["10", "grades", "500"]]
    grade_99 = rows(built, "SELECT COUNT(*) FROM test_silver.enrollment WHERE grade_code = 99")
    assert grade_99 == [["0"]]


def test_short_ids_are_left_padded(built):
    result = rows(built, "SELECT ncessch, leaid FROM test_silver.enrollment WHERE state_fips = 1")
    assert result == [["010000000001", "0100001"]]


def test_directory_decodes_and_quarantines(built):
    counts = quarantine_counts(built)
    assert counts[("ccd_directory", "duplicate_loser")] == 1
    assert counts[("ccd_directory", "bad_year")] == 1
    result = rows(
        built,
        "SELECT school_level, school_status, is_charter, directory_enrollment, state_name "
        "FROM test_silver.school_year",
    )
    assert result == [["Primary", "Open", "true", None, "Virginia"]]


def test_district_flag_uses_any_year_not_each_year(built):
    result = rows(
        built,
        "SELECT leaid, year, is_school_district, district_type FROM test_silver.district_year ORDER BY 1, 2",
    )
    assert result == [
        ["1100001", "2015", "true", "Charter"],  # type from the latest year, not the pre-opening year
        ["1100001", "2016", "true", "Charter"],
        ["1100002", "2016", "false", None],
        ["5100001", "2015", "true", "Regular"],  # was a supervisory union in 2015, still a district
        ["5100001", "2016", "true", "Regular"],
        ["5100001", "2017", "true", "Regular"],
        ["5100002", "2017", "false", None],
    ]
    assert quarantine_counts(built)[("ccd_district_directory", "state_mismatch")] == 1


def test_race_groups_and_total_are_kept_apart(built):
    groups = rows(
        built,
        "SELECT race, enrollment FROM test_silver.enrollment_race "
        "WHERE ncessch='510000000001' ORDER BY race_code",
    )
    assert groups == [["White", "6"], ["Black", "4"]]
    total = rows(
        built,
        "SELECT total_enrollment FROM test_silver.enrollment_race_total WHERE ncessch='510000000001'",
    )
    assert total == [["10"]]


def test_zero_race_rows_become_missing_when_the_school_total_is_missing(built):
    result = rows(
        built,
        "SELECT race, enrollment, enrollment_status FROM test_silver.enrollment_race "
        "WHERE ncessch='510000000002' ORDER BY race_code",
    )
    assert result == [["White", None, "missing"], ["Black", None, "missing"]]


def test_race_rows_are_quarantined_with_the_right_reason(built):
    counts = quarantine_counts(built)
    assert counts[("ccd_enrollment_race", "unexpected_breakdown")] == 1
    assert counts[("ccd_enrollment_race", "unknown_race")] == 1
    bronze = int(rows(built, "SELECT COUNT(*) FROM test_bronze.ccd_enrollment_race")[0][0])
    silver = int(rows(built, "SELECT COUNT(*) FROM test_silver.enrollment_race")[0][0])
    total = int(rows(built, "SELECT COUNT(*) FROM test_silver.enrollment_race_total")[0][0])
    quarantined = sum(v for (t, _), v in counts.items() if t == "ccd_enrollment_race")
    assert bronze == silver + total + quarantined == 8


def test_an_oversized_id_is_quarantined_not_truncated(built):
    """lpad shortens strings longer than its width; silver checks the raw ID first (D-035)."""
    quarantined = rows(
        built,
        "SELECT reason FROM test_silver.quarantine WHERE ncessch_raw = '5100000000019'",
    )
    assert quarantined == [["bad_id_format"]]
    truncated = rows(
        built, "SELECT COUNT(*) FROM test_silver.enrollment WHERE ncessch = '510000000001' AND grade_code = 3"
    )
    assert truncated == [["1"]]  # only the real E1 row, not a truncated copy


def test_total_leaves_out_adult_education(built):
    result = rows(
        built,
        "SELECT ncessch, total_enrollment, enrollment_status, total_source, adult_education_enrollment, "
        "reported_total_enrollment FROM test_silver.enrollment_total "
        "WHERE ncessch IN ('110000000001', '510000000003') ORDER BY 1",
    )
    assert result == [
        ["110000000001", "25", "reported", "grades", "30", "55"],  # grade 9 + ungraded, not the 30 adults
        ["510000000003", "40", "reported", "reported_total", None, "40"],  # no grade rows: Urban's total
    ]
