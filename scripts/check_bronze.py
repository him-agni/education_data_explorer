"""Check that bronze row counts per source file equal the pull manifest.

This is the cheapest guard against a half-uploaded or half-loaded file.

Usage:
    python scripts/check_bronze.py --manifest manifests/urban_manifest.json
Exit code 0 when every file matches, 1 otherwise.
"""

from __future__ import annotations

import json
import pathlib
import sys
from dataclasses import dataclass

# Raw sources, each a folder of its own beside urban/ with its own manifest.json (D-043):
#   <raw>/urban/   Urban Institute API (scripts/pull_urban.py)
#   <raw>/census/  Census API and files (scripts/pull_census.py)
#   <raw>/hrsa/    HRSA's ZIP crosswalk (scripts/pull_hrsa.py)
#   <raw>/zillow/  Zillow, downloaded by hand (scripts/register_download.py)
SOURCES = ("urban", "census", "hrsa", "zillow")


@dataclass(frozen=True)
class BronzeTable:
    source: str  # the raw folder its files are in
    dataset: str  # the manifest's dataset name (unique across sources)
    fmt: str = "JSON"  # COPY INTO file format


BRONZE = {
    "bronze.ccd_directory": BronzeTable("urban", "directory"),
    "bronze.ccd_district_directory": BronzeTable("urban", "district_directory"),
    "bronze.ccd_enrollment": BronzeTable("urban", "enrollment"),
    "bronze.ccd_enrollment_race": BronzeTable("urban", "enrollment_race"),
    "bronze.meps": BronzeTable("urban", "meps"),  # D-042
    "bronze.saipe": BronzeTable("urban", "saipe"),  # D-042
    # D-043: the neighborhood layer
    "bronze.nhgis_census_2010": BronzeTable("urban", "nhgis_2010"),
    "bronze.nhgis_census_2020": BronzeTable("urban", "nhgis_2020"),
    "bronze.acs_zcta": BronzeTable("census", "acs_zcta"),
    "bronze.acs_tract": BronzeTable("census", "acs_tract"),
    "bronze.census_blocks_2010": BronzeTable("census", "blocks_2010"),
    "bronze.census_blocks_2020": BronzeTable("census", "blocks_2020"),
    "bronze.census_block_rel": BronzeTable("census", "block_rel"),
    "bronze.census_zcta_block_2020": BronzeTable("census", "zcta_block_2020"),
    "bronze.census_zcta_state_2010": BronzeTable("census", "zcta_state_2010"),
    "bronze.census_zcta_state_2020": BronzeTable("census", "zcta_state_2020"),
    "bronze.census_school_tracts_2024": BronzeTable("census", "school_tracts_2024"),
    "bronze.hrsa_zip_zcta": BronzeTable("hrsa", "zip_zcta"),
    "bronze.zillow_zhvi": BronzeTable("zillow", "zhvi_zip", fmt="CSV"),
}
# bronze table -> manifest dataset name
TABLES = {table: spec.dataset for table, spec in BRONZE.items()}


def parse_sources(text: str) -> list[str]:
    """'urban,census' -> ['urban', 'census'], in the order of SOURCES. Unknown names are refused."""
    names = {name.strip() for name in text.split(",") if name.strip()}
    unknown = names - set(SOURCES)
    if unknown or not names:
        raise ValueError(f"unknown or no sources {sorted(unknown)}: choose from {', '.join(SOURCES)}")
    return [source for source in SOURCES if source in names]


def tables_for(sources: list[str]) -> list[str]:
    """The bronze tables loaded from these sources."""
    return [table for table, spec in BRONZE.items() if spec.source in sources]


def source_root(urban_root: str, source: str) -> str:
    """A source's raw folder: urban_root itself, or the folder of that name beside it."""
    root = urban_root.rstrip("/")
    if source == "urban":
        return root
    parent, _, last = root.rpartition("/")
    if last != "urban" or not parent:
        raise ValueError(f"the other sources sit beside a folder named urban; got {urban_root!r}")
    return f"{parent}/{source}"


def ledger_key(source: str, file: str) -> str:
    """A raw file's name in the ledger and the rules: Urban files as before, others under their source."""
    return file if source == "urban" else f"{source}/{file}"


def split_key(key: str) -> tuple[str, str]:
    """'census/acs_zcta/x/part.jsonl' -> ('census', 'acs_zcta/x/part.jsonl'). Urban keys have no prefix."""
    first, _, rest = key.partition("/")
    if first in SOURCES and first != "urban" and rest:
        return first, rest
    return "urban", key


def relative_file_key(source_file: str, source: str = "urban") -> str:
    """'dbfs:/Volumes/c/bronze/raw/urban/ccd/x/fips=51/year=2015/part.jsonl' -> 'ccd/x/fips=51/...'

    For another source the key keeps the source: '.../raw/census/acs_zcta/...' -> 'census/acs_zcta/...'.
    """
    marker = f"/{source}/"
    position = source_file.find(marker)
    if position == -1:
        return source_file
    return ledger_key(source, source_file[position + len(marker) :])


def load_manifests(urban_manifest: str, sources: list[str]) -> dict:
    """One manifest for all the sources, keyed and named by ledger key, with each source's pull date.

    urban_manifest is Urban's manifest file; each other source's manifest.json is in the folder of that
    source's name beside the folder urban_manifest is in.
    """
    combined: dict = {"sources": list(sources), "files": {}, "pulled_on": {}}
    folder = pathlib.Path(urban_manifest).parent.as_posix()
    for source in sources:
        path = (
            pathlib.Path(urban_manifest)
            if source == "urban"
            else pathlib.Path(source_root(folder, source)) / "manifest.json"
        )
        manifest = json.loads(path.read_text(encoding="utf-8"))
        times = [entry["fetched_at"] for entry in manifest["files"].values() if entry.get("fetched_at")]
        if not times:
            raise ValueError(f"{path}: the manifest has no fetch times")
        combined["pulled_on"][source] = max(times)[:10]
        for name, entry in manifest["files"].items():
            if entry.get("file"):
                key = ledger_key(source, entry["file"])
                combined["files"][key] = {**entry, "file": key, "source": source}
            else:  # an empty pull: no file, nothing to load
                combined["files"][f"{source}:{name}"] = {**entry, "source": source}
    return combined


def expected_counts(manifest: dict, dataset: str) -> dict[str, int]:
    """Rows per file the manifest says were pulled for a dataset (empty pulls have no file)."""
    return {
        entry["file"]: int(entry["rows"])
        for entry in manifest["files"].values()
        if entry["dataset"] == dataset and entry["file"]
    }


def compare_counts(expected: dict[str, int], loaded: dict[str, int]) -> list[str]:
    """Return a list of problems (empty when bronze matches the manifest exactly)."""
    problems = []
    for file, rows in sorted(expected.items()):
        if file not in loaded:
            problems.append(f"missing in bronze: {file} (manifest says {rows} rows)")
        elif loaded[file] != rows:
            problems.append(f"row count differs: {file} manifest={rows} bronze={loaded[file]}")
    for file in sorted(set(loaded) - set(expected)):
        problems.append(f"in bronze but not in manifest: {file} ({loaded[file]} rows)")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run the bronze data-quality rules and print them, without recording (scripts/dq.py holds the rules)."""
    import run_dq

    return run_dq.main(["--layer", "bronze", "--no-record", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
