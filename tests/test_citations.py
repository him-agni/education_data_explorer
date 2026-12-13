"""Sources named under each answer, and the note on unreliable Census values (v2 Phase 8)."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))

import citations  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]


def test_an_enrollment_answer_cites_the_common_core_of_data():
    sql = "SELECT school_year_label, total_enrollment FROM workspace.gold.district_year_enrollment"
    assert citations.sources_for(sql) == [citations.SOURCES["ccd"]]


def test_a_neighborhood_answer_cites_only_the_sources_its_columns_come_from():
    income = "SELECT period, median_household_income, median_household_income_moe FROM gold.area_profile"
    assert citations.sources_for(income) == [citations.SOURCES["acs"]]
    zillow = "SELECT period, zillow_home_value FROM gold.area_profile WHERE zcta = '20814'"
    assert citations.sources_for(zillow) == [citations.SOURCES["zillow"]]
    both = "SELECT median_home_value, zillow_home_value FROM gold.area_profile"
    assert citations.sources_for(both) == [citations.SOURCES["acs"], citations.SOURCES["zillow"]]


def test_a_table_read_with_no_recognised_column_cites_all_its_sources():
    assert citations.sources_for("SELECT * FROM gold.district_year_measures") == [
        citations.SOURCES["ccd"],
        citations.SOURCES["saipe"],
    ]


def test_sources_follow_a_fixed_order_and_are_not_repeated():
    sql = """
        SELECT s.school_name, s.total_enrollment, m.meps_poverty_pct, n.tract_poverty_pct
        FROM gold.school_year_profile s
        JOIN gold.school_year_measures m USING (ncessch, school_year)
        JOIN gold.school_neighborhood_poverty n USING (ncessch)
    """
    assert citations.sources_for(sql) == [
        citations.SOURCES["ccd"],
        citations.SOURCES["meps"],
        citations.SOURCES["acs"],
    ]


def test_no_sql_or_unknown_tables_cite_nothing():
    assert citations.sources_for("") == []
    assert citations.sources_for(None) == []
    assert citations.sources_for("SELECT 1") == []


def test_every_genie_table_has_sources():
    space = json.loads((REPO / "genie" / "space.json").read_text(encoding="utf-8"))
    names = {t.split(".")[-1] for t in space["tables"]}
    assert names <= set(citations.TABLE_SOURCES)


def test_census_answers_explain_margins_of_error():
    assert citations.census_note(["acs-key-missing"]) is None
    assert "margin of error" in citations.census_note([citations.SOURCES["acs"]])


def test_reliability_note_counts_flagged_census_values():
    columns = ["period", "median_household_income", "median_household_income_reliability"]
    rows = [["2015-2019", 120000, "reliable"], ["2020-2024", 98000, "use_with_caution"]]
    note = citations.reliability_note(columns, rows)
    assert "1 of the Census estimates" in note and "use with caution" in note
    unreliable = [["2020-2024", 50000, "unreliable"]]
    assert "unreliable" in citations.reliability_note(columns, unreliable)
    assert citations.reliability_note(columns, [["2015-2019", 1, "reliable"]]) is None
    assert citations.reliability_note(["period", "zcta"], [["2015-2019", "20814"]]) is None
