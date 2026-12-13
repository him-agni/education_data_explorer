"""Check that the app's service principal holds exactly the grants in sql/governance/grants.sql: none missing,
none extra. Extra privileges are how least privilege erodes, so they fail too.

It looks at the catalog, the project schemas (bronze, silver, gold, gold_next, ops, ops_backup), every
table in them and every volume in bronze and ops, and compares what SHOW GRANTS reports for the app's
identity with EXPECTED below (keep the two files in step).

Usage:
    python scripts/check_grants.py --app dmv-school-explorer
Exit code 0 when the grants on the inspected objects match exactly, 1 otherwise. Inspected: the catalog, the
six project schemas, every table in them, and the volumes in bronze and ops. Not inspected: other catalogs,
functions, workspace permissions and group membership.
"""

from __future__ import annotations

import argparse
import os
import sys

SCHEMAS = ("bronze", "silver", "gold", "gold_next", "ops", "ops_backup")
# Tables the app may read: the Genie tables and dataset_info (the data-as-of line), one by one (D-035).
APP_TABLES = (
    "state_year_enrollment",
    "district_year_enrollment",
    "district_year_grade",
    "district_year_demographics",
    "district_year_grade_demographics",
    "school_year_profile",
    "school_openings_closings",
    "district_year_measures",
    "school_year_measures",
    "dmv_jurisdiction",  # D-044
    "school_neighborhood_poverty",  # D-044
    "area_profile",  # D-044
    "dataset_info",
)


def expected_grants(catalog: str) -> set[tuple[str, str, str]]:
    """(object type, object, privilege) the app must hold: the content of sql/governance/grants.sql."""
    return {
        ("CATALOG", catalog, "USE CATALOG"),
        ("SCHEMA", f"{catalog}.gold", "USE SCHEMA"),
        *(("TABLE", f"{catalog}.gold.{table}", "SELECT") for table in APP_TABLES),
        ("SCHEMA", f"{catalog}.ops", "USE SCHEMA"),
        ("VOLUME", f"{catalog}.ops.app_event_files", "WRITE VOLUME"),
        ("VOLUME", f"{catalog}.ops.app_event_files", "READ VOLUME"),  # needed to write a file (D-032)
    }


def without_catalog(grants: set) -> set:
    """The grants below catalog level: what the pipeline service principal can read.

    It owns the schemas, not the catalog, and SHOW GRANTS on the catalog needs MANAGE on it. The smoke test,
    run by a person, checks every level.
    """
    return {g for g in grants if g[0] != "CATALOG"}


def collect_grants(rows, catalog: str, principal: str, skip_catalog: bool = False) -> tuple[set, int]:
    """(grants the principal holds on the inspected objects, objects inspected). Shared with smoke_test.py, so
    both always look at the same objects. rows(sql) runs one query."""
    actual: set[tuple[str, str, str]] = set()
    checked = 0
    if not skip_catalog:
        actual |= parse_show_grants(rows(f"SHOW GRANTS `{principal}` ON CATALOG {catalog}"), principal)
        checked += 1
    for schema in SCHEMAS:
        actual |= parse_show_grants(
            rows(f"SHOW GRANTS `{principal}` ON SCHEMA {catalog}.{schema}"), principal
        )
        checked += 1
    for schema in SCHEMAS:  # every table in every project schema (D-035; before, gold and ops only)
        for (table,) in rows(
            f"SELECT table_name FROM {catalog}.information_schema.tables WHERE table_schema = '{schema}'"
        ):
            name = f"{catalog}.{schema}.{table}"
            actual |= parse_show_grants(rows(f"SHOW GRANTS `{principal}` ON TABLE {name}"), principal)
            checked += 1
    for schema, volume in rows(
        f"SELECT volume_schema, volume_name FROM {catalog}.information_schema.volumes "
        "WHERE volume_schema IN ('bronze', 'ops')"
    ):
        name = f"{catalog}.{schema}.{volume}"
        actual |= parse_show_grants(rows(f"SHOW GRANTS `{principal}` ON VOLUME {name}"), principal)
        checked += 1
    return actual, checked


def compare(expected: set, actual: set) -> tuple[list, list]:
    """(missing, extra), each sorted."""
    return sorted(expected - actual), sorted(actual - expected)


def parse_show_grants(rows: list[list], principal: str) -> set[tuple[str, str, str]]:
    """SHOW GRANTS rows are [principal, privilege, object type, object]. Keep only this principal's."""
    return {(r[2].upper(), r[3], r[1].upper()) for r in rows if r[0] == principal}


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import run_sql

    parser = argparse.ArgumentParser(description="Check the app's grants against sql/governance/grants.sql.")
    parser.add_argument("--app", default="dmv-school-explorer")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument(
        "--skip-catalog",
        action="store_true",
        help="schemas, tables and volumes only (the daily job's identity)",
    )
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)
    principal = client.apps.get(args.app).service_principal_client_id

    def rows(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse_id, args.catalog, sql)

    actual, checked = collect_grants(rows, args.catalog, principal, args.skip_catalog)
    expected = expected_grants(args.catalog)
    missing, extra = compare(without_catalog(expected) if args.skip_catalog else expected, actual)
    print(f"app {args.app}: {len(actual)} grants found on {checked} objects")
    for grant in sorted(actual):
        print(f"   {'OK   ' if grant not in extra else 'EXTRA'} {grant[2]} on {grant[0].lower()} {grant[1]}")
    for grant in missing:
        print(f"   MISSING {grant[2]} on {grant[0].lower()} {grant[1]}")
    ok = not missing and not extra
    print("result:", "grants match sql/governance/grants.sql" if ok else "grants differ")
    return 0 if ok else 1


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
