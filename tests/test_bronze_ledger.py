"""Unit tests for scripts/bronze_ledger.py: how each raw file is classified and reloaded (D-029)."""

import pytest

import bronze_ledger as bl
import dq

FILES = {
    "ccd/enrollment/fips=51/year=2015/part.jsonl": {"dataset": "enrollment", "sha256": "s15", "rows": 100},
    "ccd/enrollment/fips=51/year=2016/part.jsonl": {
        "dataset": "enrollment",
        "sha256": "s16-new",
        "rows": 100,
    },
    "ccd/enrollment/fips=51/year=2017/part.jsonl": {"dataset": "enrollment", "sha256": "s17", "rows": 100},
    "ccd/directory/fips=51/year=2015/part.jsonl": {"dataset": "directory", "sha256": "d15", "rows": 50},
    "ccd/directory/fips=51/year=2016/part.jsonl": {"dataset": "directory", "sha256": "d16", "rows": 50},
}


def test_manifest_files_skip_empty_pulls():
    manifest = {
        "files": {
            "a": {"file": "ccd/x/fips=51/year=2015/part.jsonl", "dataset": "x", "sha256": "h", "rows": 3},
            "b": {"file": None, "dataset": "x", "sha256": None, "rows": 0},
        }
    }
    assert bl.manifest_files(manifest) == {
        "ccd/x/fips=51/year=2015/part.jsonl": {"dataset": "x", "sha256": "h", "rows": 3}
    }


def test_plan_classifies_every_case():
    ledger = {
        "ccd/enrollment/fips=51/year=2015/part.jsonl": "s15",  # same checksum: unchanged
        "ccd/enrollment/fips=51/year=2016/part.jsonl": "s16-old",  # revised by the source
    }
    bronze = {
        "ccd/enrollment/fips=51/year=2015/part.jsonl": 100,
        "ccd/enrollment/fips=51/year=2016/part.jsonl": 100,
        "ccd/enrollment/fips=51/year=2017/part.jsonl": 100,  # loaded before the ledger, counts match
        "ccd/directory/fips=51/year=2015/part.jsonl": 49,  # loaded before the ledger, half loaded
    }
    plan = bl.plan_loads(FILES, ledger, bronze)
    assert plan.unchanged == ["ccd/enrollment/fips=51/year=2015/part.jsonl"]
    assert plan.revised == [
        "ccd/directory/fips=51/year=2015/part.jsonl",
        "ccd/enrollment/fips=51/year=2016/part.jsonl",
    ]
    assert plan.bootstrap == ["ccd/enrollment/fips=51/year=2017/part.jsonl"]
    assert plan.new == ["ccd/directory/fips=51/year=2016/part.jsonl"]


def test_first_run_everything_is_new():
    plan = bl.plan_loads(FILES, {}, {})
    assert plan.new == sorted(FILES) and not (plan.revised or plan.unchanged or plan.bootstrap)


def test_reload_stages_checks_then_swaps_in_one_statement():
    reload = bl.reload_plan(
        "test_bronze.ccd_enrollment",
        "/Volumes/w/bronze/raw/urban/",
        "ccd/enrollment/fips=51/year=2016/part.jsonl",
    )
    create, copy = reload.stage
    assert (
        create == "CREATE OR REPLACE TABLE test_bronze.ccd_enrollment__reload LIKE test_bronze.ccd_enrollment"
    )
    assert copy.startswith("COPY INTO test_bronze.ccd_enrollment__reload")
    assert "FROM '/Volumes/w/bronze/raw/urban/ccd/enrollment/'" in copy
    assert "FILES = ('fips=51/year=2016/part.jsonl')" in copy and "'force' = 'true'" in copy
    assert reload.count_sql == "SELECT COUNT(*) FROM test_bronze.ccd_enrollment__reload"
    assert reload.replace == (
        "INSERT INTO test_bronze.ccd_enrollment REPLACE WHERE endswith(_source_file, "
        "'/Volumes/w/bronze/raw/urban/ccd/enrollment/fips=51/year=2016/part.jsonl') "
        "SELECT * FROM test_bronze.ccd_enrollment__reload"
    )
    assert reload.cleanup == "DROP TABLE IF EXISTS test_bronze.ccd_enrollment__reload"
    assert not any(
        "DELETE" in s for s in [*reload.stage, reload.replace]
    )  # never a moment with the rows gone


def test_reload_matches_the_configured_raw_root_not_a_fixed_folder():
    reload = bl.reload_plan(
        "bronze.ccd_enrollment", "/Volumes/w/bronze/other_root", "ccd/enrollment/fips=51/year=2016/part.jsonl"
    )
    assert "'/Volumes/w/bronze/other_root/ccd/enrollment/fips=51/year=2016/part.jsonl'" in reload.replace
    assert "/urban/" not in reload.replace


def test_matching_checksum_with_lost_rows_is_revised_not_unchanged():
    path = "ccd/enrollment/fips=51/year=2015/part.jsonl"
    ledger = {path: "s15"}
    assert path in bl.plan_loads({path: FILES[path]}, ledger, {path: 100}).unchanged
    assert path in bl.plan_loads({path: FILES[path]}, ledger, {path: 60}).revised  # rows lost since
    assert path in bl.plan_loads({path: FILES[path]}, ledger, {}).revised  # all rows gone


@pytest.mark.parametrize(
    "path",
    [
        "part.jsonl",
        "ccd/enrollment/fips=51/year=2016/part.jsonl') OR true --",  # the manifest is pasted into SQL
        "ccd/enrollment/fips=51/year=2016/../../../x/part.jsonl",
        "ccd/enrollment/fips=51/year=2016/part 2.jsonl",
        "ccd/Enrollment/fips=51/year=2016/part.jsonl",
        "/ccd/enrollment/fips=51/year=2016/part.jsonl",
    ],
)
def test_unexpected_path_is_refused(path):
    with pytest.raises(ValueError):
        bl.split_path(path)
    with pytest.raises(ValueError):
        bl.reload_plan("bronze.ccd_enrollment", "/Volumes/workspace/bronze/raw/urban", path)


def test_ledger_rows_record_the_manifest_checksum_with_an_action():
    plan = bl.LoadPlan(
        new=["ccd/directory/fips=51/year=2016/part.jsonl"],
        revised=["ccd/enrollment/fips=51/year=2016/part.jsonl"],
        bootstrap=["ccd/enrollment/fips=51/year=2017/part.jsonl"],
        unchanged=["ccd/enrollment/fips=51/year=2015/part.jsonl"],
    )
    rows = bl.ledger_rows(plan, FILES, "run-1", "2026-12-02 12:00:00")
    assert [(r["action"], r["sha256"]) for r in rows] == [
        ("loaded", "d16"),
        ("reloaded", "s16-new"),
        ("recorded", "s17"),
    ]
    assert all(r["run_id"] == "run-1" for r in rows)


def test_mismatched_files_for_the_rule():
    ledger = {path: info["sha256"] for path, info in FILES.items()}
    assert bl.mismatched_files(FILES, ledger) == []
    ledger["ccd/enrollment/fips=51/year=2016/part.jsonl"] = "s16-old"
    del ledger["ccd/directory/fips=51/year=2016/part.jsonl"]
    assert bl.mismatched_files(FILES, ledger) == [
        "ccd/directory/fips=51/year=2016/part.jsonl",
        "ccd/enrollment/fips=51/year=2016/part.jsonl",
    ]


def test_checksum_rule_reads_the_ledger_and_counts_stale_files():
    manifest = {"files": {k: dict(v, file=k) for k, v in FILES.items()}}
    rule = next(
        r
        for r in dq.build_rules("bronze", "test_", manifest)
        if r.rule_id == "bronze.checksums_match_manifest"
    )
    assert rule.table == "test_ops.bronze_loads" and rule.fail_above == 0
    fresh = [[path, info["sha256"]] for path, info in FILES.items()]
    assert rule.measure(lambda sql: fresh)[0] == 0
    stale = [row if "2016" not in row[0] or "directory" in row[0] else [row[0], "old"] for row in fresh]
    observed, detail = rule.measure(lambda sql: stale)
    assert observed == 1 and "enrollment/fips=51/year=2016" in detail


@pytest.mark.parametrize(
    "path, folder",
    [
        ("meps/schools/fips=51/year=2022/part.jsonl", "meps/schools/"),
        ("saipe/districts/fips=11/year=2024/part.jsonl", "saipe/districts/"),
    ],
)
def test_meps_and_saipe_paths_are_accepted(path, folder):  # D-042
    assert bl.split_path(path) == (folder, path[len(folder) :])


@pytest.mark.parametrize(
    "path", ["meps/other/fips=51/year=2022/part.jsonl", "saipe/schools/fips=51/year=2022/part.jsonl"]
)
def test_other_folders_of_the_new_sources_are_refused(path):
    with pytest.raises(ValueError):
        bl.split_path(path)


@pytest.mark.parametrize(
    "path, folder, inner",
    [
        (
            "nhgis/census-2010/fips=51/year=2015/part.jsonl",
            "nhgis/census-2010/",
            "fips=51/year=2015/part.jsonl",
        ),
        ("census/acs_zcta/period=2015-2019/part.jsonl", "acs_zcta/", "period=2015-2019/part.jsonl"),
        (
            "census/acs_tract/period=2020-2024/fips=24/part.jsonl",
            "acs_tract/",
            "period=2020-2024/fips=24/part.jsonl",
        ),
        ("census/block_rel/fips=51/part.jsonl", "block_rel/", "fips=51/part.jsonl"),
        ("census/zcta_state_2010/part.jsonl", "zcta_state_2010/", "part.jsonl"),
        ("hrsa/zip_zcta/part.jsonl", "zip_zcta/", "part.jsonl"),
        (
            "zillow/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv",
            "",
            "Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv",
        ),
    ],
)
def test_paths_of_the_neighborhood_sources_are_accepted(path, folder, inner):  # D-043
    assert bl.split_path(path) == (folder, inner)


@pytest.mark.parametrize(
    "path",
    [
        "census/acs_zcta/period=2015-2019/../../x/part.jsonl",
        "census/other/fips=51/part.jsonl",
        "census/ccd/directory/fips=51/year=2015/part.jsonl",  # an Urban layout under another source
        "hrsa/zip_zcta/part 2.jsonl",
        "zillow/Zip_zhvi_x_month.csv') OR true --",
        "zillow/sub/Zip_zhvi_x_month.csv",
        "acs_zcta/period=2015-2019/part.jsonl",  # a Census file without its source is read as Urban's
    ],
)
def test_unexpected_paths_of_the_neighborhood_sources_are_refused(path):
    with pytest.raises(ValueError):
        bl.split_path(path)


def test_reload_of_another_source_uses_its_folder_beside_urban():
    reload = bl.reload_plan(
        "v2_bronze.acs_tract",
        "/Volumes/w/v2_bronze/raw/urban",
        "census/acs_tract/period=2015-2019/fips=11/part.jsonl",
    )
    copy = reload.stage[1]
    assert "FROM '/Volumes/w/v2_bronze/raw/census/acs_tract/'" in copy
    assert "FILES = ('period=2015-2019/fips=11/part.jsonl')" in copy and "FILEFORMAT = JSON" in copy
    assert "'/Volumes/w/v2_bronze/raw/census/acs_tract/period=2015-2019/fips=11/part.jsonl'" in reload.replace


def test_reload_of_the_zillow_csv_reads_csv_with_its_header():
    name = "Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv"
    reload = bl.reload_plan(
        "v2_bronze.zillow_zhvi", "/Volumes/w/v2_bronze/raw/urban", f"zillow/{name}", "CSV"
    )
    copy = reload.stage[1]
    assert "FROM '/Volumes/w/v2_bronze/raw/zillow/'" in copy and f"FILES = ('{name}')" in copy
    assert "FILEFORMAT = CSV" in copy and "'header' = 'true'" in copy and "primitivesAsString" not in copy
