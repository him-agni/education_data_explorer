"""Unit tests for scripts/pull_geocode.py. No network: HTTP is replaced by a fake session."""

import json

import pytest

import pull_geocode as pg
from pull_urban import PullError


class FakeResponse:
    def __init__(self, body, status_code=200):
        self.status_code = status_code
        self._body = body
        self.content = json.dumps(body).encode()
        self.headers = {}

    def json(self):
        return self._body


class FakeGeocoder:
    def __init__(self, tracts_by_point):
        self.tracts_by_point = tracts_by_point
        self.calls = []

    def get(self, url, params=None, **kwargs):
        self.calls.append(params)
        tracts = self.tracts_by_point.get((params["y"], params["x"]), [])
        return FakeResponse({"result": {"geographies": {pg.LAYER: tracts}}})


def write_lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@pytest.fixture
def urban(tmp_path):
    root = tmp_path / "urban"
    write_lines(
        root / "ccd/directory/fips=11/year=2024/part.jsonl",
        [
            {"ncessch": "110000000002", "leaid": "1100000", "latitude": 38.9, "longitude": -77.0},
            {"ncessch": "110000000001", "leaid": "1100000", "latitude": 38.8, "longitude": -77.1},
            {"ncessch": "110000000003", "leaid": "1100000", "latitude": None, "longitude": None},
        ],
    )
    write_lines(root / "nhgis/census-2020/fips=11/year=2023/part.jsonl", [{"ncessch": "110000000001"}])
    return root


def test_finds_schools_with_no_2020_tract_in_any_year(urban):
    assert [s["ncessch"] for s in pg.schools_without_tract(urban)] == ["110000000002", "110000000003"]


def test_missing_raw_files_are_an_error(tmp_path):
    with pytest.raises(PullError, match="directory"):
        pg.schools_without_tract(tmp_path)


def test_tract_of_takes_the_one_tract_or_none():
    assert pg.tract_of({"result": {"geographies": {pg.LAYER: []}}}) is None
    assert pg.tract_of({"result": {"geographies": {pg.LAYER: [{"GEOID": "1"}]}}}) == {"GEOID": "1"}
    with pytest.raises(PullError, match="2 tracts"):
        pg.tract_of({"result": {"geographies": {pg.LAYER: [{}, {}]}}})
    with pytest.raises(PullError, match="no tract layer"):
        pg.tract_of({"result": {}})


def test_main_geocodes_only_schools_with_coordinates_and_records_the_file(urban, tmp_path, monkeypatch):
    tract = {"GEOID": "11001009201", "STATE": "11", "COUNTY": "001", "TRACT": "009201", "NAME": "x"}
    session = FakeGeocoder({(38.9, -77.0): [tract]})
    monkeypatch.setattr(pg.requests, "Session", lambda: session)
    out = tmp_path / "census"
    assert pg.main(["--urban", str(urban), "--out", str(out), "--pause", "0"]) == 0
    assert len(session.calls) == 1  # the school without coordinates is not asked about
    rows = [json.loads(line) for line in (out / pg.FILE).read_text(encoding="utf-8").splitlines()]
    placed = [(r["ncessch"], r["GEOID"]) for r in rows]
    assert placed == [("110000000002", "11001009201"), ("110000000003", None)]
    assert "NAME" not in rows[0]
    entry = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["files"][pg.DATASET]
    assert entry["rows"] == 2 and entry["file"] == pg.FILE and len(entry["requests"]) == 1


def test_in_the_job_the_geocoder_reads_urban_and_writes_beside_it():
    args = pg.build_parser().parse_args(["--raw-root", "/Volumes/workspace/bronze/raw/urban"])
    urban, out = (str(p).replace("\\", "/") for p in pg.folders(args))
    assert (urban, out) == ("/Volumes/workspace/bronze/raw/urban", "/Volumes/workspace/bronze/raw/census")
    urban, out = (str(p).replace("\\", "/") for p in pg.folders(pg.build_parser().parse_args([])))
    assert (urban, out) == ("raw/v2/urban", "raw/v2/census")
