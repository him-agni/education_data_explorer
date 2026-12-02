"""Unit tests for scripts/check_grants.py (pure comparison; no workspace)."""

import pathlib
import re

import check_grants as cg

REPO = pathlib.Path(__file__).resolve().parents[1]
SP = "089d519e-0000-0000-0000-000000000000"


def test_parse_keeps_only_the_principal_and_normalizes_case():
    rows = [
        [SP, "select", "schema", "workspace.gold"],
        ["someone-else", "MODIFY", "SCHEMA", "workspace.gold"],
    ]
    assert cg.parse_show_grants(rows, SP) == {("SCHEMA", "workspace.gold", "SELECT")}


def test_exact_match_has_nothing_missing_or_extra():
    expected = cg.expected_grants("workspace")
    assert cg.compare(expected, set(expected)) == ([], [])


def test_missing_and_extra_are_both_reported():
    expected = cg.expected_grants("workspace")
    actual = set(expected) - {("TABLE", "workspace.ops.app_events", "SELECT")}
    actual |= {("SCHEMA", "workspace.silver", "SELECT")}
    missing, extra = cg.compare(expected, actual)
    assert missing == [("TABLE", "workspace.ops.app_events", "SELECT")]
    assert extra == [("SCHEMA", "workspace.silver", "SELECT")]


def test_expected_grants_match_the_grants_file():
    """Every GRANT in sql/governance/grants.sql is in EXPECTED, and nothing more."""
    text = (REPO / "sql" / "governance" / "grants.sql").read_text(encoding="utf-8")
    statements = re.findall(r"^GRANT (.+?) ON (CATALOG|SCHEMA|TABLE) (\S+) TO", text, re.MULTILINE)
    from_file = {(kind, name.replace("${catalog}", "workspace"), priv) for priv, kind, name in statements}
    assert from_file == cg.expected_grants("workspace")


def test_smoke_reply_check():
    import sys
    from types import SimpleNamespace as NS

    sys.path.insert(0, str(REPO / "app"))
    import smoke_test as st

    answer = NS(kind="answer", text="Fairfax had 188,887 students.", rows=[["188887"]], error="")
    assert st.check_reply(answer, "answer", "188887") == ""
    assert "expected clarify" in st.check_reply(answer, "clarify", "")
    wrong = NS(kind="answer", text="", rows=[["180000"]], error="")
    assert "not in the reply" in st.check_reply(wrong, "answer", "188887")
    decline = NS(kind="message", text="The data does not include class sizes.", rows=[], error="")
    assert st.check_reply(decline, "message", "") == ""
