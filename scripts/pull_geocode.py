"""Place schools that Urban has no 2020 census tract for, with the Census geocoder (D-043).

Urban's school tracts (schools/nhgis/census-2020) end with 2023-24, so schools that first appear in 2024-25
have no tract. This finds them in the raw Urban files (the 2024 directory, minus every school in any
census-2020 file) and asks the Census geocoder for the 2020 tract at the school's coordinates:
https://geocoding.geo.census.gov/geocoder/geographies/coordinates (vintage Census2020_Current, no key).

Writes under --out (the census raw folder):
    school_tracts_2024/part.jsonl   one row per school: ncessch, leaid, year, the coordinates asked about,
                                    and the geocoder's GEOID, STATE, COUNTY and TRACT (null when it found no
                                    tract, or the school has no coordinates)
    manifest.json                   the census manifest, with this file's entry added

Census data is public domain. Credit: "Source: U.S. Census Bureau".

Usage:
    python scripts/pull_geocode.py --urban raw/v2/urban --out raw/v2/census
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from collections.abc import Iterator

import requests

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from pull_census import described, load_manifest, manifest_entry  # noqa: E402
from pull_urban import PullError, _get_json, save_manifest, serialize_rows, write_atomically  # noqa: E402

GEOCODER = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
LAYER = "Census Tracts"
DATASET = "school_tracts_2024"
YEAR = 2024  # the school year Urban has no tracts for (2024-25)
FILE = f"{DATASET}/part.jsonl"


def json_lines(path: pathlib.Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def schools_without_tract(urban: pathlib.Path, year: int = YEAR) -> list[dict]:
    """Schools in the year's directory that are in no census-2020 tract file, sorted by ncessch."""
    placed = {
        row["ncessch"]
        for path in urban.glob("nhgis/census-2020/fips=*/year=*/part.jsonl")
        for row in json_lines(path)
    }
    directory = sorted(urban.glob(f"ccd/directory/fips=*/year={year}/part.jsonl"))
    if not directory:
        raise PullError(f"no {year} directory files under {urban}/ccd/directory")
    if not placed:
        raise PullError(f"no census-2020 tract files under {urban}/nhgis")
    rows = [row for path in directory for row in json_lines(path) if row["ncessch"] not in placed]
    return sorted(rows, key=lambda row: row["ncessch"])


def has_coordinates(school: dict) -> bool:
    lat, lon = school.get("latitude"), school.get("longitude")
    return isinstance(lat, int | float) and isinstance(lon, int | float) and -90 <= lat <= 90 and lat != 0


def tract_of(body: dict) -> dict | None:
    """The one tract in a geocoder answer, or None when the point is in no tract."""
    try:
        tracts = body["result"]["geographies"][LAYER]
    except (KeyError, TypeError):
        raise PullError("the geocoder's answer has no tract layer") from None
    if not tracts:
        return None
    if len(tracts) > 1:
        raise PullError(f"the geocoder gave {len(tracts)} tracts for one point")
    return tracts[0]


def geocode(
    session, schools: list[dict], pause: float = 0.2, sleep=time.sleep
) -> tuple[list[dict], list[str]]:
    rows, requests_made = [], []
    for school in schools:
        row = {
            "ncessch": school["ncessch"],
            "leaid": school.get("leaid"),
            "year": YEAR,
            "latitude": school.get("latitude"),
            "longitude": school.get("longitude"),
            "GEOID": None,
            "STATE": None,
            "COUNTY": None,
            "TRACT": None,
        }
        if has_coordinates(school):
            params = {
                "x": school["longitude"],
                "y": school["latitude"],
                "benchmark": "Public_AR_Current",
                "vintage": "Census2020_Current",
                "layers": LAYER,
                "format": "json",
            }
            body = _get_json(session, GEOCODER, params, 4, 1.0, sleep)
            requests_made.append(described(GEOCODER, params))
            tract = tract_of(body)
            if tract:
                row.update({name: tract.get(name) for name in ("GEOID", "STATE", "COUNTY", "TRACT")})
            sleep(pause)
        rows.append(row)
    return rows, requests_made


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Place 2024-25 schools in 2020 census tracts.")
    parser.add_argument("--urban", default="raw/v2/urban", help="Urban raw folder (default raw/v2/urban)")
    parser.add_argument("--out", default="raw/v2/census", help="census raw folder (default raw/v2/census)")
    parser.add_argument("--pause", type=float, default=0.2, help="seconds between requests (default 0.2)")
    parser.add_argument(
        "--raw-root", default=None, help="Urban's raw folder: read it, write census beside it (the job)"
    )
    return parser


def folders(args) -> tuple[pathlib.Path, pathlib.Path]:
    """(Urban's raw folder, the census folder): --urban and --out, or in the job both from --raw-root."""
    if not args.raw_root:
        return pathlib.Path(args.urban), pathlib.Path(args.out)
    from check_bronze import source_root

    return pathlib.Path(args.raw_root), pathlib.Path(source_root(args.raw_root, "census"))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    urban_dir, out_dir = folders(args)
    try:
        schools = schools_without_tract(urban_dir)
        if not schools:
            raise PullError(f"every {YEAR} school already has a tract: nothing to geocode")
        rows, requests_made = geocode(requests.Session(), schools, args.pause)
    except PullError as exc:
        print(f"FAILED   {DATASET}: {exc}", file=sys.stderr)
        return 1
    data = serialize_rows(rows)
    write_atomically(out_dir / FILE, data)
    manifest_path = out_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    manifest["files"][DATASET] = manifest_entry(DATASET, {"file": FILE}, data, len(rows), requests_made)
    save_manifest(manifest_path, manifest)
    found = sum(1 for row in rows if row["GEOID"])
    print(f"{'pulled':10} {FILE}: {len(rows)} schools, {found} placed in a tract")
    return 0


if __name__ == "__main__":
    exit_code = main()  # Databricks reports sys.exit(0) as a failure (D-009), so exit only on failure
    if exit_code:
        sys.exit(exit_code)
