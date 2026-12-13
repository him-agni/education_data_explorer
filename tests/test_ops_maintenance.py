"""Unit tests for scripts/ops_maintenance.py and the monitor rules in scripts/dq.py (no workspace)."""

import argparse
import io
import json
import pathlib
from datetime import UTC, date, datetime
from types import SimpleNamespace as NS

import pytest

import dq
import ops_maintenance as om
import sealed

TODAY = date(2026, 12, 2)
REPO = pathlib.Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- events


def test_insert_skips_events_already_loaded_and_keeps_text_whole():
    long_sql = "SELECT " + "x, " * 1500 + "1"  # longer than the run log's 2,000-character cut
    event = dict.fromkeys(om.EVENT_COLUMNS)
    event.update(event_id="e1", event_type="question", created_at="2026-12-03 10:00:00", genie_sql=long_sql,
                 question="it's \\ fine", latency_seconds=1.5, row_count=3)  # fmt: skip
    sql = om.insert_events_sql("ops.app_events", [event, {**event, "event_id": "e2"}])
    assert sql.startswith("INSERT INTO ops.app_events (event_id,")
    assert "WHERE v.event_id NOT IN (SELECT event_id FROM ops.app_events" in sql
    assert long_sql in sql and "CAST(v.created_at AS TIMESTAMP)" in sql
    assert sql.count("CAST(") == len(om.EVENT_COLUMNS) and "'e2'" in sql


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


def test_trace_cutoff_is_midnight_utc_90_days_back():
    assert om.trace_cutoff_millis(TODAY, 90) == int(datetime(2026, 9, 3, tzinfo=UTC).timestamp() * 1000)


def test_expire_traces_deletes_in_batches_until_a_short_one():
    calls = []

    def delete_batch(cutoff, n):
        calls.append((cutoff, n))
        return [n, n, 7][len(calls) - 1]

    assert om.expire_traces(delete_batch, 123) == 2 * om.TRACE_DELETE_BATCH + 7
    assert calls == [(123, om.TRACE_DELETE_BATCH)] * 3


def test_expire_traces_stops_rather_than_loop_forever():
    with pytest.raises(RuntimeError, match="more remain"):
        om.expire_traces(lambda cutoff, n: n, 0, max_rounds=3)


def test_trace_experiment_matches_the_app():
    app_yaml = (REPO / "app" / "app.yaml").read_text(encoding="utf-8")
    assert om.TRACE_EXPERIMENT in app_yaml  # named there for when tracing is switched on


# ---------------------------------------------------------------- backup


def test_snapshot_names():
    assert om.snapshot_name("ops.run_log", TODAY) == "ops__run_log__20261202"
    assert om.snapshot_name("test_bronze.ccd_enrollment", TODAY) == "test_bronze__ccd_enrollment__20261202"


def test_first_backup_snapshots_everything():
    create, drop = om.snapshot_plan([], om.BACKED_UP, TODAY, 7, 5)
    assert len(create) == len(om.BACKED_UP) == 23 and drop == []  # 4 ops tables + 19 bronze tables (D-043)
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
    def __init__(self, tree, blobs=None):
        self.tree = tree  # folder name -> list of file names
        self.blobs = blobs or {}
        self.deleted = []

    def download(self, path):
        return NS(contents=io.BytesIO(self.blobs[path.rsplit("/", 1)[-1]]))

    def list_directory_contents(self, path):
        parts = path.rstrip("/").split("/")
        if parts[-1] == "app_event_files":
            return [NS(name=f, path=f"{path}/{f}", is_directory=True) for f in self.tree]
        gone = {d.rsplit("/", 1)[-1] for d in self.deleted}
        return [
            NS(name=n, path=f"{path}/{n}", is_directory=False) for n in self.tree[parts[-1]] if n not in gone
        ]

    def delete(self, path):
        self.deleted.append(path)

    def delete_directory(self, path):
        self.deleted.append(path + "/")


def test_events_task_loads_sealed_files_and_deletes_only_those_loaded():
    private, public = sealed.new_key_pair(2048)
    ok = dict.fromkeys(om.EVENT_COLUMNS)
    ok.update(event_id="e1", event_type="question", created_at="2026-12-02 10:00:00")
    blobs = {
        "e1.enc": sealed.seal(json.dumps(ok).encode(), public),
        "old.json": json.dumps({**ok, "event_id": "e0"}).encode(),  # written before sealing
        "bad.enc": b"not sealed",
    }
    files = FakeFiles({"2026-12-02": ["e1.enc", "old.json", "bad.enc"]}, blobs)
    sql = []

    def query(statement):
        sql.append(statement)
        return [["2", "2"]]

    read, inserted, message = om.run_task(
        "events", sql.append, query, files, "workspace", "", TODAY, lambda: private
    )
    assert (read, inserted) == (3, 2) and len(sql) == 1 and "'e1'" in sql[0] and "'e0'" in sql[0]
    vol = "/Volumes/workspace/ops/app_event_files"
    assert sorted(files.deleted) == [f"{vol}/2026-12-02/e1.enc", f"{vol}/2026-12-02/old.json"]
    assert "1 could not be read" in message


def test_an_event_file_stuck_for_days_fails_the_task():
    files = FakeFiles({"2026-11-28": ["bad.enc"]}, {"bad.enc": b"not sealed"})
    with pytest.raises(RuntimeError, match="older than 2 days"):
        om.run_task("events", lambda s: None, lambda s: [["0"]], files, "workspace", "", TODAY, lambda: b"")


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


def test_backup_age_is_judged_per_table():
    sql = dq.backup_age_sql()
    for name in dq.BACKED_UP:
        assert f"'{name.replace('.', '__')}'" in sql  # every backed-up table is expected by name
    assert "COALESCE(DATEDIFF(current_date(), s.newest), 9999)" in sql  # a table with no snapshot fails
    assert "MAX(" in sql and "LEFT JOIN" in sql
    assert "'test_ops__run_log'" in dq.backup_age_sql("test_")


def test_publish_drops_foreign_keys_before_primary_keys():
    import run_step

    rows = [["a", "a_pk", "PRIMARY KEY"], ["b", "fk_b_a", "FOREIGN KEY"], ["c", "c_pk", "PRIMARY KEY"]]
    assert run_step.constraint_drops(rows, "gold") == [
        "ALTER TABLE gold.b DROP CONSTRAINT IF EXISTS fk_b_a",
        "ALTER TABLE gold.a DROP CONSTRAINT IF EXISTS a_pk",
        "ALTER TABLE gold.c DROP CONSTRAINT IF EXISTS c_pk",
    ]
    assert run_step.PUBLISHED[-1] == "gold.dataset_info" and len(run_step.PUBLISHED) == 13


# ---------------------------------------------------------------- cost report (D-038)


def test_cost_per_answer_uses_inference_plus_the_genie_share_of_the_warehouse():
    import cost_report

    usage = [
        ["2026-12-03", "SQL", "PREMIUM_SERVERLESS_SQL_COMPUTE", "10", "0.70"],  # $7.00 of warehouse
        ["2026-12-03", "GENIE", "PREMIUM_SERVERLESS_REAL_TIME_INFERENCE", "2", "0.07"],  # $0.14 of inference
        ["2026-12-03", "GENIE", "GENIE_FREE_USAGE", "300", None],  # free allowance: usage only
        ["2026-12-03", "APPS", "PREMIUM_ALL_PURPOSE_SERVERLESS_COMPUTE", "1", "0.75"],
    ]
    statements = [["2026-12-03", "1000", "250", "100"]]  # Genie used a quarter of warehouse time, 100 answers
    (day,) = cost_report.daily_cost(usage, statements)
    assert day["list_dollars"] == 7.89  # 7.00 + 0.14 + 0.75
    assert day["genie_dollars"] == 1.89  # 7.00 * 0.25 + 0.14
    assert day["per_answer"] == 0.0189
    assert day["by_product"]["GENIE"] == 302.0


def test_a_day_without_genie_answers_has_no_per_answer_cost():
    import cost_report

    (day,) = cost_report.daily_cost([["2026-12-04", "JOBS", "PREMIUM_JOBS", "1", "0.35"]], [])
    assert day["per_answer"] is None and day["genie_answers"] == 0 and day["list_dollars"] == 0.35


def test_retention_task_deletes_old_traces_too():
    counts = iter([["10"], ["7"]])
    executed, deleted = [], []

    def delete_traces(cutoff, n):
        deleted.append(cutoff)
        return 4

    rows = om.run_task(
        "retention", executed.append, lambda s: [next(counts)], None, "workspace", "", TODAY,
        delete_traces=delete_traces,
    )  # fmt: skip
    assert rows == (10, 7, "3 events older than 90 days deleted, 4 traces")
    assert deleted == [om.trace_cutoff_millis(TODAY, 90)] and len(executed) == 2


def test_retention_task_without_traces_leaves_them_alone():
    counts = iter([["5"], ["5"]])
    query = lambda s: [next(counts)]  # noqa: E731
    rows = om.run_task("retention", lambda s: None, query, None, "workspace", "test_", TODAY)
    assert rows[2] == "0 events older than 90 days deleted"


# ---------------------------------------------------------------- source check (D-039)

OURS = {2015: 1283548, 2023: 1258852, 2024: 1257315}


def test_source_matches_when_urban_agrees_and_older_years_are_ignored():
    assert om.source_differences(OURS, {2010: 1, **OURS}) == []


def test_source_reports_a_new_year_a_revision_and_a_missing_year():
    theirs = {2015: 1283548, 2023: 1258900, 2025: 1250000}
    assert om.source_differences(OURS, theirs) == [
        "2023-24 revised at Urban: 1,258,900 students, we have 1,258,852",
        "2025-26 is new at Urban (1,250,000 students): load it",
        "2024-25 is no longer at Urban",
    ]
    assert om.source_differences({}, theirs) == ["no years in silver.enrollment_total"]


def test_source_task_runs_on_the_first_or_when_forced():
    def rows(sql):
        return [["51", "2024", "1257315"]]

    def urban(fips):
        return {2024: 1257315}

    va = (51,)
    args = (None, rows, None, "workspace", "")
    not_due = om.run_task("source", *args, TODAY, fetch_source=urban, source_states=va)
    assert not_due[2].startswith("not due")
    first = date(2027, 1, 1)
    due = om.run_task("source", *args, first, fetch_source=urban, source_states=va)
    assert due == (1, 1, "1 state-years match Urban (Virginia), no new year")
    with pytest.raises(RuntimeError, match="Virginia: 2025-26 is new"):
        om.run_task(
            "source", None, rows, None, "workspace", "", TODAY,
            fetch_source=lambda fips: {2024: 1257315, 2025: 1},
            force=True, source_states=va,
        )  # fmt: skip


def test_source_compares_each_state_with_urbans_own_reported_totals():
    """v2 Phase 7: gold holds three states, and DC's total leaves out adult learners (D-041).

    The check reads Urban's own totals kept in silver (reported_total_enrollment), summed per state and year,
    so a state's rows are never mixed with another's and DC matches Urban exactly.
    """
    seen = []

    def rows(sql):
        seen.append(sql)
        return [["51", "2024", "1257315"], ["24", "2024", "891525"], ["11", "2024", "94038"]]

    urban = {51: {2024: 1257315}, 24: {2024: 891525}, 11: {2024: 94038}}
    due = om.run_task("source", None, rows, None, "workspace", "", date(2027, 1, 1), fetch_source=urban.get)
    assert due == (3, 3, "3 state-years match Urban (District of Columbia, Maryland, Virginia), no new year")
    assert "silver.enrollment_total" in seen[0] and "reported_total_enrollment" in seen[0]
    assert "GROUP BY state_fips, year" in seen[0]

    urban[24] = {2024: 891600}
    revised = "Maryland: 2024-25 revised at Urban: 891,600 students, we have 891,525"
    with pytest.raises(RuntimeError, match=revised):
        om.run_task("source", None, rows, None, "workspace", "", TODAY, fetch_source=urban.get, force=True)


def test_source_reports_a_state_missing_from_our_tables():
    def rows(sql):
        return [["51", "2024", "1257315"]]

    with pytest.raises(RuntimeError, match="Maryland: no years in silver.enrollment_total"):
        om.run_task(
            "source", None, rows, None, "workspace", "", TODAY,
            fetch_source=lambda fips: {2024: 1}, force=True, source_states=(51, 24),
        )  # fmt: skip


# ---------------------------------------------------------------- feedback review (D-039)

import feedback_review as fr  # noqa: E402


def test_feedback_candidates_merge_repeats_and_rank_by_count():
    rows = [
        ["2026-12-01 10:00", "Which division grew fastest?", "answer", "SELECT 1"],
        ["2026-12-02 10:00", "How many schools in Fairfax?", None, None],
        ["2026-12-03 10:00", "which division  grew fastest", "answer", "SELECT 2"],
        ["2026-12-03 11:00", "   ", "answer", None],
    ]
    found = fr.candidates(rows)
    assert [e["question"] for e in found] == ["Which division grew fastest?", "How many schools in Fairfax?"]
    assert found[0]["times_rated_down"] == 2 and found[0]["genie_sql"] == "SELECT 2"
    assert found[0]["last_rated"] == "2026-12-03 10:00"
    assert found[1]["genie_outcome"] == "shared answer (cached)"
    assert all(e["split"] == "candidate" and e["gold_sql"] == "" for e in found)
