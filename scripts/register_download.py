"""Record a hand-downloaded raw file in its source folder's manifest.json (D-043).

Some sources may not be pulled by script: Zillow's terms allow its research data to be downloaded in a browser
only (D-040). Such a file is saved into its source folder (for example raw/v2/zillow/), and this script adds
it to the manifest.json beside it, in the same format scripts/pull_urban.py writes: the file's path relative
to the folder, its dataset, rows, bytes, SHA-256 and download date. Bronze checks its row count against the
manifest, and the bronze ledger uses the checksum to notice a re-downloaded file with new content.

Only CSV files with a header row are supported: rows counts the data rows.

Usage:
    python scripts/register_download.py raw/v2/zillow/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv \
        --dataset zhvi_zip --source https://www.zillow.com/research/data/ --downloaded-on 2026-12-11 \
        --note "ZHVI All Homes (SFR, Condo/Co-op), smoothed, seasonally adjusted, by ZIP code, monthly"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pathlib
import sys
from datetime import date

GENERATED_BY = "scripts/register_download.py"


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def csv_rows(path: pathlib.Path) -> int:
    """Data rows in a CSV file with a header row (quoted line breaks count once)."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        if next(reader, None) is None:
            raise ValueError(f"{path}: empty file, no header row")
        return sum(1 for _ in reader)


def manifest_entry(
    path: pathlib.Path, folder: pathlib.Path, dataset: str, downloaded_on: str, note: str
) -> dict:
    date.fromisoformat(downloaded_on)  # raises on a malformed date
    return {
        "bytes": path.stat().st_size,
        "dataset": dataset,
        "downloaded_by": "hand, in a browser",
        "fetched_at": f"{downloaded_on}T00:00:00+00:00",
        "file": path.resolve().relative_to(folder.resolve()).as_posix(),
        "note": note,
        "rows": csv_rows(path),
        "sha256": sha256_file(path),
    }


def register(manifest: dict | None, entry: dict, source: str) -> dict:
    """Return the manifest with entry added under its dataset, replacing an earlier download of it."""
    manifest = manifest or {"source": source, "generated_by": GENERATED_BY, "files": {}}
    if manifest["source"] != source:
        raise ValueError(f"the manifest's source is {manifest['source']}, not {source}")
    manifest["files"][entry["dataset"]] = entry
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Record a hand-downloaded raw file in its manifest.")
    parser.add_argument("file", help="the downloaded file, inside its source folder")
    parser.add_argument("--dataset", required=True, help="dataset name, also the manifest key")
    parser.add_argument("--source", required=True, help="the page the file was downloaded from")
    parser.add_argument("--downloaded-on", required=True, help="YYYY-MM-DD")
    parser.add_argument("--note", default="", help="what the file is, as chosen on the download page")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = pathlib.Path(args.file)
    folder = path.parent
    manifest_path = folder / "manifest.json"
    current = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    entry = manifest_entry(path, folder, args.dataset, args.downloaded_on, args.note)
    manifest = register(current, entry, args.source)
    temporary = manifest_path.with_name("manifest.json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, manifest_path)
    print(f"{manifest_path}: {entry['dataset']} = {entry['file']}, {entry['rows']} rows")
    print(f"sha256 {entry['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
