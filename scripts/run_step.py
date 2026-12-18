"""Build one pipeline layer (bronze, silver or gold), or publish gold, and log it in ops.run_log.

    bronze   COPY INTO from the raw files in the Volume, then column comments from Urban's codebook
    silver   full rebuild of the cleaned tables and the quarantine
    gold     full rebuild of the gold tables and dataset_info, their comments and keys, in the staging
             schema gold_next (D-035)
    publish  copy the checked gold_next into gold, the tables the app and Genie read (after check_gold),
             in one transaction (scripts/publish.py, D-052)

--sources (default urban) names the raw sources to load (D-043). Urban's files are in --raw-root and its SQL
in sql/bronze/*.sql. Each other source's files are in the folder of its name beside --raw-root, with its
manifest, and its SQL in sql/bronze/<source>/*.sql. Pass the same --sources to every step, so the row counts
in ops.run_log cover the same tables.

Every step writes one row to ops.run_log with rows in, rows quarantined and rows out, also when it fails.
Exit code 1 on failure, so the job stops.

Usage:
    python scripts/run_step.py --step silver
    python scripts/run_step.py --step bronze --raw-root /Volumes/workspace/bronze/raw/urban
    python scripts/run_step.py --step gold --schema-prefix test_ --run-id test-1
    python scripts/run_step.py --step bronze --schema-prefix v2_ \
        --raw-root /Volumes/workspace/v2_bronze/raw/urban --manifest raw/v2/urban/manifest.json \
        --sources urban,census,hrsa,zillow
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
import traceback
from datetime import UTC, datetime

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
import publish as publish_gold  # noqa: E402
import run_sql  # noqa: E402

STEPS = ("bronze", "silver", "gold", "publish")
SILVER_TABLES = [t for silvers, _ in check_silver.BALANCES.values() for t in silvers]
GOLD_TABLES = list(check_gold.KEYS)
PUBLISHED = [*GOLD_TABLES, "gold.dataset_info"]  # what publish copies from gold_next to gold (D-035)
KEYS_SQL = pathlib.Path("sql/gold/900_comments_and_keys.sql")


def constraint_drops(rows: list[list], schema: str) -> list[str]:
    """ALTER TABLE ... DROP CONSTRAINT for (table, name, type) rows: foreign keys first, then primary keys."""
    ordered = sorted(rows, key=lambda r: 0 if "FOREIGN" in (r[2] or "").upper() else 1)
    return [f"ALTER TABLE {schema}.{table} DROP CONSTRAINT IF EXISTS {name}" for table, name, _ in ordered]


def pulled_on(manifest: dict) -> str:
    """The pull date for bronze comments: the latest fetch time in the manifest, as YYYY-MM-DD."""
    times = [entry["fetched_at"] for entry in manifest["files"].values() if entry.get("fetched_at")]
    if not times:
        raise ValueError("manifest has no fetch times")
    return max(times)[:10]


def manifest_rows(manifest: dict) -> int:
    return sum(int(entry["rows"]) for entry in manifest["files"].values() if entry.get("file"))


def bronze_sql(repo_root: pathlib.Path, sources: list[str]) -> list[tuple[str, pathlib.Path]]:
    """(source, SQL file) in run order: Urban's sql/bronze/*.sql, then sql/bronze/<source>/ of each other."""
    return [
        (source, path)
        for source in sources
        for path in sql_files(repo_root, "bronze" if source == "urban" else f"bronze/{source}")
    ]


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
    parser.add_argument("--manifest", default=None, help="Urban's manifest, default <raw-root>/manifest.json")
    parser.add_argument(
        "--sources",
        type=check_bronze.parse_sources,
        default=["urban"],
        help=f"raw sources to load, from {','.join(check_bronze.SOURCES)} (default urban)",
    )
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
    run_id = args.run_id or "manual-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw_root = (args.raw_root or f"/Volumes/{args.catalog}/bronze/raw/urban").rstrip("/")
    bronze_tables = check_bronze.tables_for(args.sources)

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)

    def execute(sql: str):
        return run_sql.run_statement(client, warehouse_id, args.catalog, sql)

    def name(table: str, staged: bool = False) -> str:
        full = run_sql.redirect(table, prefix)
        return run_sql.stage_gold(full, prefix) if staged else full

    def count(tables: list[str], staged: bool = False) -> int:
        total = 0
        for table in tables:
            rows = run_sql.query_rows(
                client, warehouse_id, args.catalog, f"SELECT COUNT(*) FROM {name(table, staged)}"
            )
            total += int(rows[0][0])
        return total

    def drop_constraints(schema: str) -> None:
        rows = run_sql.query_rows(
            client,
            warehouse_id,
            args.catalog,
            "SELECT table_name, constraint_name, constraint_type FROM information_schema.table_constraints "
            f"WHERE table_schema = '{schema}' AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')",
        )
        for statement in constraint_drops(rows, schema):
            execute(statement)

    def publish() -> str:
        """Publish the checked gold_next into gold in one transaction (D-052), or table by table when a
        release changes tables, columns or keys. Runs only after check_gold passed on gold_next. Returns
        how it published, for ops.run_log. Rollback: RESTORE TABLE ... TO VERSION AS OF, per table."""
        pairs = [(name(table, staged=True), name(table)) for table in PUBLISHED]
        mode, why = publish_gold.run(
            pairs,
            lambda sql: run_sql.query_rows(client, warehouse_id, args.catalog, sql),
            execute,
            table_by_table=copy_table_by_table,
        )
        print(f"published {len(pairs)} tables {mode.replace('_', ' ')}: {why}")
        for table in PUBLISHED:
            staged_rows, live_rows = count([table], staged=True), count([table])
            if staged_rows != live_rows:
                raise RuntimeError(f"{table}: {staged_rows} rows staged but {live_rows} published")
        return f"published {mode.replace('_', ' ')}: {why}"

    def copy_table_by_table() -> None:
        """The previous publish (D-035), for a release that changes tables, columns or keys. DEEP CLONE keeps
        each table's grants, and copies its keys too (pointing at gold_next), so the copied keys are dropped
        and the project's keys re-added."""
        live = f"{prefix}gold"
        drop_constraints(live)
        for table in PUBLISHED:
            execute(f"CREATE OR REPLACE TABLE {name(table)} DEEP CLONE {name(table, staged=True)}")
            print(f"published {name(table, staged=True)} -> {name(table)}")
        drop_constraints(live)
        run_sql.run_file(
            client, warehouse_id, args.catalog, repo_root / KEYS_SQL, {"catalog": args.catalog}, prefix
        )

    def ledger_state() -> dict[str, str]:
        sql = bronze_ledger.ledger_query(run_sql.redirect(bronze_ledger.LEDGER_TABLE, prefix))
        return {path: sha for path, sha in run_sql.query_rows(client, warehouse_id, args.catalog, sql)}

    def bronze_file_rows() -> dict[str, int]:
        found: dict[str, int] = {}
        for table in bronze_tables:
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
                key = check_bronze.relative_file_key(source, check_bronze.BRONZE[table].source)
                found[key] = found.get(key, 0) + int(count)
        return found

    ops_log.ensure_ops_tables(client, warehouse_id, args.catalog, repo_root, prefix)
    started = datetime.now(UTC).replace(tzinfo=None)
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
            manifest_path = args.manifest or f"{raw_root}/manifest.json"
            manifest = check_bronze.load_manifests(manifest_path, args.sources)
            variables["pulled_on"] = manifest["pulled_on"]["urban"]
        if args.step == "bronze":
            row["rows_in"] = manifest_rows(manifest)
        elif args.step == "silver":
            row["rows_in"] = count(bronze_tables)
        elif args.step == "publish":
            row["rows_in"] = count(PUBLISHED, staged=True)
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

        if args.step == "publish":
            row["message"] = publish()
        stage = (lambda sql: run_sql.stage_gold(sql, prefix)) if args.step == "gold" else None
        if args.step == "bronze":  # each source's SQL reads its own folder and names its own pull date
            for source, path in bronze_sql(repo_root, args.sources):
                own = {
                    **variables,
                    "raw_root": check_bronze.source_root(raw_root, source),
                    "pulled_on": manifest["pulled_on"][source],
                }
                run_sql.run_file(client, warehouse_id, args.catalog, path, own, prefix)
        for path in sql_files(repo_root, args.step) if args.step not in ("bronze", "publish") else []:
            run_sql.run_file(client, warehouse_id, args.catalog, path, variables, prefix, transform=stage)

        if args.step == "bronze":
            table_for = {dataset: table for table, dataset in check_bronze.TABLES.items()}
            for path in plan.revised:  # COPY INTO skipped these (same path): replace their rows
                bronze_table = table_for[files[path]["dataset"]]
                table = run_sql.redirect(bronze_table, prefix)
                fmt = check_bronze.BRONZE[bronze_table].fmt
                reload = bronze_ledger.reload_plan(table, raw_root, path, fmt)
                try:
                    for statement in reload.stage:
                        execute(statement)
                    staged = int(
                        run_sql.query_rows(client, warehouse_id, args.catalog, reload.count_sql)[0][0]
                    )
                    if staged != files[path]["rows"]:
                        raise RuntimeError(
                            f"{path}: staged {staged} rows, the manifest says {files[path]['rows']}; "
                            "bronze not changed"
                        )
                    execute(reload.replace)
                finally:
                    execute(reload.cleanup)
                print(f"reloaded revised file {path} into {table} ({staged} rows, swapped in one statement)")
            entries = bronze_ledger.ledger_rows(plan, files, run_id, datetime.now(UTC).replace(tzinfo=None))
            if entries:
                execute(
                    ops_log.insert_statement(
                        run_sql.redirect(bronze_ledger.LEDGER_TABLE, prefix), list(entries[0]), entries
                    )
                )

        if args.step == "bronze":
            labels = comment_bronze.all_labels(repo_root / "docs" / "codebook")
            for table in bronze_tables:
                source = check_bronze.BRONZE[table].source
                commented = comment_bronze.comment_table(
                    execute,
                    lambda sql: run_sql.query_rows(client, warehouse_id, args.catalog, sql),
                    run_sql.redirect(table, prefix),
                    labels[source],
                    manifest["pulled_on"][source],
                    source,
                )
                print(f"commented {commented} columns on {run_sql.redirect(table, prefix)}")
            row["rows_out"] = count(bronze_tables)
        elif args.step == "silver":
            row["rows_quarantined"] = count(["silver.quarantine"])
            row["rows_out"] = count(SILVER_TABLES)
        elif args.step == "gold":
            row["rows_out"] = count(GOLD_TABLES, staged=True)  # built in gold_next; publish copies it to gold
        else:
            row["rows_out"] = count(PUBLISHED)
        row["status"] = "succeeded"
    except Exception as exc:  # noqa: BLE001 - log the failure, then fail the task
        traceback.print_exc()
        row["status"] = "failed"
        row["message"] = f"{type(exc).__name__}: {exc}"

    row["ended_at"] = datetime.now(UTC).replace(tzinfo=None)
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
