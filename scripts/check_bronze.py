"""Check that bronze row counts per source file equal the pull manifest.

This is the cheapest guard against a half-uploaded or half-loaded file.

Usage:
    python scripts/check_bronze.py --manifest manifests/urban_manifest.json
Exit code 0 when every file matches, 1 otherwise.
"""

from __future__ import annotations

import sys

# bronze table -> manifest dataset name
TABLES = {
    "bronze.ccd_directory": "directory",
    "bronze.ccd_district_directory": "district_directory",
    "bronze.ccd_enrollment": "enrollment",
    "bronze.ccd_enrollment_race": "enrollment_race",
    "bronze.meps": "meps",  # D-042
    "bronze.saipe": "saipe",  # D-042
}


def relative_file_key(source_file: str) -> str:
    """'dbfs:/Volumes/c/bronze/raw/urban/ccd/x/fips=51/year=2015/part.jsonl' -> 'ccd/x/fips=51/...'"""
    marker = "/urban/"
    position = source_file.find(marker)
    if position == -1:
        return source_file
    return source_file[position + len(marker) :]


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
