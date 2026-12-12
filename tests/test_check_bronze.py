"""Unit tests for scripts/check_bronze.py (the bronze row-count guard). No warehouse needed."""

import check_bronze as cb

MANIFEST = {
    "files": {
        "directory/fips=51/year=2022": {
            "dataset": "directory",
            "file": "ccd/directory/fips=51/year=2022/part.jsonl",
            "rows": 3,
        },
        "directory/fips=51/year=2025": {"dataset": "directory", "file": None, "rows": 0},
        "enrollment/fips=51/year=2022": {
            "dataset": "enrollment",
            "file": "ccd/enrollment/fips=51/year=2022/part.jsonl",
            "rows": 10,
        },
    }
}


def test_relative_file_key_strips_volume_prefix():
    path = "dbfs:/Volumes/workspace/bronze/raw/urban/ccd/directory/fips=51/year=2022/part.jsonl"
    assert cb.relative_file_key(path) == "ccd/directory/fips=51/year=2022/part.jsonl"


def test_relative_file_key_leaves_unknown_paths_alone():
    assert cb.relative_file_key("somewhere/else.jsonl") == "somewhere/else.jsonl"


def test_expected_counts_filters_by_dataset_and_skips_empty_pulls():
    assert cb.expected_counts(MANIFEST, "directory") == {"ccd/directory/fips=51/year=2022/part.jsonl": 3}
    assert cb.expected_counts(MANIFEST, "enrollment") == {"ccd/enrollment/fips=51/year=2022/part.jsonl": 10}


def test_matching_counts_have_no_problems():
    expected = {"a": 3, "b": 5}
    assert cb.compare_counts(expected, {"a": 3, "b": 5}) == []


def test_half_loaded_file_is_reported():
    problems = cb.compare_counts({"a": 100}, {"a": 60})
    assert problems == ["row count differs: a manifest=100 bronze=60"]


def test_missing_file_is_reported():
    problems = cb.compare_counts({"a": 3, "b": 5}, {"a": 3})
    assert len(problems) == 1 and "missing in bronze: b" in problems[0]


def test_unexpected_file_is_reported():
    problems = cb.compare_counts({"a": 3}, {"a": 3, "zzz": 9})
    assert len(problems) == 1 and "in bronze but not in manifest: zzz" in problems[0]


def test_duplicated_load_is_caught_as_count_mismatch():
    # a re-run that appended the same file twice doubles its count
    assert cb.compare_counts({"a": 3}, {"a": 6}) != []


# ---------------------------------------------------------------- several raw sources (D-043)

import json  # noqa: E402
import pathlib  # noqa: E402
import re  # noqa: E402

import pytest  # noqa: E402


def test_parse_sources_orders_and_refuses_unknown_names():
    assert cb.parse_sources("zillow, urban,census") == ["urban", "census", "zillow"]
    for text in ("urban,other", ""):
        with pytest.raises(ValueError):
            cb.parse_sources(text)


def test_registry_sources_and_datasets_are_consistent():
    assert {spec.source for spec in cb.BRONZE.values()} == set(cb.SOURCES)
    datasets = [spec.dataset for spec in cb.BRONZE.values()]
    assert len(datasets) == len(set(datasets))  # the combined manifest is matched by dataset name
    assert cb.tables_for(["hrsa"]) == ["bronze.hrsa_zip_zcta"]
    assert cb.BRONZE["bronze.zillow_zhvi"].fmt == "CSV"


def test_every_bronze_table_has_exactly_one_sql_file_in_its_source_folder():
    root = pathlib.Path(__file__).resolve().parent.parent / "sql" / "bronze"
    for table, spec in cb.BRONZE.items():
        folder = root if spec.source == "urban" else root / spec.source
        creating = [
            p.name
            for p in folder.glob("*.sql")
            if re.search(rf"CREATE TABLE IF NOT EXISTS {table}\b", p.read_text())
        ]
        assert len(creating) == 1, (table, creating)


def test_source_root_is_the_folder_beside_urban():
    assert cb.source_root("/Volumes/w/v2_bronze/raw/urban/", "urban") == "/Volumes/w/v2_bronze/raw/urban"
    assert cb.source_root("/Volumes/w/v2_bronze/raw/urban", "census") == "/Volumes/w/v2_bronze/raw/census"
    with pytest.raises(ValueError):
        cb.source_root("/Volumes/w/bronze/other_root", "census")


def test_ledger_keys_keep_urban_paths_and_prefix_the_others():
    assert (
        cb.ledger_key("urban", "ccd/x/fips=51/year=2015/part.jsonl") == "ccd/x/fips=51/year=2015/part.jsonl"
    )
    assert (
        cb.ledger_key("census", "acs_zcta/period=2015-2019/part.jsonl")
        == "census/acs_zcta/period=2015-2019/part.jsonl"
    )
    assert cb.split_key("census/acs_zcta/part.jsonl") == ("census", "acs_zcta/part.jsonl")
    assert cb.split_key("ccd/x/part.jsonl") == ("urban", "ccd/x/part.jsonl")


def test_relative_file_key_for_another_source():
    path = "dbfs:/Volumes/w/v2_bronze/raw/census/acs_tract/period=2020-2024/fips=11/part.jsonl"
    assert cb.relative_file_key(path, "census") == "census/acs_tract/period=2020-2024/fips=11/part.jsonl"


def write_manifest(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"files": files}), encoding="utf-8")


def test_load_manifests_combines_sources_by_ledger_key(tmp_path):
    write_manifest(
        tmp_path / "urban" / "manifest.json",
        {
            "a": {
                "dataset": "directory",
                "file": "ccd/directory/fips=51/year=2015/part.jsonl",
                "rows": 2,
                "fetched_at": "2026-12-01T10:00:00+00:00",
            },
            "b": {"dataset": "directory", "file": None, "rows": 0, "fetched_at": None},
        },
    )
    write_manifest(
        tmp_path / "zillow" / "manifest.json",
        {
            "zhvi_zip": {
                "dataset": "zhvi_zip",
                "file": "Zip_zhvi_x_month.csv",
                "rows": 9,
                "fetched_at": "2026-12-11T00:00:00+00:00",
            }
        },
    )
    combined = cb.load_manifests(str(tmp_path / "urban" / "manifest.json"), ["urban", "zillow"])
    assert combined["sources"] == ["urban", "zillow"]
    assert combined["pulled_on"] == {"urban": "2026-12-01", "zillow": "2026-12-11"}
    assert cb.expected_counts(combined, "zhvi_zip") == {"zillow/Zip_zhvi_x_month.csv": 9}
    assert cb.expected_counts(combined, "directory") == {"ccd/directory/fips=51/year=2015/part.jsonl": 2}


def test_load_manifests_reads_urban_from_the_given_file_name(tmp_path):
    write_manifest(
        tmp_path / "urban_manifest.json",
        {"a": {"dataset": "d", "file": "f", "rows": 1, "fetched_at": "2026-12-01T00:00:00"}},
    )
    assert (
        cb.load_manifests(str(tmp_path / "urban_manifest.json"), ["urban"])["pulled_on"]["urban"]
        == "2026-12-01"
    )
