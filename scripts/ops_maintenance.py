"""Daily housekeeping for the running system (the ops-maintenance job, D-032).

    events     load the app's event files from the volume ops.app_event_files into ops.app_events, then
               delete the folders of days that are over (the app writes today's folder; yesterday's is kept
               one more day in case a write arrived late)
    retention  delete app events older than 90 days (people can type personal details into a question),
               and VACUUM so the deleted rows also leave the table's history after 7 days
    backup     every 7 days, a dated DEEP CLONE of every table that cannot be rebuilt from the raw files
               (ops run log, rule results, evaluation runs, load ledger) and of bronze (the raw rows as
               delivered), into the schema ops_backup. The 5 newest snapshots of each table are kept. App
               events are left out on purpose: a backup would outlive the retention period.

Every task writes one row to ops.run_log. The decisions are pure functions, unit-tested in
tests/test_ops_maintenance.py. Monitoring rules (run_dq.py --layer monitor) check that all three keep working.

Usage:
    python scripts/ops_maintenance.py --task events
    python scripts/ops_maintenance.py --task backup --schema-prefix test_
Restore a table from a snapshot (see docs/runbook.md):
    CREATE OR REPLACE TABLE ops.run_log DEEP CLONE ops_backup.ops__run_log__20261202
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys
from datetime import UTC, date, datetime, timedelta

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import check_bronze  # noqa: E402
import dq  # noqa: E402
import ops_log  # noqa: E402
import run_sql  # noqa: E402

TASKS = ("events", "retention", "backup")
EVENT_COLUMNS = {  # column -> SQL type, as in ops.app_events (app/events.py writes the same names)
    "event_id": "STRING",
    "session_id": "STRING",
    "event_type": "STRING",
    "created_at": "TIMESTAMP",
    "question": "STRING",
    "outcome": "STRING",
    "latency_seconds": "DOUBLE",
    "row_count": "INT",
    "genie_sql": "STRING",
    "rating": "STRING",
    "conversation_id": "STRING",
    "message_id": "STRING",
    "error": "STRING",
}
BACKED_UP = ["ops.run_log", "ops.dq_results", "ops.genie_eval_runs", "ops.bronze_loads", *check_bronze.TABLES]
KEEP_SNAPSHOTS = 5
DAY_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")
SNAPSHOT = re.compile(r"(?P<source>[a-z0-9_]+__[a-z0-9_]+?)__(?P<day>\d{8})")


# ---------------------------------------------------------------- events


def copy_events_sql(table: str, volume_path: str) -> str:
    """COPY INTO from the event files, one folder per day (hence the pattern: COPY INTO does not look into
    folders by itself). COPY INTO remembers loaded files, so running it twice adds nothing."""
    columns = ",\n    ".join(f"CAST({name} AS {kind}) AS {name}" for name, kind in EVENT_COLUMNS.items())
    return f"""COPY INTO {table}
FROM (
  SELECT
    {columns}
  FROM '{volume_path.rstrip("/")}/'
)
FILEFORMAT = JSON
PATTERN = '*/*.json'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'false')"""


def day_folders_to_remove(names: list[str], today: date) -> list[str]:
    """Day folders (YYYY-MM-DD) older than yesterday: loaded and finished. Anything else is left alone."""
    remove = []
    for name in names:
        name = name.strip("/")
        if not DAY_FOLDER.fullmatch(name):
            continue
        try:
            day = date.fromisoformat(name)
        except ValueError:
            continue
        if day < today - timedelta(days=1):
            remove.append(name)
    return sorted(remove)


# ---------------------------------------------------------------- retention


def retention_sql(table: str, days: int) -> list[str]:
    if days < 1:
        raise ValueError("retention must be at least one day")
    return [
        f"DELETE FROM {table} WHERE created_at < current_timestamp() - INTERVAL {int(days)} DAYS",
        f"VACUUM {table}",  # deleted rows leave the table's files after the default 7 days
    ]


# ---------------------------------------------------------------- backup


def snapshot_name(source: str, day: date) -> str:
    """'ops.run_log' on 2026-12-02 -> 'ops__run_log__20261202' (a table name in ops_backup)."""
    return f"{source.replace('.', '__')}__{day:%Y%m%d}"


def snapshot_plan(
    existing: list[str], sources: list[str], today: date, every_days: int, keep: int
) -> tuple[list[tuple[str, str]], list[str]]:
    """(snapshots to take as (source, name), snapshot names to drop).

    A source gets a new snapshot when its newest one is every_days old or more (or it has none). After that,
    only the keep newest snapshots of each source are kept. Names that are not snapshots are never touched.
    """
    by_source: dict[str, list[date]] = {}
    for name in existing:
        match = SNAPSHOT.fullmatch(name)
        if match:
            day = datetime.strptime(match["day"], "%Y%m%d").date()
            by_source.setdefault(match["source"], []).append(day)
    create, drop = [], []
    for source in sources:
        key = source.replace(".", "__")
        days = sorted(by_source.get(key, []), reverse=True)
        if not days or (today - days[0]).days >= every_days:
            if today not in days:
                create.append((source, snapshot_name(source, today)))
                days.insert(0, today)
        drop += [f"{key}__{day:%Y%m%d}" for day in days[keep:]]
    return create, sorted(drop)


# ---------------------------------------------------------------- running a task


def run_task(
    task: str, execute, query, files, catalog: str, prefix: str, today: date
) -> tuple[int, int, str]:
    """Do one task. Returns (rows or files in, rows or files out, message for ops.run_log)."""
    events_table, backup_schema = f"{prefix}ops.app_events", f"{prefix}ops_backup"
    if task == "events":
        volume = f"/Volumes/{catalog}/{prefix}ops/app_event_files"
        folders = [e.name for e in files.list_directory_contents(volume) if e.is_directory]
        waiting = sum(
            1 for f in folders for e in files.list_directory_contents(f"{volume}/{f}") if not e.is_directory
        )
        loaded = 0
        if waiting:
            rows = query(copy_events_sql(events_table, volume))
            loaded = int(rows[0][0]) if rows and rows[0] and rows[0][0] is not None else 0
        removed = day_folders_to_remove(folders, today)
        for folder in removed:
            for entry in files.list_directory_contents(f"{volume}/{folder}"):
                files.delete(entry.path)
            files.delete_directory(f"{volume}/{folder}")
        return (
            waiting,
            loaded,
            f"{waiting} event files waiting, {loaded} rows loaded, {len(removed)} day folders removed",
        )
    if task == "retention":
        before = int(query(f"SELECT COUNT(*) FROM {events_table}")[0][0])
        for statement in retention_sql(events_table, dq.EVENT_RETENTION_DAYS):
            execute(statement)
        after = int(query(f"SELECT COUNT(*) FROM {events_table}")[0][0])
        return before, after, f"{before - after} events older than {dq.EVENT_RETENTION_DAYS} days deleted"
    if task == "backup":
        existing = [row[1] for row in query(f"SHOW TABLES IN {backup_schema}")]
        sources = [f"{prefix}{name}" for name in BACKED_UP]
        create, drop = snapshot_plan(existing, sources, today, dq.BACKUP_EVERY_DAYS, KEEP_SNAPSHOTS)
        for source, name in create:
            execute(f"CREATE TABLE {backup_schema}.{name} DEEP CLONE {source}")
        for name in drop:
            execute(f"DROP TABLE IF EXISTS {backup_schema}.{name}")
        return (
            len(existing),
            len(existing) + len(create) - len(drop),
            (f"{len(create)} snapshots taken, {len(drop)} old snapshots dropped"),
        )
    raise ValueError(f"unknown task: {task}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Daily housekeeping: app events, retention, backups.")
    parser.add_argument("--task", required=True, choices=TASKS)
    parser.add_argument("--run-id", default=None, help="default manual-<UTC time>")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None, help="default: the only warehouse")
    parser.add_argument("--schema-prefix", type=run_sql.schema_prefix, default="", help="e.g. test_")
    parser.add_argument("--repo-root", default=str(SCRIPTS.parent))
    return parser


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    args = build_parser().parse_args(argv)
    run_id = args.run_id or "manual-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)

    def execute(sql: str):
        return run_sql.run_statement(client, warehouse_id, args.catalog, sql)

    def query(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse_id, args.catalog, sql)

    started = datetime.now(UTC).replace(tzinfo=None)
    row = {"run_id": run_id, "step": f"ops_{args.task}", "started_at": started}
    try:
        ops_log.ensure_ops_tables(
            client, warehouse_id, args.catalog, pathlib.Path(args.repo_root), args.schema_prefix
        )
        rows_in, rows_out, message = run_task(
            args.task, execute, query, client.files, args.catalog, args.schema_prefix, started.date()
        )
        row.update(status="succeeded", rows_in=rows_in, rows_out=rows_out, message=message)
        print(f"{args.task}: {message}")
    except Exception as exc:  # noqa: BLE001 - recorded in ops.run_log, then the task fails
        row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
        print(f"FAILED {args.task}: {exc}", file=sys.stderr)
    row["ended_at"] = datetime.now(UTC).replace(tzinfo=None)
    execute(ops_log.run_log_statement(row, args.schema_prefix))
    return 0 if row["status"] == "succeeded" else 1


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
