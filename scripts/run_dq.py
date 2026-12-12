"""Run the data-quality rules for one layer, print them, and record them in ops.dq_results.

Exit code 1 when any rule fails, so the pipeline job stops before the next layer is built. Warnings are
recorded and printed but do not stop anything. Rules and limits are in scripts/dq.py.

Usage:
    python scripts/run_dq.py --layer silver                      # check and record (run ID manual-<time>)
    python scripts/run_dq.py --layer bronze --no-record          # check only, write nothing
    python scripts/run_dq.py --layer gold --years 2015-2024 --run-id 1234
In the job, the manifest is read from the Volume: --manifest /Volumes/<catalog>/bronze/raw/urban/manifest.json
With --sources the bronze rules also check the other raw sources (D-043); their manifests are read from the
folders beside the Urban manifest's folder:
    python scripts/run_dq.py --layer bronze --schema-prefix v2_ --manifest raw/v2/urban/manifest.json \
        --sources urban,census,hrsa,zillow
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
from datetime import UTC, datetime

try:  # a Databricks spark_python_task may not define __file__
    SCRIPTS = pathlib.Path(__file__).resolve().parent
except NameError:
    SCRIPTS = pathlib.Path(sys.argv[0]).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import check_bronze  # noqa: E402
import dq  # noqa: E402
import ops_log  # noqa: E402
import run_sql  # noqa: E402

LAYERS = ("bronze", "silver", "gold", "monitor")


def evaluate(rule: dq.Rule, query: dq.Query) -> tuple[float | None, str, str]:
    """Measure one rule. A measurement that raises is recorded as a fail with the error as detail."""
    try:
        observed, detail = rule.measure(query)
    except Exception as exc:  # noqa: BLE001 - a broken check must fail loudly, never pass
        return None, "fail", f"check could not run: {type(exc).__name__}: {exc}"
    return observed, dq.grade(observed, rule.fail_above, rule.warn_above), detail


def format_line(rule: dq.Rule, observed: float | None, status: str, detail: str) -> str:
    shown = "n/a" if observed is None else f"{observed:g}"
    limits = []
    if rule.warn_above is not None:
        limits.append(f"warn>{rule.warn_above:g}")
    if rule.fail_above is not None:
        limits.append(f"fail>{rule.fail_above:g}")
    return f"   {status.upper():4} {rule.rule_id}: {shown} ({', '.join(limits)})  {detail}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run data-quality rules for one layer.")
    parser.add_argument("--layer", required=True, choices=LAYERS)
    parser.add_argument("--run-id", default=None, help="default manual-<UTC time>")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None, help="default: the only warehouse")
    parser.add_argument(
        "--schema-prefix", type=run_sql.schema_prefix, default="", help="check prefixed schemas, e.g. test_"
    )
    parser.add_argument("--manifest", default="manifests/urban_manifest.json", help="pull manifest (bronze)")
    parser.add_argument(
        "--sources",
        type=check_bronze.parse_sources,
        default=["urban"],
        help=f"raw sources to check in bronze, from {','.join(check_bronze.SOURCES)} (default urban)",
    )
    parser.add_argument("--years", default="2015-2024", help="years expected in gold, e.g. 2015-2024")
    parser.add_argument("--states", default="51", help="state FIPS codes expected in gold, e.g. 51,24,11")
    parser.add_argument(
        "--gold-schema",
        type=run_sql.identifier,
        default="gold",
        help="gold_next checks the staged build (D-035)",
    )
    parser.add_argument("--repo-root", default=str(SCRIPTS.parent))
    parser.add_argument("--no-record", action="store_true", help="print only, do not write ops.dq_results")
    return parser


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import pull_urban

    args = build_parser().parse_args(argv)
    run_id = args.run_id or "manual-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    manifest = None
    if args.layer == "bronze":
        manifest = check_bronze.load_manifests(args.manifest, args.sources)
    rules = dq.build_rules(
        args.layer,
        args.schema_prefix,
        manifest,
        pull_urban.parse_years(args.years),
        args.gold_schema,
        pull_urban.parse_states(args.states),
    )

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)

    def query(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse_id, args.catalog, sql)

    print(f"data-quality rules: layer {args.layer}, run {run_id}, {len(rules)} rules")
    records = []
    for rule in rules:
        observed, status, detail = evaluate(rule, query)
        print(format_line(rule, observed, status, detail))
        records.append(
            {
                "run_id": run_id,
                "checked_at": datetime.now(UTC).replace(tzinfo=None),
                "layer": rule.layer,
                "rule_id": rule.rule_id,
                "table_name": rule.table,
                "description": rule.description,
                "observed": observed,
                "warn_above": None if rule.warn_above is None else float(rule.warn_above),
                "fail_above": None if rule.fail_above is None else float(rule.fail_above),
                "status": status,
                "detail": detail,
            }
        )

    counts = {s: sum(r["status"] == s for r in records) for s in dq.STATUSES}
    overall = dq.worst([r["status"] for r in records])
    print(f"result: {overall.upper()} ({counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail)")

    if not args.no_record:
        ops_log.ensure_ops_tables(
            client, warehouse_id, args.catalog, pathlib.Path(args.repo_root), args.schema_prefix
        )
        run_sql.run_statement(
            client, warehouse_id, args.catalog, ops_log.dq_results_statement(records, args.schema_prefix)
        )
        print(f"recorded {len(records)} rows in {args.schema_prefix}ops.dq_results")
    return 1 if overall == "fail" else 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:  # Databricks reports sys.exit(0) as a failure (D-009), so exit only on failure
        sys.exit(exit_code)
