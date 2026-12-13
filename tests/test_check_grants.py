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
    actual = set(expected) - {("VOLUME", "workspace.ops.app_event_files", "WRITE VOLUME")}
    actual |= {("TABLE", "workspace.ops.app_events", "SELECT")}  # the pre-D-032 grant, now an extra
    missing, extra = cg.compare(expected, actual)
    assert missing == [("VOLUME", "workspace.ops.app_event_files", "WRITE VOLUME")]
    assert extra == [("TABLE", "workspace.ops.app_events", "SELECT")]


def test_expected_grants_match_the_grants_file():
    """Every GRANT in sql/governance/grants.sql is in EXPECTED, and nothing more."""
    text = (REPO / "sql" / "governance" / "grants.sql").read_text(encoding="utf-8")
    statements = re.findall(r"^GRANT (.+?) ON (CATALOG|SCHEMA|TABLE|VOLUME) (\S+) TO", text, re.MULTILINE)
    assert "GRANT SELECT ON SCHEMA" not in text  # per table since D-035
    from_file = {(kind, name.replace("${catalog}", "workspace"), priv) for priv, kind, name in statements}
    assert from_file == cg.expected_grants("workspace")


def test_without_catalog_keeps_everything_below_it():
    expected = cg.expected_grants("workspace")
    below = cg.without_catalog(expected)
    assert ("CATALOG", "workspace", "USE CATALOG") not in below and len(below) == len(expected) - 1


def test_the_app_cannot_read_the_event_table():
    """D-032: no privilege on ops.app_events and no SELECT anywhere in ops. The only ops access is the event
    inbox volume, where Unity Catalog needs READ VOLUME alongside WRITE VOLUME to write a file."""
    expected = cg.expected_grants("workspace")
    assert not {g for g in expected if g[1] == "workspace.ops.app_events"}
    assert not {g for g in expected if g[1].startswith("workspace.ops") and g[2] == "SELECT"}
    ops_objects = {g[1] for g in expected if g[1].startswith("workspace.ops.")}
    assert ops_objects == {"workspace.ops.app_event_files"}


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


def test_the_app_reads_exactly_the_genie_tables_and_dataset_info():
    import json
    import pathlib as pl

    space = json.loads((pl.Path(__file__).resolve().parents[1] / "genie" / "space.json").read_text())
    granted = {
        g[1].split(".")[-1] for g in cg.expected_grants("workspace") if g[0] == "TABLE" and g[2] == "SELECT"
    }
    assert granted == {t.split(".")[-1] for t in space["tables"]} | {"dataset_info"}
    assert not {g for g in cg.expected_grants("workspace") if g[0] == "SCHEMA" and g[2] == "SELECT"}


def test_smoke_requires_a_complete_published_run():
    import smoke_test

    ok_steps = dict.fromkeys(smoke_test.PIPELINE_STEPS, "succeeded")
    expected = {"bronze": 5, "silver": 25, "gold": 23}
    full = {"bronze": (5, 0), "silver": (25, 0), "gold": (23, 0)}
    assert smoke_test.pipeline_problems(ok_steps, full, expected) == ""
    no_publish = {k: v for k, v in ok_steps.items() if k != "publish"}
    assert "publish missing" in smoke_test.pipeline_problems(no_publish, full, expected)
    stopped_early = {
        "bronze": (5, 0),
        "silver": (25, 0),
    }  # gold rules never ran: 0 failures, but not complete
    assert "gold rules 0 of 23" in smoke_test.pipeline_problems(ok_steps, stopped_early, expected)
    assert "silver rules 24 of 25" in smoke_test.pipeline_problems(
        ok_steps, {**full, "silver": (25, 1)}, expected
    )


def test_heartbeat_flags_late_and_missing_daily_tasks():
    import smoke_test

    fresh = dict.fromkeys(smoke_test.MAINTENANCE_STEPS, 3.0)
    assert smoke_test.heartbeat_problems(fresh) == ""
    assert smoke_test.heartbeat_problems({**fresh, "ops_backup": 30.0}) == "ops_backup 30 h ago"
    assert smoke_test.heartbeat_problems({**fresh, "monitor": None}) == "monitor never"


def test_smoke_counts_rules_with_the_jobs_own_defaults():
    import smoke_test

    job = smoke_test.job_defaults(smoke_test.JOB_FILE.read_text(encoding="utf-8"), "workspace")
    assert job["states"] == "51,24,11"
    assert job["sources"] == "urban,census,hrsa,zillow"
    assert job["years"] == "2015-2024"
    assert job["raw_root"] == "/Volumes/workspace/bronze/raw/urban"
