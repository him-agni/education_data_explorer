"""Unit tests for scripts/pull_census.py. No network: HTTP is replaced by a fake session."""

import io
import json
import zipfile

import pytest

import pull_census as pc
from pull_urban import PullError

KEY = "secret-key-123"


class FakeResponse:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code = status_code
        self._body = body
        self.content = content if body is None else json.dumps(body).encode()
        self.headers = {}

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body

    def iter_content(self, chunk_size=1):
        for start in range(0, len(self.content), 7):  # small chunks: lines and characters get split
            yield self.content[start : start + 7]


class FakeCensus:
    """Answers by URL path. Records every call, key included, so the tests can check where it went."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, **kwargs):
        self.calls.append((url, params))
        for (path, match), answer in self.routes.items():
            if url.endswith(path) and all(params and params.get(k) == v for k, v in match):
                return answer
        return FakeResponse(404)


def route(path, **params):
    return (path, tuple(sorted(params.items())))


def zipped(name, text):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, text.encode("utf-8"))
    return buffer.getvalue()


def test_table_rows_turns_the_header_and_rows_into_dicts():
    assert pc.table_rows([["a", "b"], ["1", None], ["2", "x"]]) == [
        {"a": "1", "b": None},
        {"a": "2", "b": "x"},
    ]


@pytest.mark.parametrize("body", [{"a": 1}, [], [["a", "a"], ["1", "2"]], [["a", "b"], ["1"]]])
def test_table_rows_rejects_answers_that_are_not_a_clean_table(body):
    with pytest.raises(PullError):
        pc.table_rows(body)


def test_pipe_rows_removes_the_bom_and_filters_rows():
    lines = ["\ufeffID|NAME\r\n", "11001|a\r\n", "24001|b\r\n", ""]
    assert list(pc.pipe_rows(lines)) == [{"ID": "11001", "NAME": "a"}, {"ID": "24001", "NAME": "b"}]
    assert list(pc.pipe_rows(lines, keep=pc.in_states([24], "ID"))) == [{"ID": "24001", "NAME": "b"}]


def test_pipe_rows_rejects_a_short_line_and_an_empty_file():
    with pytest.raises(PullError, match="values"):
        list(pc.pipe_rows(["A|B", "1"]))
    with pytest.raises(PullError, match="empty"):
        list(pc.pipe_rows([]))


def test_split_lines_joins_lines_and_characters_split_across_chunks():
    text = "é|ö\nzwei|drei\nlast"
    data = text.encode("utf-8")
    chunks = [data[i : i + 3] for i in range(0, len(data), 3)]
    assert list(pc.split_lines(chunks)) == ["é|ö", "zwei|drei", "last"]


def test_described_leaves_out_the_key_and_repeats_in():
    shown = pc.described("https://x/api", {"get": "P1", "in": ["state:11", "county:001"], "key": KEY})
    assert KEY not in shown
    assert shown == "https://x/api?get=P1&in=state%3A11&in=county%3A001"


def test_acs_fields_has_estimate_and_margin_and_stays_under_the_limit():
    fields = pc.acs_fields(pc.ACS_ZCTA_TABLES)
    assert "B19013_001E" in fields and "B19013_001M" in fields
    assert len(fields) == 34
    with pytest.raises(ValueError, match="50"):
        pc.acs_fields({"B01001": [f"{n:03d}" for n in range(1, 30)]})


def test_check_states_refuses_rows_for_another_state():
    pc.check_states([{"state": "11"}], {11})
    with pytest.raises(PullError, match="state 24"):
        pc.check_states([{"state": "24"}], {11})


def test_zcta_state_2020_covers_the_neighbors_once():
    states = [pull["fips"] for pull in pc.pulls("zcta_state_2020", [11, 24, 51, 54])]
    assert states == sorted(set(states)) and 54 in states and 42 in states


def test_blocks_are_pulled_county_by_county_with_in_repeated():
    session = FakeCensus(
        {
            route("2020/dec/pl", get="NAME"): FakeResponse(
                body=[["NAME", "state", "county"], ["A", "11", "001"]]
            ),
            route("2020/dec/pl", get="P1_001N"): FakeResponse(
                body=[["P1_001N", "state", "county", "tract", "block"], ["5", "11", "001", "000100", "1000"]]
            ),
        }
    )
    census = pc.Census(session, KEY, pause=0, sleep=lambda _: None)
    [(pull, rows, requests_made)] = list(pc.fetch(census, "blocks_2020", [11]))
    assert pull["file"] == "blocks_2020/fips=11/part.jsonl"
    assert rows == [{"P1_001N": "5", "state": "11", "county": "001", "tract": "000100", "block": "1000"}]
    assert session.calls[-1][1]["in"] == ["state:11", "county:001", "tract:*"]
    assert all(KEY not in request for request in requests_made)


def test_block_file_is_read_from_inside_the_zip():
    text = "\ufeffSTATE_2010|STATE_2020|BLK_2010\n11|11|1000\n24|11|2000\n"
    session = FakeCensus({route("TAB2010_TAB2020_ST11.zip"): FakeResponse(content=zipped("t.txt", text))})
    census = pc.Census(session, KEY, pause=0, sleep=lambda _: None)
    [(_, rows, _)] = list(pc.fetch(census, "block_rel", [11]))
    assert [row["STATE_2010"] for row in rows] == ["11", "24"]  # a neighbor's 2010 sliver is kept


def test_national_block_file_keeps_only_the_asked_states_split_by_state():
    text = (
        "\ufeffGEOID_ZCTA5_20|GEOID_TABBLOCK_20\n"
        "20001|110010001001000\n21201|240010001001000\n00601|720010001001000\n"
    )
    session = FakeCensus({route("tab20_zcta520_tabblock20_natl.txt"): FakeResponse(content=text.encode())})
    census = pc.Census(session, KEY, pause=0, sleep=lambda _: None)
    by_file = {pull["file"]: rows for pull, rows, _ in pc.fetch(census, "zcta_block_2020", [11, 24])}
    assert by_file == {
        "zcta_block_2020/fips=11/part.jsonl": [
            {"GEOID_ZCTA5_20": "20001", "GEOID_TABBLOCK_20": "110010001001000"}
        ],
        "zcta_block_2020/fips=24/part.jsonl": [
            {"GEOID_ZCTA5_20": "21201", "GEOID_TABBLOCK_20": "240010001001000"}
        ],
    }


def test_download_errors_are_not_retried_except_server_errors():
    session = FakeCensus({route("t.zip"): FakeResponse(404)})
    census = pc.Census(session, KEY, pause=0, sleep=lambda _: None)
    with pytest.raises(PullError, match="404"):
        list(census.chunks("https://www2.census.gov/t.zip"))
    session = FakeCensus({route("t.zip"): FakeResponse(503)})
    census = pc.Census(session, KEY, pause=0, sleep=lambda _: None)
    with pytest.raises(PullError, match="gave up"):
        list(census.chunks("https://www2.census.gov/t.zip", retries=2))
    assert len(session.calls) == 3


def test_main_writes_files_and_a_manifest_without_the_key(tmp_path, monkeypatch):
    acs = [["NAME", "B17001_001E", "state", "county", "tract"], ["T", "10", "11", "001", "000100"]]
    session = FakeCensus({route("acs/acs5"): FakeResponse(body=acs)})
    monkeypatch.setenv("CENSUS_API_KEY", KEY)
    monkeypatch.setattr(pc.requests, "Session", lambda: session)
    monkeypatch.setattr(pc.time, "sleep", lambda _: None)
    code = pc.main(["--out", str(tmp_path), "--states", "11", "--datasets", "acs_tract", "--pause", "0"])
    assert code == 0
    assert all(params["key"] == KEY for _, params in session.calls)
    manifest_text = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    assert KEY not in manifest_text
    entry = json.loads(manifest_text)["files"]["acs_tract/period=2015-2019/fips=11"]
    assert entry["rows"] == 1 and entry["period"] == "2015-2019" and entry["fips"] == 11
    written = (tmp_path / entry["file"]).read_bytes()
    assert KEY.encode() not in written
    assert pc.sha256_hex(written) == entry["sha256"]


def test_main_fails_on_an_empty_answer(tmp_path, monkeypatch):
    session = FakeCensus({route("acs/acs5"): FakeResponse(body=[["NAME", "state"]])})
    monkeypatch.setenv("CENSUS_API_KEY", KEY)
    monkeypatch.setattr(pc.requests, "Session", lambda: session)
    code = pc.main(["--out", str(tmp_path), "--states", "11", "--datasets", "acs_tract", "--pause", "0"])
    assert code == 1


def test_in_the_job_census_files_go_beside_the_urban_folder():
    """v2 Phase 8: the job knows only Urban's raw folder; the Census folder sits beside it."""
    args = pc.build_parser().parse_args(["--raw-root", "/Volumes/workspace/bronze/raw/urban"])
    assert str(pc.output_folder(args)).replace("\\", "/") == "/Volumes/workspace/bronze/raw/census"
    assert str(pc.output_folder(pc.build_parser().parse_args([]))).replace("\\", "/") == "raw/v2/census"
