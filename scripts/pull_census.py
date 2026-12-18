"""Pull the Census data for the neighborhood layer: ACS by ZIP area and tract, and the block data that
converts 2010 ZIP areas to 2020 ones (D-043).

ZIP areas (ZCTAs) were redrawn in 2020, and the Census 2010-to-2020 ZCTA file has land area only. So the
conversion is built from census blocks, weighted by 2020 population:

    2010 block -> its 2010 ZIP area      blocks_2010     2010 census API (field ZCTA5), per county
    2010 block <-> 2020 block            block_rel       Census 2010-to-2020 block file, land of each overlap
    2020 block -> its 2020 ZIP area      zcta_block_2020 Census 2020 ZCTA-to-block file (national, 1 GB:
                                                         only DC, MD and VA blocks are kept)
    2020 block population                blocks_2020     2020 census API (P1_001N), per county

Each block's ID starts with its state and county, so the same blocks give the county and state shares that
decide where a ZIP area belongs. A ZIP area that crosses a state line also has residents outside DC, MD and
VA, so the population of each ZIP area's part in each state comes from the API as well (zcta_state_2010,
zcta_state_2020), for the three states and their neighbors.

Layout under --out (each file JSON Lines, rows as the source delivered them, sorted; only the container
changes: the API's arrays and the Census text files become one JSON object per row):
    acs_zcta/period=<p>/part.jsonl              ACS 5-year by ZIP area, every ZIP area in the US
    acs_tract/period=<p>/fips=<s>/part.jsonl    ACS 5-year poverty (B17001) by tract
    blocks_2010/fips=<s>/part.jsonl
    blocks_2020/fips=<s>/part.jsonl
    block_rel/fips=<s>/part.jsonl
    zcta_block_2020/fips=<s>/part.jsonl
    zcta_state_2010/part.jsonl
    zcta_state_2020/fips=<s>/part.jsonl
    manifest.json

The Census key is read from the environment variable CENSUS_API_KEY, or else from the Databricks secret
education-data-explorer/census-api-key. It never appears in the files, the manifest or the output.

Census data is public domain. Credit: "Source: U.S. Census Bureau".

Usage:
    python scripts/pull_census.py --out raw/v2/census
    python scripts/pull_census.py --out raw/v2/census --datasets acs_zcta,acs_tract
    python scripts/pull_census.py --dry-run
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import pathlib
import sys
import time
import urllib.parse
import zipfile
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime

import requests

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from pull_urban import (  # noqa: E402
    REDIRECT_STATUSES,
    RETRY_STATUSES,
    PullError,
    _get_json,
    parse_states,
    save_manifest,
    serialize_rows,
    sha256_hex,
    write_atomically,
)

API = "https://api.census.gov/data"
FILES = "https://www2.census.gov/geo/docs/maps-data/data/rel2020"
SECRET_SCOPE, SECRET_KEY = "education-data-explorer", "census-api-key"

STATES = [11, 24, 51]  # DC, MD, VA
NEIGHBORS = [10, 21, 37, 42, 47, 54]  # DE, KY, NC, PA, TN, WV: ZIP areas cross into them
PERIODS = {"2015-2019": 2019, "2020-2024": 2024}  # ACS 5-year period -> the API's year (its last year)
ZCTA = "zip code tabulation area"
ZCTA_PART = "zip code tabulation area (or part)"

# ACS tables by ZIP area: estimate (E) and margin of error (M) of each. Census API limit: 50 fields.
ACS_ZCTA_TABLES = {
    "B19013": ["001"],  # median household income
    "B17001": ["001", "002"],  # poverty status: people it is determined for, people below poverty
    "B25064": ["001"],  # median gross rent
    "B25077": ["001"],  # median home value (owner-occupied)
    "B25003": ["001", "002", "003"],  # occupied housing units, owner-occupied, renter-occupied
    # race and Hispanic origin: total, then not Hispanic: white, Black, American Indian, Asian,
    # Pacific Islander, other, two or more; then Hispanic or Latino
    "B03002": ["001", "003", "004", "005", "006", "007", "008", "009", "012"],
}
ACS_TRACT_TABLES = {"B17001": ["001", "002"]}

DATASETS = (
    "acs_zcta",
    "acs_tract",
    "blocks_2010",
    "blocks_2020",
    "block_rel",
    "zcta_block_2020",
    "zcta_state_2010",
    "zcta_state_2020",
)
MAX_DOWNLOAD_BYTES = 2_000_000_000  # the national ZCTA-to-block file is about 1.06 GB
STATE_ABBREVIATIONS = {11: "dc", 24: "md", 51: "va"}


def acs_fields(tables: dict[str, list[str]]) -> list[str]:
    fields = [f"{table}_{line}{kind}" for table, lines in tables.items() for line in lines for kind in "EM"]
    if len(fields) + 1 > 50:
        raise ValueError(f"{len(fields) + 1} fields: the Census API allows 50 per request")
    return fields


def census_key(profile: str | None) -> str:
    """The Census API key: CENSUS_API_KEY, or else the Databricks secret. Never printed."""
    key = os.environ.get("CENSUS_API_KEY", "").strip()
    if key:
        return key
    from databricks.sdk import WorkspaceClient

    client = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
    value = client.secrets.get_secret(SECRET_SCOPE, SECRET_KEY).value
    return base64.b64decode(value).decode("utf-8").strip()


def described(url: str, params: dict) -> str:
    """The request as recorded in the manifest: the URL and its query, without the key."""
    shown = {name: value for name, value in params.items() if name != "key"}
    return f"{url}?{urllib.parse.urlencode(shown, doseq=True)}" if shown else url


def table_rows(body) -> list[dict]:
    """The Census API's answer (a header row, then data rows) as one dict per row."""
    if not isinstance(body, list) or not body or not isinstance(body[0], list):
        raise PullError("the Census API answer is not a table")
    header = body[0]
    if len(set(header)) != len(header):
        raise PullError(f"repeated column names: {header}")
    rows = []
    for values in body[1:]:
        if len(values) != len(header):
            raise PullError(f"a row has {len(values)} values for {len(header)} columns")
        rows.append(dict(zip(header, values, strict=True)))
    return rows


def pipe_rows(lines: Iterable[str], keep=None) -> Iterator[dict]:
    """Rows of a Census pipe-delimited text file with a header line, as dicts (a leading BOM is removed).

    keep, when given, is called with each row and decides whether the row is returned.
    """
    header: list[str] | None = None
    for line in lines:
        line = line.rstrip("\r\n")
        if header is None:
            header = line.lstrip("\ufeff").split("|")
            continue
        if not line:
            continue
        values = line.split("|")
        if len(values) != len(header):
            raise PullError(f"a line has {len(values)} values for {len(header)} columns")
        row = dict(zip(header, values, strict=True))
        if keep is None or keep(row):
            yield row
    if header is None:
        raise PullError("the file is empty")


def check_states(rows: list[dict], allowed: set[int], field: str = "state") -> None:
    """Fail loudly if the API returned rows for a state that was not asked for."""
    for row in rows:
        if int(row[field]) not in allowed:
            raise PullError(f"row for state {row[field]} in a pull for {sorted(allowed)}")


def in_states(states: list[int], field: str):
    prefixes = {f"{state:02d}" for state in states}
    return lambda row: row.get(field, "")[:2] in prefixes


class Census:
    """Requests to the Census API and file server, with the key, retries and same-site redirects only."""

    def __init__(self, session, key: str, pause: float = 0.2, sleep=time.sleep):
        self.session, self.key, self.pause, self.sleep = session, key, pause, sleep

    def table(self, path: str, params: dict) -> tuple[list[dict], str]:
        url = f"{API}/{path}"
        body = _get_json(self.session, url, {**params, "key": self.key}, 4, 1.0, self.sleep)
        self.sleep(self.pause)
        return table_rows(body), described(url, params)

    def counties(self, year: int, fips: int) -> list[str]:
        path = "2010/dec/sf1" if year == 2010 else "2020/dec/pl"
        rows, _ = self.table(path, {"get": "NAME", "for": "county:*", "in": f"state:{fips:02d}"})
        return sorted(row["county"] for row in rows)

    def chunks(self, url: str, retries: int = 4) -> Iterator[bytes]:
        return download_chunks(self.session, url, retries, self.sleep)

    def lines(self, url: str) -> Iterator[str]:
        """Stream a UTF-8 text file line by line."""
        yield from split_lines(self.chunks(url))

    def zipped_text(self, url: str) -> list[str]:
        """The lines of the only .txt file inside a zip file."""
        with zipfile.ZipFile(io.BytesIO(b"".join(self.chunks(url)))) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith(".txt")]
            if len(names) != 1:
                raise PullError(f"{url}: expected one .txt file inside, found {names}")
            return archive.read(names[0]).decode("utf-8").splitlines()


def download_chunks(session, url: str, retries: int = 4, sleep=time.sleep) -> Iterator[bytes]:
    """Stream a file. A failed attempt is retried only before the first byte; redirects are refused."""
    problem = "unknown"
    for attempt in range(retries + 1):
        try:
            response = session.get(url, timeout=300, stream=True, allow_redirects=False)
        except requests.RequestException as exc:
            problem = f"{type(exc).__name__}: {exc}"
        else:
            if response.status_code == 200:
                size = 0
                for chunk in response.iter_content(chunk_size=1 << 20):
                    size += len(chunk)
                    if size > MAX_DOWNLOAD_BYTES:
                        raise PullError(f"{url}: over {MAX_DOWNLOAD_BYTES} bytes, stopping")
                    yield chunk
                return
            if response.status_code in REDIRECT_STATUSES or response.status_code not in RETRY_STATUSES:
                raise PullError(f"{url}: HTTP {response.status_code} (not retried)")
            problem = f"HTTP {response.status_code}"
        if attempt < retries:
            sleep(2**attempt)
    raise PullError(f"{url}: gave up after {retries + 1} attempts ({problem})")


def split_lines(chunks: Iterable[bytes]) -> Iterator[str]:
    """Lines of UTF-8 text that arrives in chunks (a chunk may end in the middle of a line or a character)."""
    pending = b""
    for chunk in chunks:
        pending += chunk
        *complete, pending = pending.split(b"\n")
        for line in complete:
            yield line.decode("utf-8")
    if pending:
        yield pending.decode("utf-8")


def block_rel_url(fips: int) -> str:
    return f"{FILES}/t10t20/TAB2010_TAB2020_ST{fips:02d}.zip"


ZCTA_BLOCK_URL = f"{FILES}/zcta520/tab20_zcta520_tabblock20_natl.txt"


def pulls(dataset: str, states: list[int]) -> list[dict]:
    """The files one dataset writes: {file, and the labels recorded in the manifest}."""
    if dataset == "acs_zcta":
        return [{"file": f"acs_zcta/period={p}/part.jsonl", "period": p} for p in PERIODS]
    if dataset == "acs_tract":
        return [
            {"file": f"acs_tract/period={p}/fips={s}/part.jsonl", "period": p, "fips": s}
            for p in PERIODS
            for s in states
        ]
    if dataset == "zcta_state_2010":
        return [{"file": "zcta_state_2010/part.jsonl"}]
    if dataset == "zcta_state_2020":
        return [
            {"file": f"zcta_state_2020/fips={s}/part.jsonl", "fips": s}
            for s in sorted(set(states) | set(NEIGHBORS))
        ]
    if dataset == "zcta_block_2020":  # one download, split by state
        return [{"file": f"zcta_block_2020/fips={s}/part.jsonl", "fips": s} for s in states]
    return [{"file": f"{dataset}/fips={s}/part.jsonl", "fips": s} for s in states]


def fetch(census: Census, dataset: str, states: list[int]) -> Iterator[tuple[dict, list[dict], list[str]]]:
    """Pull one dataset. Yields (pull, rows, requests) for each file it writes."""
    if dataset == "acs_zcta":
        fields = ",".join(["NAME", *acs_fields(ACS_ZCTA_TABLES)])
        for pull in pulls(dataset, states):
            year = PERIODS[pull["period"]]
            rows, request = census.table(f"{year}/acs/acs5", {"get": fields, "for": f"{ZCTA}:*"})
            yield pull, rows, [request]
    elif dataset == "acs_tract":
        fields = ",".join(["NAME", *acs_fields(ACS_TRACT_TABLES)])
        for pull in pulls(dataset, states):
            year = PERIODS[pull["period"]]
            params = {"get": fields, "for": "tract:*", "in": f"state:{pull['fips']:02d}"}
            rows, request = census.table(f"{year}/acs/acs5", params)
            check_states(rows, {pull["fips"]})
            yield pull, rows, [request]
    elif dataset in ("blocks_2010", "blocks_2020"):
        year = 2010 if dataset == "blocks_2010" else 2020
        path, fields = ("2010/dec/sf1", "ZCTA5,P001001") if year == 2010 else ("2020/dec/pl", "P1_001N")
        for pull in pulls(dataset, states):
            rows, requests_made = [], []
            for county in census.counties(year, pull["fips"]):
                geography = [f"state:{pull['fips']:02d}", f"county:{county}", "tract:*"]
                params = {"get": fields, "for": "block:*", "in": geography}  # in= repeated
                part, request = census.table(path, params)
                check_states(part, {pull["fips"]})
                rows.extend(part)
                requests_made.append(request)
            yield pull, rows, requests_made
    elif dataset == "zcta_state_2010":
        params = {"get": "P001001", "for": f"{ZCTA_PART}:*", "in": "state:*"}
        rows, request = census.table("2010/dec/sf1", params)
        yield pulls(dataset, states)[0], rows, [request]
    elif dataset == "zcta_state_2020":
        for pull in pulls(dataset, states):  # the 2020 API allows no state wildcard here
            params = {"get": "P1_001N", "for": f"{ZCTA_PART}:*", "in": f"state:{pull['fips']:02d}"}
            rows, request = census.table("2020/dec/dhc", params)
            check_states(rows, {pull["fips"]})
            yield pull, rows, [request]
    elif dataset == "block_rel":
        for pull in pulls(dataset, states):
            url = block_rel_url(pull["fips"])
            rows = list(pipe_rows(census.zipped_text(url)))
            # the file is by 2020 state; it also holds border slivers of a neighbor's 2010 blocks
            check_states(rows, {pull["fips"]}, field="STATE_2020")
            yield pull, rows, [url]
    elif dataset == "zcta_block_2020":
        rows = list(pipe_rows(census.lines(ZCTA_BLOCK_URL), keep=in_states(states, "GEOID_TABBLOCK_20")))
        for pull in pulls(dataset, states):
            mine = [row for row in rows if row["GEOID_TABBLOCK_20"][:2] == f"{pull['fips']:02d}"]
            yield pull, mine, [f"{ZCTA_BLOCK_URL} (rows for state {pull['fips']:02d} only)"]
    else:
        raise ValueError(f"unknown dataset {dataset}")


def manifest_entry(dataset: str, pull: dict, data: bytes, rows: int, requests_made: list[str]) -> dict:
    entry = {
        "bytes": len(data),
        "dataset": dataset,
        "fetched_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "file": pull["file"],
        "requests": requests_made,
        "rows": rows,
        "sha256": sha256_hex(data),
    }
    entry.update({name: value for name, value in pull.items() if name != "file"})
    return entry


def load_manifest(path: pathlib.Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"source": "https://www.census.gov", "generated_by": "scripts/pull_census.py", "files": {}}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pull the Census data for the neighborhood layer.")
    parser.add_argument("--out", default="raw/v2/census", help="output folder (default raw/v2/census)")
    parser.add_argument("--states", default="11,24,51", help="state FIPS codes (default 11,24,51)")
    parser.add_argument(
        "--datasets", default=",".join(DATASETS), help=f"comma list from: {', '.join(DATASETS)}"
    )
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--pause", type=float, default=0.2, help="seconds between API requests (default 0.2)")
    parser.add_argument("--dry-run", action="store_true", help="print the files it would write and exit")
    parser.add_argument(
        "--raw-root", default=None, help="Urban's raw folder: write into the folder beside it (the job's way)"
    )
    return parser


def output_folder(args) -> pathlib.Path:
    """--out, or in the job the census folder beside Urban's raw folder (v2 Phase 8)."""
    from check_bronze import source_root

    return pathlib.Path(source_root(args.raw_root, "census") if args.raw_root else args.out)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    states = parse_states(args.states)
    datasets = [d.strip() for d in args.datasets.split(",") if d.strip()]
    unknown = [d for d in datasets if d not in DATASETS]
    if unknown:
        print(f"unknown dataset(s): {unknown}. Choose from {list(DATASETS)}", file=sys.stderr)
        return 2
    if args.dry_run:
        for dataset in datasets:
            for pull in pulls(dataset, states):
                print(f"{dataset}: {pull['file']}")
        return 0

    out_dir = output_folder(args)
    census = Census(requests.Session(), census_key(args.profile), pause=args.pause)
    manifest_path = out_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    failures: list[str] = []
    for dataset in datasets:
        try:
            for pull, rows, requests_made in fetch(census, dataset, states):
                if not rows:
                    raise PullError(f"{pull['file']}: no rows")
                data = serialize_rows(rows)
                write_atomically(out_dir / pull["file"], data)
                entry = manifest_entry(dataset, pull, data, len(rows), requests_made)
                manifest["files"][pull["file"].removesuffix("/part.jsonl")] = entry
                save_manifest(manifest_path, manifest)  # save as we go so a crash keeps progress
                print(f"{'pulled':10} {pull['file']}: {len(rows)} rows")
        except PullError as exc:
            failures.append(f"{dataset}: {exc}")
            print(f"FAILED   {dataset}: {exc}")
    if failures:
        print(f"\n{len(failures)} dataset(s) failed:", file=sys.stderr)
        for line in failures:
            print(f"  {line}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    exit_code = main()  # Databricks reports sys.exit(0) as a failure (D-009), so exit only on failure
    if exit_code:
        sys.exit(exit_code)
