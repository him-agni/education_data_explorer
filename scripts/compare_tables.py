"""Prove two builds are identical: compare every table of a layer in two schema sets, by row count and hash.

Used for the definition-of-done check "re-running from raw files gives identical gold tables": build a second
copy with the job (schema_prefix=test_), then compare it with the real one.

Each table is fingerprinted as (row count, sum of a 64-bit hash of every row). The sum does not depend on row
order. Lineage columns whose names start with "_" (_ingested_at, _source_file) and quarantined_at record when
a row was loaded, so they are left out: they differ between two builds by design.

Usage:
    python scripts/compare_tables.py --right-prefix test_                 # silver and gold vs test_*
    python scripts/compare_tables.py --layers gold --right-prefix test_
Exit code 0 when every table matches, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import sys

SKIPPED_COLUMNS = {"quarantined_at"}


def kept_columns(columns: list[str]) -> list[str]:
    """Columns that describe the data, not when it was loaded."""
    return [c for c in columns if not c.startswith("_") and c not in SKIPPED_COLUMNS]


def fingerprint_sql(table: str, columns: list[str]) -> str:
    cols = ", ".join(f"`{c}`" for c in columns)
    return f"SELECT COUNT(*), COALESCE(SUM(CAST(xxhash64({cols}) AS DECIMAL(38, 0))), 0) FROM {table}"


def compare(left: dict[str, tuple], right: dict[str, tuple]) -> list[str]:
    """Problems between two {table: (rows, hash)} maps keyed by unprefixed table name."""
    problems = []
    for table in sorted(set(left) | set(right)):
        if table not in right:
            problems.append(f"{table}: missing on the right")
        elif table not in left:
            problems.append(f"{table}: missing on the left")
        elif left[table] != right[table]:
            problems.append(f"{table}: left {left[table]} vs right {right[table]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import run_sql

    parser = argparse.ArgumentParser(description="Compare two builds of the same layers.")
    parser.add_argument("--layers", default="silver,gold")
    parser.add_argument("--left-prefix", default="")
    parser.add_argument("--right-prefix", required=True)
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)

    def rows(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse_id, args.catalog, sql)

    def fingerprints(schema: str) -> dict[str, tuple]:
        tables = rows(
            "SELECT table_name FROM information_schema.tables "
            f"WHERE table_schema = '{schema}' AND table_type <> 'VIEW' ORDER BY 1"
        )
        result = {}
        for (name,) in tables:
            columns = [
                r[0]
                for r in rows(
                    "SELECT column_name FROM information_schema.columns "
                    f"WHERE table_schema = '{schema}' AND table_name = '{name}' ORDER BY ordinal_position"
                )
            ]
            count, digest = rows(fingerprint_sql(f"{schema}.{name}", kept_columns(columns)))[0]
            result[name] = (int(count), digest)
        return result

    failed = False
    for layer in args.layers.split(","):
        left_schema, right_schema = f"{args.left_prefix}{layer}", f"{args.right_prefix}{layer}"
        left, right = fingerprints(left_schema), fingerprints(right_schema)
        problems = compare(left, right)
        print(f"{layer}: {left_schema} vs {right_schema}, {len(left)} tables")
        for table in sorted(left):
            mark = "same" if left.get(table) == right.get(table) else "DIFF"
            print(f"   {mark} {table}: {left[table][0]} rows")
        for problem in problems:
            print(f"   PROBLEM {problem}")
        failed = failed or bool(problems)
    print("result:", "IDENTICAL" if not failed else "DIFFERENT")
    return 1 if failed else 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
