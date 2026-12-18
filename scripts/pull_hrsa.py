"""Pull HRSA's ZIP code to ZIP area (ZCTA) crosswalk (D-043).

Schools and Zillow use postal ZIP codes; the Census publishes ZIP areas. PO-box ZIPs and large mailers have
no ZIP area of their own, and HRSA assigns each to one by location. Published by HRSA's GeoCare Navigator
(formerly UDS Mapper) as a spreadsheet: https://data.hrsa.gov/GeoCareNavigator/Resources

Writes under --out:
    <the spreadsheet as delivered>.xlsx
    zip_zcta/part.jsonl    its first sheet, one JSON object per row (header row as the keys), every value
                           as the text the spreadsheet stores, rows sorted
    manifest.json          the JSON Lines file, with the spreadsheet's checksum

The spreadsheet is read with the standard library (an .xlsx file is a zip of XML parts), so the pull needs
no extra package here or in Databricks.

US government data, no use restrictions found. Credit: "ZIP-to-ZCTA crosswalk: HRSA GeoCare Navigator
(formerly UDS Mapper)".

Usage:
    python scripts/pull_hrsa.py --out raw/v2/hrsa
"""

from __future__ import annotations

import argparse
import io
import pathlib
import posixpath
import re
import sys
import zipfile
from datetime import UTC, datetime
from xml.etree import ElementTree

import requests

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from pull_census import download_chunks  # noqa: E402
from pull_urban import PullError, save_manifest, serialize_rows, sha256_hex, write_atomically  # noqa: E402

URL = "https://data.hrsa.gov/DataDownload/GeoCareNavigator/ZIPCodetoZCTACrosswalk2025UDS.xlsx"
SOURCE = "https://data.hrsa.gov/GeoCareNavigator/Resources"
DATASET = "zip_zcta"
EXPECTED_COLUMNS = {"ZIP_CODE", "PO_NAME", "STATE", "ZIP_TYPE", "ZCTA", "ZIP_JOIN_TYPE"}

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELATIONSHIPS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
DOCUMENT_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def column_number(reference: str) -> int:
    """'A1' -> 0, 'C7' -> 2, 'AA3' -> 26."""
    letters = re.match(r"[A-Z]+", reference)
    if not letters:
        raise PullError(f"not a cell reference: {reference}")
    number = 0
    for letter in letters.group():
        number = number * 26 + ord(letter) - ord("A") + 1
    return number - 1


def first_sheet_path(archive: zipfile.ZipFile) -> str:
    """The path of the workbook's first sheet, found through workbook.xml and its relationships."""
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    sheet = workbook.find(f"{MAIN}sheets/{MAIN}sheet")
    if sheet is None:
        raise PullError("the workbook has no sheets")
    links = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    for link in links.iter(f"{RELATIONSHIPS}Relationship"):
        if link.get("Id") == sheet.get(DOCUMENT_ID):
            target = link.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else posixpath.normpath(f"xl/{target}")
    raise PullError("the first sheet's file is not listed in the workbook")


def cell_text(cell, shared: list[str]) -> str | None:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(text.text or "" for text in cell.iter(f"{MAIN}t"))
    value = cell.find(f"{MAIN}v")
    if value is None or value.text is None:
        return None
    return shared[int(value.text)] if kind == "s" else value.text


def sheet_rows(data: bytes) -> list[dict]:
    """The first sheet of an .xlsx file as one dict per row, keyed by the header row."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in item.iter(f"{MAIN}t")) for item in strings]
        sheet = ElementTree.fromstring(archive.read(first_sheet_path(archive)))
    grid = []
    for row in sheet.iter(f"{MAIN}row"):
        values: dict[int, str | None] = {}
        for cell in row.iter(f"{MAIN}c"):
            values[column_number(cell.get("r", ""))] = cell_text(cell, shared)
        grid.append(values)
    if not grid:
        raise PullError("the sheet is empty")
    header = {number: name for number, name in grid[0].items() if name}
    if len(set(header.values())) != len(header):
        raise PullError(f"repeated column names: {sorted(header.values())}")
    rows = []
    for values in grid[1:]:
        if not any(value not in (None, "") for value in values.values()):
            continue  # an empty row
        stray = [
            number for number, value in values.items() if number not in header and value not in (None, "")
        ]
        if stray:
            raise PullError(f"a row has values outside the header's columns: {stray}")
        rows.append({name: values.get(number) for number, name in header.items()})
    return rows


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pull HRSA's ZIP code to ZIP area crosswalk.")
    parser.add_argument("--out", default="raw/v2/hrsa", help="output folder (default raw/v2/hrsa)")
    parser.add_argument(
        "--raw-root", default=None, help="Urban's raw folder: write into the folder beside it (the job's way)"
    )
    return parser


def output_folder(args) -> pathlib.Path:
    """--out, or in the job the hrsa folder beside Urban's raw folder (v2 Phase 8)."""
    from check_bronze import source_root

    return pathlib.Path(source_root(args.raw_root, "hrsa") if args.raw_root else args.out)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out_dir = output_folder(args)
    try:
        workbook = b"".join(download_chunks(requests.Session(), URL))
        rows = sheet_rows(workbook)
        missing = EXPECTED_COLUMNS - set(rows[0] if rows else {})
        if missing:
            raise PullError(f"columns missing from the spreadsheet: {sorted(missing)}")
    except (PullError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        print(f"FAILED   {URL}: {exc}", file=sys.stderr)
        return 1
    workbook_name = URL.rsplit("/", 1)[-1]
    write_atomically(out_dir / workbook_name, workbook)
    data = serialize_rows(rows)
    file = f"{DATASET}/part.jsonl"
    write_atomically(out_dir / file, data)
    manifest = {
        "source": SOURCE,
        "generated_by": "scripts/pull_hrsa.py",
        "files": {
            DATASET: {
                "bytes": len(data),
                "dataset": DATASET,
                "fetched_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
                "file": file,
                "requests": [URL],
                "rows": len(rows),
                "sha256": sha256_hex(data),
                "workbook": {"file": workbook_name, "bytes": len(workbook), "sha256": sha256_hex(workbook)},
            }
        },
    }
    save_manifest(out_dir / "manifest.json", manifest)
    print(f"{'pulled':10} {file}: {len(rows)} rows (columns {sorted(rows[0])})")
    return 0


if __name__ == "__main__":
    exit_code = main()  # Databricks reports sys.exit(0) as a failure (D-009), so exit only on failure
    if exit_code:
        sys.exit(exit_code)
