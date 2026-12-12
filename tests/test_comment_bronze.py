"""Unit tests for scripts/comment_bronze.py (pure comment building)."""

import json

import comment_bronze as cb

LABELS = {"enrollment": "Student enrollment", "year": "Academic year (fall semester)"}


def test_clean_text_removes_html_entities_and_odd_characters():
    assert cb.clean_text("Personnel&mdash;teachers <br/>only") == "Personnel—teachers only"
    assert cb.clean_text("math�science") == "math-science"


def test_build_comment_uses_codebook_label_and_raw_wording():
    text = cb.build_comment("enrollment", LABELS, "2026-11-25")
    assert text == "Student enrollment. Raw string, as delivered by Urban Institute, pulled on 2026-11-25."


def test_build_comment_handles_label_ending_in_period():
    text = cb.build_comment("x", {"x": "Some label."}, "2026-11-25")
    assert text.startswith("Some label. Raw string")


def test_build_comment_for_lineage_columns():
    assert cb.build_comment("_source_file", LABELS, "2026-11-25").startswith("Lineage:")
    assert "loaded into bronze" in cb.build_comment("_ingested_at", LABELS, "2026-11-25")


def test_build_comment_for_unknown_column_says_so():
    text = cb.build_comment("mystery", LABELS, "2026-11-25")
    assert text.startswith("No label in the Urban codebook.")


def test_sql_literal_doubles_quotes():
    assert cb.sql_literal("it's") == "'it''s'"


def test_comment_statement_quotes_identifier_and_text():
    sql = cb.comment_statement("bronze.t", "year", "It's raw")
    assert sql == "ALTER TABLE bronze.t ALTER COLUMN `year` COMMENT 'It''s raw'"


def test_load_labels_reads_results_and_cleans(tmp_path):
    path = tmp_path / "vars.json"
    path.write_text(
        json.dumps({"results": [{"variable": "a", "label": "A&mdash;b"}, {"variable": "b", "label": None}]}),
        encoding="utf-8",
    )
    assert cb.load_labels(path) == {"a": "A—b"}


def test_build_comment_names_each_source():  # D-043
    census = cb.build_comment("B19013_001E", {"B19013_001E": "Median income"}, "2026-12-11", "census")
    assert (
        census == "Median income. Raw string, as delivered by the U.S. Census Bureau, pulled on 2026-12-11."
    )
    assert "downloaded by hand on 2026-12-11" in cb.build_comment("RegionName", {}, "2026-12-11", "zillow")
    assert cb.build_comment("mystery", {}, "2026-12-11", "hrsa").startswith(
        "No label in neighborhood-variables.json."
    )


def test_zillow_month_columns_are_labelled_from_their_names():
    text = cb.build_comment("2019-06-30", {}, "2026-12-11", "zillow")
    assert text.startswith("Zillow Home Value Index for the month ending 2019-06-30")
    assert cb.build_comment("2019-06-30", {}, "2026-12-11", "census").startswith("No label")


def test_all_labels_reads_both_codebooks():
    import pathlib

    labels = cb.all_labels(pathlib.Path(__file__).resolve().parent.parent / "docs" / "codebook")
    assert set(labels) == {"urban", "census", "hrsa", "zillow"}
    assert "tract" in labels["urban"] and "B17001_002M" in labels["census"] and "ZCTA" in labels["hrsa"]
