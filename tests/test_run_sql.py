"""Unit tests for scripts/run_sql.py (pure functions only, no warehouse)."""

import argparse

import pytest

import run_sql as rs


def test_split_on_semicolons_and_drop_empty():
    assert rs.split_statements("SELECT 1; SELECT 2;;  ") == ["SELECT 1", "SELECT 2"]


def test_split_keeps_semicolon_inside_string():
    text = "COMMENT ON TABLE t IS 'raw; as delivered'; SELECT 1"
    assert rs.split_statements(text) == ["COMMENT ON TABLE t IS 'raw; as delivered'", "SELECT 1"]


def test_split_handles_escaped_quote_inside_string():
    text = "SELECT 'it''s; fine'; SELECT 2"
    assert rs.split_statements(text) == ["SELECT 'it''s; fine'", "SELECT 2"]


def test_split_handles_backtick_identifiers():
    assert rs.split_statements("SELECT `a;b` FROM t; SELECT 2") == ["SELECT `a;b` FROM t", "SELECT 2"]


def test_split_drops_line_and_block_comments():
    text = "-- header; with semicolon\nSELECT 1 /* inline; comment */; -- trailing\nSELECT 2"
    out = rs.split_statements(text)
    assert [" ".join(s.split()) for s in out] == ["SELECT 1", "SELECT 2"]


def test_split_does_not_treat_dashes_in_strings_as_comments():
    assert rs.split_statements("SELECT '--not a comment'; SELECT 2") == [
        "SELECT '--not a comment'",
        "SELECT 2",
    ]


def test_split_multiline_statement_stays_whole():
    text = "COPY INTO t\nFROM (SELECT * FROM 'a')\nFILEFORMAT = JSON;"
    assert len(rs.split_statements(text)) == 1


def test_render_substitutes_placeholders():
    out = rs.render("FROM '/Volumes/${catalog}/bronze/${name}'", {"catalog": "workspace", "name": "raw"})
    assert out == "FROM '/Volumes/workspace/bronze/raw'"


def test_render_missing_placeholder_is_an_error():
    with pytest.raises(rs.SqlError, match="no value for placeholder"):
        rs.render("SELECT '${nope}'", {"catalog": "workspace"})


def test_render_leaves_other_dollars_alone():
    assert rs.render("SELECT '$5 and $x'", {}) == "SELECT '$5 and $x'"


# ---------------------------------------------------------------- argument checks (values pasted into SQL)


@pytest.mark.parametrize("name", ["workspace", "main", "my_catalog_2"])
def test_plain_names_are_accepted(name):
    assert rs.identifier(name) == name


@pytest.mark.parametrize("name", ["", "work space", "x; DROP TABLE y", "a.b", "`x`", "x'--", "1abc"])
def test_other_names_are_refused(name):
    with pytest.raises(argparse.ArgumentTypeError):
        rs.identifier(name)


@pytest.mark.parametrize(
    "prefix, ok",
    [
        ("", True),
        ("test_", True),
        ("ci2_", True),
        ("Test_", False),
        ("x.", False),
        ("a b", False),
        ("x" * 40, False),
    ],
)
def test_schema_prefixes(prefix, ok):
    if ok:
        assert rs.schema_prefix(prefix) == prefix
    else:
        with pytest.raises(argparse.ArgumentTypeError):
            rs.schema_prefix(prefix)


@pytest.mark.parametrize(
    "path, ok",
    [
        ("/Volumes/workspace/bronze/raw/urban", True),
        ("/Volumes/workspace/bronze/raw/urban/", True),
        ("/Volumes/workspace/bronze/raw", True),
        ("/Volumes/workspace/bronze", False),
        ("/Volumes/workspace/bronze/raw/../../x", False),
        ("/Volumes/workspace/bronze/raw/ur'ban", False),
        ("/Volumes/workspace/bronze/raw/a b", False),
        ("s3://bucket/x", False),
        ("C:/raw/urban", False),
    ],
)
def test_volume_paths(path, ok):
    if ok:
        assert rs.volume_path(path) == path
    else:
        with pytest.raises(argparse.ArgumentTypeError):
            rs.volume_path(path)


def test_parser_refuses_an_unsafe_catalog():
    with pytest.raises(SystemExit):
        rs.build_parser().parse_args(["x.sql", "--catalog", "workspace; DROP SCHEMA gold"])


# ---------------------------------------------------------------- chunks and deadlines (D-035)

from types import SimpleNamespace as NS  # noqa: E402


class FakeStatements:
    def __init__(self, states, chunks=None):
        self.states = list(states)
        self.chunks = chunks or {}
        self.cancelled = []

    def _response(self):
        state = self.states.pop(0)
        return NS(
            statement_id="s1",
            status=NS(state=NS(value=state), error=None),
            manifest=NS(total_chunk_count=1 + len(self.chunks), truncated=False),
            result=NS(data_array=[["a"]]),
        )

    def execute_statement(self, **kwargs):
        return self._response()

    def get_statement(self, statement_id):
        return self._response()

    def cancel_execution(self, statement_id):
        self.cancelled.append(statement_id)

    def get_statement_result_chunk_n(self, statement_id, index):
        return NS(data_array=self.chunks[index])


def test_every_result_chunk_is_read():
    client = NS(statement_execution=FakeStatements(["SUCCEEDED"], chunks={1: [["b"]], 2: [["c"], ["d"]]}))
    assert rs.query_rows(client, "w", "workspace", "SELECT 1") == [["a"], ["b"], ["c"], ["d"]]


def test_a_truncated_result_raises_instead_of_returning_part():
    response = NS(
        statement_id="s", result=NS(data_array=[["a"]]), manifest=NS(total_chunk_count=1, truncated=True)
    )
    with pytest.raises(rs.SqlError, match="truncated"):
        rs.all_rows(NS(), response)


def test_a_statement_past_its_deadline_is_cancelled():
    fake = FakeStatements(["RUNNING"] * 10)
    times = iter([0, 10, 20, 31, 40, 50])
    with pytest.raises(rs.SqlError, match="cancelled"):
        rs.run_statement(
            NS(statement_execution=fake), "w", "workspace", "SELECT 1", timeout_seconds=30,
            clock=lambda: next(times), sleep=lambda s: None,
        )  # fmt: skip
    assert fake.cancelled == ["s1"]


# ---------------------------------------------------------------- gold staging (D-035)


def test_stage_gold_points_only_gold_at_staging():
    sql = "CREATE OR REPLACE TABLE gold.x AS SELECT * FROM silver.y JOIN gold.z USING (k)"
    assert (
        rs.stage_gold(sql)
        == "CREATE OR REPLACE TABLE gold_next.x AS SELECT * FROM silver.y JOIN gold_next.z USING (k)"
    )
    assert rs.stage_gold("SELECT * FROM test_gold.x JOIN test_silver.y", "test_") == (
        "SELECT * FROM test_gold_next.x JOIN test_silver.y"
    )
    assert rs.stage_gold("SELECT * FROM gold_next.x") == "SELECT * FROM gold_next.x"  # already staged
