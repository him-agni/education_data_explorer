"""Unit tests for scripts/ops_maintenance.py and the monitor rules in scripts/dq.py (no workspace)."""

import argparse
from datetime import date
from types import SimpleNamespace as NS

import pytest

import dq
import ops_maintenance as om

TODAY = date(2026, 12, 2)


# ---------------------------------------------------------------- events


def test_copy_events_casts_every_column_the_app_writes():
    sql = om.copy_events_sql("ops.app_events", "/Volumes/workspace/ops/app_event_files")
    assert sql.startswith("COPY INTO ops.app_events")
    assert "FROM '/Volumes/workspace/ops/app_event_files/'" in sql
    assert (
        "CAST(created_at AS TIMESTAMP) AS created_at" in sql and "CAST(row_count AS INT) AS row_count" in sql
    )
    assert sql.count("CAST(") == len(om.EVENT_COLUMNS)
    assert "PATTERN = '*/*.json'" in sql  # the files sit in one folder per day


def test_event_columns_match_the_app():
    import pathlib
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
    import events

    assert om.EVENT_COLUMNS == events.COLUMNS


def test_only_finished_day_folders_are_removed():
    names = ["2026-11-29/", "2026-11-30", "2026-12-01", "2026-12-02", "notes", "2026-13-01", "../x"]
    assert om.day_folders_to_remove(names, TODAY) == ["2026-11-29", "2026-11-30"]


# ---------------------------------------------------------------- retention


def test_retention_deletes_old_rows_then_vacuums():
    delete, vacuum = om.retention_sql("ops.app_events", 90)
    assert delete == "DELETE FROM ops.app_events WHERE created_at < current_timestamp() - INTERVAL 90 DAYS"
    assert vacuum == "VACUUM ops.app_events"
    with pytest.raises(ValueError):
        om.retention_sql("ops.app_events", 0)


# ---------------------------------------------------------------- backup


def test_snapshot_names():
    assert om.snapshot_name("ops.run_log", TODAY) == "ops__run_log__20261202"
    assert om.snapshot_name("test_bronze.ccd_enrollment", TODAY) == "test_bronze__ccd_enrollment__20261202"


def test_first_backup_snapshots_everything():
    create, drop = om.snapshot_plan([], om.BACKED_UP, TODAY, 7, 5)
    assert len(create) == len(om.BACKED_UP) == 8 and drop == []
    assert ("ops.run_log", "ops__run_log__20261202") in create
    assert not any("app_events" in source for source, _ in create)  # left out: retention (D-032)


def test_no_new_snapshot_within_the_week_and_none_twice_a_day():
    existing = ["ops__run_log__20261128"]
    assert om.snapshot_plan(existing, ["ops.run_log"], TODAY, 7, 5) == ([], [])
    existing = ["ops__run_log__20261125"]
    assert om.snapshot_plan(existing, ["ops.run_log"], TODAY, 7, 5)[0] == [
        ("ops.run_log", "ops__run_log__20261202")
    ]
    existing = ["ops__run_log__20261202"]
    assert om.snapshot_plan(existing, ["ops.run_log"], TODAY, 0, 5) == ([], [])


def test_only_the_newest_snapshots_are_kept_and_other_tables_are_ignored():
    existing = [f"ops__run_log__202611{d:02d}" for d in (1, 8, 15, 22, 25)] + ["something_else", "notes__x"]
    create, drop = om.snapshot_plan(existing, ["ops.run_log"], TODAY, 7, 5)
    assert create == [("ops.run_log", "ops__run_log__20261202")]
    assert drop == ["ops__run_log__20261101"]


# ---------------------------------------------------------------- running tasks with fakes


class FakeFiles:
    def __init__(self, tree):
        self.tree = tree  # folder name -> list of file names
        self.deleted = []

    def list_directory_contents(self, path):
        parts = path.rstrip("/").split("/")
        if parts[-1] == "app_event_files":
            return [NS(name=f, path=f"{path}/{f}", is_directory=True) for f in self.tree]
        return [NS(name=n, path=f"{path}/{n}", is_directory=False) for n in self.tree[parts[-1]]]

    def delete(self, path):
        self.deleted.append(path)

    def delete_directory(self, path):
        self.deleted.append(path + "/")


def test_events_task_loads_then_removes_finished_days():
    files = FakeFiles({"2026-11-30": ["a.json"], "2026-12-02": ["b.json", "c.json"]})
    sql = []

    def query(statement):
        sql.append(statement)
        return [["3", "3"]]

    waiting, loaded, message = om.run_task("events", sql.append, query, files, "workspace", "", TODAY)
    assert (waiting, loaded) == (3, 3) and sql[0].startswith("COPY INTO ops.app_events")
    vol = "/Volumes/workspace/ops/app_event_files"
    assert files.deleted == [f"{vol}/2026-11-30/a.json", f"{vol}/2026-11-30/"]
    assert "1 day folders removed" in message


def test_events_task_with_nothing_waiting_runs_no_sql():
    sql = []
    assert om.run_task("events", sql.append, sql.append, FakeFiles({}), "workspace", "", TODAY)[:2] == (0, 0)
    assert sql == []


def test_backup_task_uses_the_prefix():
    executed = []
    query = lambda s: [] if s.startswith("SHOW TABLES") else None  # noqa: E731
    om.run_task("backup", executed.append, query, None, "workspace", "test_", TODAY)
    assert "CREATE TABLE test_ops_backup.test_ops__run_log__20261202 DEEP CLONE test_ops.run_log" in executed


# ---------------------------------------------------------------- monitor rules


def rule(rule_id):
    return next(r for r in dq.monitor_rules() if r.rule_id == rule_id)


def test_monitor_rules_are_built_for_the_layer():
    rules = dq.build_rules("monitor")
    assert {r.layer for r in rules} == {"monitor"} and len(rules) == 7


@pytest.mark.parametrize(
    "asked, failed, observed, status",
    [
        (0, 0, 0.0, "pass"),
        (4, 4, 0.0, "pass"),
        (20, 1, 5.0, "pass"),
        (20, 3, 15.0, "warn"),
        (20, 6, 30.0, "fail"),
    ],
)
def test_failure_share_needs_enough_questions(asked, failed, observed, status):
    r = rule("monitor.app_failed_answers_24h")
    value, _ = r.measure(lambda sql: [[str(asked), str(failed)]])
    assert value == observed and dq.grade(value, r.fail_above, r.warn_above) == status


def test_any_withheld_answer_or_missing_backup_fails():
    withheld = rule("monitor.app_withheld_answers_24h")
    assert dq.grade(1, withheld.fail_above, withheld.warn_above) == "fail"
    backup = rule("monitor.days_since_backup")
    assert dq.grade(None, backup.fail_above, backup.warn_above) == "fail"  # no snapshot at all
    assert dq.grade(7, backup.fail_above, backup.warn_above) == "pass"
    assert dq.grade(9, backup.fail_above, backup.warn_above) == "fail"


# ---------------------------------------------------------------- ownership hand-over


def test_transfer_ownership_alters_tables_and_lists_views():
    import transfer_ownership as to

    rows = [
        ["bronze", "ccd_enrollment", "MANAGED", "someone"],
        ["gold", "dataset_info", "MANAGED", "sp-1"],
        ["silver", "v_enrollment_checked", "VIEW", "someone"],
    ]
    alter, views = to.statements(rows, "sp-1", "workspace")
    assert alter == ["ALTER TABLE workspace.bronze.ccd_enrollment OWNER TO `sp-1`"]
    assert views == ["workspace.silver.v_enrollment_checked"]
    with pytest.raises(argparse.ArgumentTypeError):
        to.principal("x`; DROP TABLE y")
