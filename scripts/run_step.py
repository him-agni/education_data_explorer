"""Build one pipeline layer (bronze, silver or gold) from the repo's SQL files and log it in ops.run_log.

    bronze  COPY INTO from the raw files in the Volume, then column comments from Urban's codebook
    silver  full rebuild of the cleaned tables and the quarantine
    gold    full rebuild of the six gold tables, their comments and keys

Every step writes one row to ops.run_log with rows in, rows quarantined and rows out, also when it fails.
Exit code 1 on failure, so the job stops.

Usage:
    python scripts/run_step.py --step silver
    python scripts/run_step.py --step bronze --raw-root /Volumes/workspace/bronze/raw/urban
    python scripts/run_step.py --step gold --schema-prefix test_ --run-id test-1
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import traceback
from datetime import datetime, timezone

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import bronze_ledger  # noqa: E402
import check_bronze  # noqa: E402
import check_gold  # noqa: E402
import check_silver  # noqa: E402
import ops_log  # noqa: E402
import run_sql  # noqa: E402

STEPS = ("bronze", "silver", "gold")
BRONZE_TABLES = list(check_bronze.TABLES)
SILVER_TABLES = [t for silvers, _ in check_silver.BALANCES.values() for t in silvers]
GOLD_TABLES = list(check_gold.KEYS)


def pulled_on(manifest: dict) -> str:
    """The pull date for bronze comments: the latest fetch time in the manifest, as YYYY-MM-DD."""
    times = [entry["fetched_at"] for entry in manifest["files"].values() if entry.get("fetched_at")]
    if not times:
        raise ValueError("manifest has no fetch times")
    return max(times)[:10]


def manifest_rows(manifest: dict) -> int:
    return sum(int(entry["rows"]) for entry in manifest["files"].values() if entry.get("file"))


def sql_files(repo_root: pathlib.Path, step: str) -> list[pathlib.Path]:
    files = sorted((repo_root / "sql" / step).glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"no SQL files in {repo_root / 'sql' / step}")
    return files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build one pipeline layer and log it.")
    parser.add_argument("--step", required=True, choices=STEPS)
    parser.add_argument("--run-id", default=None, help="default manual-<UTC time>")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None, help="default: the only warehouse")
    parser.add_argument(
        "--schema-prefix", type=run_sql.schema_prefix, default="", help="build prefixed schemas, e.g. test_"
    )
    parser.add_argument(
        "--raw-root",
        type=run_sql.volume_path,
        default=None,
        help="default /Volumes/<catalog>/bronze/raw/urban",
    )
    parser.add_argument("--manifest", default=None, help="default <raw-root>/manifest.json")
    parser.add_argument("--states", default="", help="recorded in ops.run_log")
    parser.add_argument("--years", default="", help="recorded in ops.run_log")
    parser.add_argument("--repo-root", default=str(SCRIPTS.parent))
    return parser


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import comment_bronze

    args = build_parser().parse_args(argv)
    repo_root = pathlib.Path(args.repo_root)
    prefix = args.schema_prefix
    run_id = args.run_id or "manual-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_root = (args.raw_root or f"/Volumes/{args.catalog}/bronze/raw/urban").rstrip("/")

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)

    def execute(sql: str):
        return run_sql.run_statement(client, warehouse_id, args.catalog, sql)

    def count(tables: list[str]) -> int:
        total = 0
        for table in tables:
            rows = run_sql.query_rows(
                client, warehouse_id, args.catalog, f"SELECT COUNT(*) FROM {run_sql.redirect(table, prefix)}"
            )
            total += int(rows[0][0])
        return total

    def ledger_state() -> dict[str, str]:
        sql = bronze_ledger.ledger_query(run_sql.redirect(bronze_ledger.LEDGER_TABLE, prefix))
        return {path: sha for path, sha in run_sql.query_rows(client, warehouse_id, args.catalog, sql)}

    def bronze_file_rows() -> dict[str, int]:
        found: dict[str, int] = {}
        for table in BRONZE_TABLES:
            try:
                rows = run_sql.query_rows(
                    client,
                    warehouse_id,
                    args.catalog,
                    f"SELECT _source_file, COUNT(*) FROM {run_sql.redirect(table, prefix)} "
                    "GROUP BY _source_file",
                )
            except run_sql.SqlError:
                continue  # first run: the table does not exist yet
            for source, count in rows:
                key = check_bronze.relative_file_key(source)
                found[key] = found.get(key, 0) + int(count)
        return found

    ops_log.ensure_ops_tables(client, warehouse_id, args.catalog, repo_root, prefix)
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    row = {
        "run_id": run_id,
        "step": args.step,
        "started_at": started,
        "states": args.states,
        "years": args.years,
    }
    print(f"step {args.step}, run {run_id}, catalog {args.catalog}, schema prefix '{prefix}'")
    try:
        variables = {"catalog": args.catalog, "raw_root": raw_root}
        if args.step in ("bronze", "gold"):  # bronze comments and gold.dataset_info carry the pull date
            manifest_path = pathlib.Path(args.manifest or f"{raw_root}/manifest.json")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            variables["pulled_on"] = pulled_on(manifest)
        if args.step == "bronze":
            row["rows_in"] = manifest_rows(manifest)
        elif args.step == "silver":
            row["rows_in"] = count(BRONZE_TABLES)
        else:
            row["rows_in"] = count(SILVER_TABLES)

        if args.step == "bronze":  # decide before loading which raw files are new, unchanged or revised
            files = bronze_ledger.manifest_files(manifest)
            plan = bronze_ledger.plan_loads(files, ledger_state(), bronze_file_rows())
            print(
                f"raw files: {len(plan.new)} new, {len(plan.unchanged)} unchanged, "
                f"{len(plan.revised)} revised, "
                f"{len(plan.bootstrap)} already in bronze (recorded once)"
            )

        for path in sql_files(repo_root, args.step):
            run_sql.run_file(client, warehouse_id, args.catalog, path, variables, prefix)

        if args.step == "bronze":
            table_for = {dataset: table for table, dataset in check_bronze.TABLES.items()}
            for path in plan.revised:  # COPY INTO skipped these (same path): replace their rows
                table = run_sql.redirect(table_for[files[path]["dataset"]], prefix)
                for statement in bronze_ledger.reload_statements(table, raw_root, path):
                    execute(statement)
                print(f"reloaded revised file {path} into {table}")
            entries = bronze_ledger.ledger_rows(
                plan, files, run_id, datetime.now(timezone.utc).replace(tzinfo=None)
            )
            if entries:
                execute(
                    ops_log.insert_statement(
                        run_sql.redirect(bronze_ledger.LEDGER_TABLE, prefix), list(entries[0]), entries
                    )
                )

        if args.step == "bronze":
            labels = comment_bronze.load_labels(repo_root / "docs" / "codebook" / "api-variables.json")
            for table in BRONZE_TABLES:
                commented = comment_bronze.comment_table(
                    execute,
                    lambda sql: run_sql.query_rows(client, warehouse_id, args.catalog, sql),
                    run_sql.redirect(table, prefix),
                    labels,
                    variables["pulled_on"],
                )
                print(f"commented {commented} columns on {run_sql.redirect(table, prefix)}")
            row["rows_out"] = count(BRONZE_TABLES)
        elif args.step == "silver":
            row["rows_quarantined"] = count(["silver.quarantine"])
            row["rows_out"] = count(SILVER_TABLES)
        else:
            row["rows_out"] = count(GOLD_TABLES)
        row["status"] = "succeeded"
    except Exception as exc:  # noqa: BLE001 - log the failure, then fail the task
        traceback.print_exc()
        row["status"] = "failed"
        row["message"] = f"{type(exc).__name__}: {exc}"

    row["ended_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    execute(ops_log.run_log_statement(row, prefix))
    print(
        f"{row['status'].upper()}: rows in {row.get('rows_in')}, quarantined {row.get('rows_quarantined')}, "
        f"out {row.get('rows_out')}"
    )
    return 0 if row["status"] == "succeeded" else 1


if __name__ == "__main__":
    exit_code = main()
    if exit_code:  # Databricks reports sys.exit(0) as a failure (D-009), so exit only on failure
        sys.exit(exit_code)
