"""Daily housekeeping for the running system (the ops-maintenance job, D-032).

    events     open the app's sealed event files in ops.app_event_files (the private key is a Databricks
               secret), insert them into ops.app_events (skipping any already there), and delete exactly the
               files that were loaded. A file still unloaded after 2 days fails the task (D-035)
    retention  delete app events older than 90 days (people can type personal details into a question),
               and VACUUM so the deleted rows also leave the table's history after 7 days. Also deletes the
               app's MLflow traces older than 90 days, which hold the same questions (D-038)
    backup     every 7 days, a dated DEEP CLONE of every table that cannot be rebuilt from the raw files
               (ops run log, rule results, evaluation runs, load ledger) and of bronze (the raw rows as
               delivered), into the schema ops_backup. The 5 newest snapshots of each table are kept. App
               events are left out on purpose: a backup would outlive the retention period.
    source     on the 1st of each month, compare each state's enrollment total per year in Urban's API with
               Urban's own totals as loaded (reported_total_enrollment in silver.enrollment_total, summed
               by state and year: gold leaves DC's adult learners out, D-041). Fails when Urban has a year we
               have not loaded, or has revised a year we have (D-039). One request per state and one query;
               other days it only records that it is not due

Every task writes one row to ops.run_log. The decisions are pure functions, unit-tested in
tests/test_ops_maintenance.py. Monitoring rules (run_dq.py --layer monitor) check that all three keep working.

Usage:
    python scripts/ops_maintenance.py --task events
    python scripts/ops_maintenance.py --task backup --schema-prefix test_
    python scripts/ops_maintenance.py --task source --force      check Urban now, whatever the date
Restore a table from a snapshot (see docs/runbook.md):
    CREATE OR REPLACE TABLE ops.run_log DEEP CLONE ops_backup.ops__run_log__20261202
"""

from __future__ import annotations

import argparse
import base64
import json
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
sys.path.insert(0, str(SCRIPTS.parent / "app"))  # sealed.py (D-035)

import dq  # noqa: E402
import ops_log  # noqa: E402
import run_sql  # noqa: E402
import sealed  # noqa: E402

TASKS = ("events", "retention", "backup", "source")
TRACE_EXPERIMENT = "/Shared/enrollment-explorer-traces"  # the app's traces, as in app/app.yaml (D-038)
TRACE_DELETE_BATCH = 1000
SOURCE_CHECK_DAY = 1  # day of the month the Urban check runs (D-039)
SOURCE_STATES = (51, 24, 11)  # the job's states (v2): Virginia, Maryland, DC
STATE_NAMES = {51: "Virginia", 24: "Maryland", 11: "District of Columbia"}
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
BACKED_UP = dq.BACKED_UP
KEEP_SNAPSHOTS = 5
DAY_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")
SNAPSHOT = re.compile(r"(?P<source>[a-z0-9_]+__[a-z0-9_]+?)__(?P<day>\d{8})")


# ---------------------------------------------------------------- events


SECRET_SCOPE = "education-data-explorer"
SECRET_KEY = "event-private-key"  # the private half of app/event_public_key.pem (D-035)
INSERT_BATCH = 200
STALE_AFTER_DAYS = 2  # an event file still unloaded after this fails the task (and so emails the owner)


def parse_event_file(name: str, blob: bytes, private_key_pem: bytes) -> dict:
    """One event from its file: sealed (.enc, D-035) or plain (.json, written before sealing).

    Raises on anything that is not exactly one event with the expected columns.
    """
    if name.endswith(".enc"):
        blob = sealed.open_sealed(blob, private_key_pem)
    elif not name.endswith(".json"):
        raise ValueError(f"not an event file: {name}")
    event = json.loads(blob)
    if not isinstance(event, dict) or set(event) != set(EVENT_COLUMNS):
        raise ValueError(f"{name}: columns are not those of ops.app_events")
    return event


def insert_events_sql(table: str, events: list[dict]) -> str:
    """One INSERT for a batch of events. Events already in the table (same event_id) are skipped, so loading a
    file twice adds nothing. Text is kept whole (no 2,000-character cut, D-035)."""
    names = list(EVENT_COLUMNS)
    rows = ",\n  ".join(
        "(" + ", ".join(ops_log.sql_literal(event[name], limit=None) for name in names) + ")"
        for event in events
    )
    casts = ", ".join(f"CAST(v.{name} AS {kind})" for name, kind in EVENT_COLUMNS.items())
    return (
        f"INSERT INTO {table} ({', '.join(names)})\n"
        f"SELECT {casts}\nFROM VALUES\n  {rows}\nAS v({', '.join(names)})\n"
        f"WHERE v.event_id NOT IN (SELECT event_id FROM {table} WHERE event_id IS NOT NULL)"
    )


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


def trace_cutoff_millis(today: date, days: int) -> int:
    """Traces started before midnight UTC `days` days ago are deleted."""
    cutoff = today - timedelta(days=days)
    return int(datetime(cutoff.year, cutoff.month, cutoff.day, tzinfo=UTC).timestamp() * 1000)


def expire_traces(delete_batch, cutoff_millis: int, max_rounds: int = 100) -> int:
    """Delete traces older than the cutoff, a batch at a time, until a batch comes back short.

    delete_batch(cutoff_millis, max_traces) deletes up to max_traces and returns how many it deleted.
    """
    total = 0
    for _ in range(max_rounds):
        deleted = int(delete_batch(cutoff_millis, TRACE_DELETE_BATCH))
        total += deleted
        if deleted < TRACE_DELETE_BATCH:
            return total
    raise RuntimeError(f"{total} traces deleted and more remain after {max_rounds} batches")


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


# ---------------------------------------------------------------- source check


def year_label(year: int) -> str:
    return f"{year}-{(year + 1) % 100:02d}"


def source_differences(ours: dict[int, int], theirs: dict[int, int]) -> list[str]:
    """What differs between our statewide totals and Urban's, per school year. Pure: unit-tested.

    Years before our first loaded year are ignored: the project starts in 2015 on purpose.
    """
    if not ours:
        return ["no years in silver.enrollment_total"]
    first, last = min(ours), max(ours)
    problems = []
    for year in sorted(theirs):
        if year > last:
            problems.append(f"{year_label(year)} is new at Urban ({theirs[year]:,} students): load it")
        elif year >= first and year in ours and theirs[year] != ours[year]:
            problems.append(
                f"{year_label(year)} revised at Urban: {theirs[year]:,} students, we have {ours[year]:,}"
            )
    problems += [f"{year_label(y)} is no longer at Urban" for y in sorted(ours) if y not in theirs]
    return problems


# ---------------------------------------------------------------- running a task


def run_task(
    task: str,
    execute,
    query,
    files,
    catalog: str,
    prefix: str,
    today: date,
    read_private_key=lambda: b"",
    delete_traces=None,
    fetch_source=None,
    force: bool = False,
    source_states: tuple[int, ...] = SOURCE_STATES,
) -> tuple[int, int, str]:
    """Do one task. Returns (rows or files in, rows or files out, message for ops.run_log).

    delete_traces(cutoff_millis, max_traces) deletes old MLflow traces; None leaves traces alone (test runs).
    fetch_source(fips) returns Urban's {year: statewide enrollment} for one state.
    """
    events_table, backup_schema = f"{prefix}ops.app_events", f"{prefix}ops_backup"
    if task == "events":
        volume = f"/Volumes/{catalog}/{prefix}ops/app_event_files"
        private_key = read_private_key()
        folders = [e.name for e in files.list_directory_contents(volume) if e.is_directory]
        events, loaded_paths, failures = [], [], []
        for folder in folders:
            for entry in files.list_directory_contents(f"{volume}/{folder}"):
                if entry.is_directory:
                    continue
                try:
                    blob = files.download(entry.path).contents.read()
                    events.append(parse_event_file(entry.name, blob, private_key))
                    loaded_paths.append(entry.path)
                except Exception as exc:  # noqa: BLE001 - one bad file must not stop the others
                    failures.append((folder, entry.name, f"{type(exc).__name__}: {exc}"))
        inserted = 0
        for start_at in range(0, len(events), INSERT_BATCH):
            rows = query(insert_events_sql(events_table, events[start_at : start_at + INSERT_BATCH]))
            inserted += int(rows[0][0]) if rows and rows[0] and rows[0][0] is not None else 0
        for path in loaded_paths:  # only what was read and inserted; a file written meanwhile stays
            files.delete(path)
        for folder in day_folders_to_remove(folders, today):
            if not any(True for _ in files.list_directory_contents(f"{volume}/{folder}")):
                files.delete_directory(f"{volume}/{folder}")
        stale = [f for f in failures if DAY_FOLDER.fullmatch(f[0]) and
                 date.fromisoformat(f[0]) < today - timedelta(days=STALE_AFTER_DAYS)]  # fmt: skip
        message = (
            f"{len(loaded_paths)} event files read, {inserted} new rows, {len(failures)} could not be read"
        )
        if stale:
            first = f"{stale[0][1]} ({stale[0][2]})"
            raise RuntimeError(f"{message}; {len(stale)} older than {STALE_AFTER_DAYS} days, first: {first}")
        return len(loaded_paths) + len(failures), inserted, message
    if task == "retention":
        before = int(query(f"SELECT COUNT(*) FROM {events_table}")[0][0])
        for statement in retention_sql(events_table, dq.EVENT_RETENTION_DAYS):
            execute(statement)
        after = int(query(f"SELECT COUNT(*) FROM {events_table}")[0][0])
        message = f"{before - after} events older than {dq.EVENT_RETENTION_DAYS} days deleted"
        if delete_traces is not None:
            cutoff = trace_cutoff_millis(today, dq.EVENT_RETENTION_DAYS)
            message += f", {expire_traces(delete_traces, cutoff)} traces"
        return before, after, message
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
    if task == "source":
        if today.day != SOURCE_CHECK_DAY and not force:
            return 0, 0, f"not due: Urban is checked on day {SOURCE_CHECK_DAY} of each month"
        rows = query(
            "SELECT state_fips, year, SUM(reported_total_enrollment) "
            f"FROM {prefix}silver.enrollment_total GROUP BY state_fips, year"
        )
        ours: dict[int, dict[int, int]] = {}
        for fips, year, total in rows:
            ours.setdefault(int(fips), {})[int(year)] = int(total)
        problems, checked, theirs_count = [], 0, 0
        for fips in source_states:
            theirs = fetch_source(fips)
            theirs_count += len(theirs)
            checked += len(ours.get(fips, {}))
            name = STATE_NAMES.get(fips, str(fips))
            problems += [f"{name}: {p}" for p in source_differences(ours.get(fips, {}), theirs)]
        names = ", ".join(sorted(STATE_NAMES.get(f, str(f)) for f in source_states))
        if problems:
            raise RuntimeError(
                f"{len(problems)} differences with Urban: " + "; ".join(problems)
                + " (to load: run the pipeline job with pull=true and the years; see docs/runbook.md)"
            )  # fmt: skip
        return theirs_count, checked, f"{checked} state-years match Urban ({names}), no new year"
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
    parser.add_argument("--force", action="store_true", help="source: check Urban whatever the date")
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

        def read_private_key() -> bytes:
            return base64.b64decode(client.secrets.get_secret(SECRET_SCOPE, SECRET_KEY).value)

        def delete_traces(cutoff_millis: int, max_traces: int) -> int:
            from databricks.sdk.errors import NotFound

            try:
                experiment = client.experiments.get_by_name(TRACE_EXPERIMENT).experiment
            except NotFound:
                return 0  # tracing not set up (scripts/setup_tracing.py)
            reply = client.api_client.do(
                "POST",
                "/api/2.0/mlflow/traces/delete-traces",
                body={
                    "experiment_id": experiment.experiment_id,
                    "max_timestamp_millis": cutoff_millis,
                    "max_traces": max_traces,
                },
            )
            return int((reply or {}).get("traces_deleted", 0))

        def fetch_source(fips: int) -> dict[int, int]:
            import time

            import requests

            import pull_urban

            with requests.Session() as session:  # pull_urban's fetch: retries, same-site redirects only
                reply = pull_urban._get_json(
                    session,
                    f"{pull_urban.BASE_URL}/schools/ccd/enrollment/summaries",
                    {"var": "enrollment", "stat": "sum", "by": "fips", "fips": fips},
                    retries=3,
                    backoff=5,
                    sleep=time.sleep,
                )
            return {
                int(r["year"]): int(r["enrollment"])
                for r in reply["results"]
                if r.get("enrollment") is not None
            }

        rows_in, rows_out, message = run_task(
            args.task,
            execute,
            query,
            client.files,
            args.catalog,
            args.schema_prefix,
            started.date(),
            read_private_key,
            None if args.schema_prefix else delete_traces,  # one experiment: test runs leave it alone
            fetch_source,
            args.force,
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
