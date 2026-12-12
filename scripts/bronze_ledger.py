"""Keep bronze in step with the raw files when the source revises them (D-029).

COPY INTO remembers files by path, so a raw file that is re-pulled with new content under the same name is
skipped. The ledger (ops.bronze_loads) records the checksum of every file loaded into bronze. Each bronze run
compares the manifest with the ledger and classifies every raw file:

    new         not in the ledger and not in bronze: the normal COPY INTO loads it
    unchanged   ledger checksum equals the manifest checksum and bronze holds the manifest's row count
    revised     ledger checksum differs, or the file's bronze rows differ from the manifest (also when the
                ledger says unchanged: rows were lost since, D-035): reload that one file. The file is loaded
                into a staging table first, its row count checked, and only then swapped into bronze in one
                atomic statement (INSERT ... REPLACE WHERE), so a failed reload leaves bronze as it was
    bootstrap   in bronze but not yet in the ledger (loaded before the ledger existed), and its bronze row
                count equals the manifest: record it once as loaded

The planning functions are pure and unit-tested; run_step.py executes the plan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import check_bronze

LEDGER_TABLE = "ops.bronze_loads"
# The only raw paths accepted, per source, relative to the source's folder: a dataset folder, then the file
# inside it. Ledger keys of the other sources carry the source in front (check_bronze.ledger_key, D-043).
RAW_FILES = {
    # pull_urban.output_path: ccd/<dataset>/..., meps/schools/..., saipe/districts/... (D-042),
    # nhgis/census-2010/... and nhgis/census-2020/... (D-043)
    "urban": re.compile(
        r"(?P<folder>(?:ccd/[a-z_]+|meps/schools|saipe/districts|nhgis/census-20[12]0)/)"
        r"(?P<inner>fips=\d{1,2}/year=\d{4}/part\.jsonl)"
    ),
    # pull_census.pulls, and pull_geocode (school_tracts_2024)
    "census": re.compile(
        r"(?P<folder>(?:acs_zcta|acs_tract|blocks_20[12]0|block_rel|zcta_block_2020|zcta_state_20[12]0"
        r"|school_tracts_2024)/)"
        r"(?P<inner>(?:period=\d{4}-\d{4}/)?(?:fips=\d{1,2}/)?part\.jsonl)"
    ),
    "hrsa": re.compile(r"(?P<folder>zip_zcta/)(?P<inner>part\.jsonl)"),  # pull_hrsa
    "zillow": re.compile(r"(?P<folder>)(?P<inner>Zip_zhvi_[A-Za-z0-9_.]+_month\.csv)"),  # by hand
}
FORMAT_OPTIONS = {
    "JSON": "('primitivesAsString' = 'true')",
    "CSV": "('header' = 'true', 'inferSchema' = 'false')",
}


@dataclass
class LoadPlan:
    new: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    revised: list[str] = field(default_factory=list)
    bootstrap: list[str] = field(default_factory=list)


def manifest_files(manifest: dict) -> dict[str, dict]:
    """Relative file path -> {dataset, sha256, rows} for every file the manifest says exists."""
    return {
        entry["file"]: {"dataset": entry["dataset"], "sha256": entry["sha256"], "rows": int(entry["rows"])}
        for entry in manifest["files"].values()
        if entry.get("file")
    }


def plan_loads(files: dict[str, dict], ledger: dict[str, str], bronze_rows: dict[str, int]) -> LoadPlan:
    """Classify each manifest file.

    ledger: path -> last loaded sha256. bronze_rows: path -> rows now in bronze.
    """
    plan = LoadPlan()
    for path in sorted(files):
        info = files[path]
        if path in ledger:
            same = ledger[path] == info["sha256"] and bronze_rows.get(path) == info["rows"]
            target = plan.unchanged if same else plan.revised
        elif path not in bronze_rows:
            target = plan.new
        elif bronze_rows[path] == info["rows"]:
            target = plan.bootstrap
        else:
            target = plan.revised  # loaded before the ledger existed, and bronze no longer matches the file
        target.append(path)
    return plan


def split_path(path: str) -> tuple[str, str]:
    """Split a raw path (a ledger key) into its dataset folder and the path inside it.

    'ccd/enrollment/fips=51/year=2022/part.jsonl' -> ('ccd/enrollment/', 'fips=51/year=2022/part.jsonl')
    'census/acs_zcta/period=2015-2019/part.jsonl' -> ('acs_zcta/', 'period=2015-2019/part.jsonl'): the folder
    is relative to the source's own raw folder.

    The path comes from manifest.json in the Volume and is pasted into SQL, so only the exact layouts that the
    pulls write are accepted (no quotes, spaces or '..' can get through).
    """
    source, file = check_bronze.split_key(path or "")
    match = RAW_FILES[source].fullmatch(file)
    if not match:
        raise ValueError(f"unexpected raw file path: {path!r}")
    return match.group("folder"), match.group("inner")


@dataclass
class Reload:
    """The statements that replace one revised file's rows in bronze, in order (D-035)."""

    stage: list[str]  # an empty staging table shaped like bronze, filled from the one file
    count_sql: str  # rows staged: must equal the manifest before anything in bronze changes
    replace: str  # one atomic statement: the file's old rows out, the staged rows in
    cleanup: str  # drop the staging table (run whatever happened)


def reload_plan(table: str, raw_root: str, path: str, fmt: str = "JSON") -> Reload:
    """Reload one file even though COPY INTO has seen its path, without a moment where its rows are missing.

    raw_root is the configured Urban raw folder (already checked to be a plain /Volumes path); another
    source's folder is the one beside it (D-043). The file is matched by its full path under its source's
    folder, so another raw root can never be touched. fmt is the table's COPY INTO format
    (check_bronze.BRONZE).
    """
    folder, inner = split_path(path)
    source, file = check_bronze.split_key(path)
    root = check_bronze.source_root(raw_root, source)
    staging = f"{table}__reload"
    return Reload(
        stage=[
            f"CREATE OR REPLACE TABLE {staging} LIKE {table}",
            f"""COPY INTO {staging}
FROM (
  SELECT *, _metadata.file_path AS _source_file, current_timestamp() AS _ingested_at
  FROM '{root}/{folder}'
)
FILEFORMAT = {fmt}
FILES = ('{inner}')
FORMAT_OPTIONS {FORMAT_OPTIONS[fmt]}
COPY_OPTIONS ('force' = 'true')""",
        ],
        count_sql=f"SELECT COUNT(*) FROM {staging}",
        replace=(
            f"INSERT INTO {table} REPLACE WHERE endswith(_source_file, '{root}/{file}') "
            f"SELECT * FROM {staging}"
        ),
        cleanup=f"DROP TABLE IF EXISTS {staging}",
    )


def ledger_rows(plan: LoadPlan, files: dict[str, dict], run_id: str, loaded_at) -> list[dict]:
    """Ledger entries to add for this run (new, revised and bootstrap files; unchanged files add nothing)."""
    rows = []
    for action, paths in (("loaded", plan.new), ("reloaded", plan.revised), ("recorded", plan.bootstrap)):
        for path in paths:
            rows.append(
                {
                    "file": path,
                    "dataset": files[path]["dataset"],
                    "sha256": files[path]["sha256"],
                    "rows": files[path]["rows"],
                    "action": action,
                    "run_id": run_id,
                    "loaded_at": loaded_at,
                }
            )
    return rows


def mismatched_files(files: dict[str, dict], ledger: dict[str, str]) -> list[str]:
    """Manifest files whose loaded checksum (per the ledger) is missing or different. Used by the DQ rule."""
    return sorted(path for path, info in files.items() if ledger.get(path) != info["sha256"])


def ledger_query(table: str) -> str:
    """Latest checksum per file from the ledger."""
    return f"SELECT file, max_by(sha256, loaded_at) FROM {table} GROUP BY file"
