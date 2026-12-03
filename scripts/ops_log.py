"""Write the pipeline's own records: ops.run_log (one row per step) and ops.dq_results (one row per rule).

The statement builders are pure and unit-tested. Values are written as SQL literals, quoted here, because the
warehouse runs one plain statement at a time.
"""

from __future__ import annotations

import math
import pathlib
from datetime import datetime

OPS_TABLES_SQL = pathlib.Path("sql/ops/010_ops_tables.sql")

RUN_LOG_COLUMNS = [
    "run_id",
    "step",
    "started_at",
    "ended_at",
    "status",
    "rows_in",
    "rows_quarantined",
    "rows_out",
    "states",
    "years",
    "message",
]
DQ_COLUMNS = [
    "run_id",
    "checked_at",
    "layer",
    "rule_id",
    "table_name",
    "description",
    "observed",
    "warn_above",
    "fail_above",
    "status",
    "detail",
]
MAX_TEXT = 2000  # keep error messages and details readable in a table cell


def sql_literal(value, limit: int | None = MAX_TEXT) -> str:
    """A Python value as a SQL literal: NULL, a number, a TIMESTAMP or a quoted string.

    Strings are cut at `limit` characters (run log messages); limit=None keeps them whole (app events, D-035).
    """
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "NULL"
        return repr(value)
    if isinstance(value, datetime):
        return f"TIMESTAMP '{value.strftime('%Y-%m-%d %H:%M:%S')}'"
    text = str(value) if limit is None else str(value)[:limit]
    text = text.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{text}'"


def insert_statement(table: str, columns: list[str], rows: list[dict], limit: int | None = MAX_TEXT) -> str:
    """One INSERT with a VALUES row per dict. Missing keys become NULL. limit=None keeps text whole."""
    if not rows:
        raise ValueError("no rows to insert")
    values = ",\n".join(
        "(" + ", ".join(sql_literal(row.get(c), limit) for c in columns) + ")" for row in rows
    )
    return f"INSERT INTO {table} ({', '.join(columns)}) VALUES\n{values}"


def run_log_statement(row: dict, schema_prefix: str = "") -> str:
    return insert_statement(f"{schema_prefix}ops.run_log", RUN_LOG_COLUMNS, [row])


def dq_results_statement(rows: list[dict], schema_prefix: str = "") -> str:
    return insert_statement(f"{schema_prefix}ops.dq_results", DQ_COLUMNS, rows)


def ensure_ops_tables(client, warehouse_id: str, catalog: str, repo_root: pathlib.Path, schema_prefix: str):
    """Create the ops tables if they are missing (CREATE TABLE IF NOT EXISTS, safe to repeat)."""
    import run_sql

    text = (repo_root / OPS_TABLES_SQL).read_text(encoding="utf-8")
    for statement in run_sql.split_statements(text):
        run_sql.run_statement(client, warehouse_id, catalog, run_sql.redirect(statement, schema_prefix))
