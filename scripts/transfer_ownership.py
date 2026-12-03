"""Hand every existing table and view in the project's schemas to a new owner (D-032).

Needed once, when the jobs moved from the maintainer's account to the pipeline service principal: tables the
pipeline replaces (CREATE OR REPLACE) must be owned by the identity that runs it. Tables created later are
owned by the service principal anyway. Safe to repeat: objects that already have the owner are skipped.

Usage (as a workspace admin):
    python scripts/transfer_ownership.py --to <application id of the pipeline service principal>
    python scripts/transfer_ownership.py --to <application id> --dry-run
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import run_sql

SCHEMAS = ("bronze", "silver", "gold", "gold_next", "ops", "ops_backup")
PRINCIPAL = re.compile(r"[A-Za-z0-9@._+-]{1,255}")


def statements(rows: list[list], new_owner: str, catalog: str) -> tuple[list[str], list[str]]:
    """(ALTER TABLE ... OWNER TO for every table not yet owned by new_owner, views left behind).

    Views are not handed over: Databricks lets only an admin give a view to anyone but a group. The project's
    views are silver intermediates that the silver step recreates on every run, so they are dropped and
    come back owned by the service principal.
    """
    alter, views = [], []
    for schema, name, kind, owner in rows:
        if owner == new_owner:
            continue
        if "VIEW" in (kind or "").upper():
            views.append(f"{catalog}.{schema}.{name}")
        else:
            alter.append(f"ALTER TABLE {catalog}.{schema}.{name} OWNER TO `{new_owner}`")
    return alter, views


def principal(text: str) -> str:
    if not PRINCIPAL.fullmatch(text or ""):
        raise argparse.ArgumentTypeError(f"not a principal name: {text!r}")
    return text


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    parser = argparse.ArgumentParser(description="Hand the project's tables to a new owner.")
    parser.add_argument("--to", required=True, type=principal, help="application ID or user name")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)
    schemas = ", ".join(f"'{s}'" for s in SCHEMAS)
    rows = run_sql.query_rows(
        client,
        warehouse_id,
        args.catalog,
        "SELECT table_schema, table_name, table_type, table_owner FROM information_schema.tables "
        f"WHERE table_schema IN ({schemas}) ORDER BY 1, 2",
    )
    todo, views = statements(rows, args.to, args.catalog)
    print(f"{len(rows)} tables and views, {len(todo)} tables to hand over")
    for statement in todo:
        print(("  would run: " if args.dry_run else "  ") + statement.replace(args.to, "<new owner>"))
        if not args.dry_run:
            run_sql.run_statement(client, warehouse_id, args.catalog, statement)
    for view in views:
        print(
            f"  view {view}: drop it (DROP VIEW {view}); the next silver run recreates it with the new owner"
        )
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
