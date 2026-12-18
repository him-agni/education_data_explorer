"""Publish the checked gold_next into gold in one transaction (v2 Phase 8 part C, D-052).

Before, publish replaced each gold table in turn (DEEP CLONE), so for a few seconds a reader could see new
tables beside old ones. Now every table is overwritten inside one BEGIN ATOMIC ... END block: readers see
the old gold or the new one, never a mix, and a failure leaves all of gold as it was.

Databricks writes in a transaction only to tables with the catalogManaged table feature, and runs no DDL
inside one. So:
  atomic          gold has the same tables, columns (name, type, order) and keys as gold_next: switch the
                  feature on where it is missing (in place, data and grants untouched), overwrite every
                  table in one block, then copy any changed table or column comments (metadata only).
  table_by_table  a release that adds a table or changes columns or keys: the previous table-by-table copy
                  (the caller's function), then the feature is switched on for every table, so the next
                  release is atomic again.

Comments: the gold SQL is staged by rewriting gold. to gold_next. everywhere, so gold_next's comments name
gold_next ("Join to gold_next.dmv_jurisdiction"). Both paths copy them with the staging schema's name changed
to the live one (live_wording), so the published comments name gold (found in the rebuild rehearsal, D-052).

run() takes the warehouse's query and execute functions, so it is tested with fakes (tests/test_publish.py).
Rollback is unchanged: RESTORE TABLE ... TO VERSION AS OF, per table (the block is one version of each).
"""

from __future__ import annotations

import re
from collections.abc import Callable

FEATURE = "delta.feature.catalogManaged"


def _schema_table(full: str) -> tuple[str, str]:
    schema, table = full.split(".")[-2:]
    return schema, table


def _columns(query: Callable, schema: str) -> dict[str, list[tuple[str, str, str]]]:
    rows = query(
        "SELECT table_name, column_name, ordinal_position, full_data_type, comment "
        f"FROM information_schema.columns WHERE table_schema = '{schema}'"
    )
    found: dict[str, list] = {}
    for table, column, _position, dtype, comment in sorted(rows, key=lambda r: (r[0], int(r[2]))):
        found.setdefault(table, []).append((column, (dtype or "").lower(), comment or ""))
    return found


def _table_comments(query: Callable, schema: str) -> dict[str, str]:
    rows = query(f"SELECT table_name, comment FROM information_schema.tables WHERE table_schema = '{schema}'")
    return {table: comment or "" for table, comment in rows}


def _keys(query: Callable, schema: str) -> set[tuple[str, str, str]]:
    rows = query(
        "SELECT table_name, constraint_name, constraint_type FROM information_schema.table_constraints "
        f"WHERE table_schema = '{schema}' AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')"
    )
    return {tuple(r) for r in rows}


def read_metadata(pairs: list[tuple[str, str]], query: Callable) -> tuple:
    """(pairs, staged columns, live columns, staged keys, live keys, staged comments, live comments)."""
    staged_schema, live_schema = _schema_table(pairs[0][0])[0], _schema_table(pairs[0][1])[0]
    return (
        pairs,
        _columns(query, staged_schema),
        _columns(query, live_schema),
        _keys(query, staged_schema),
        _keys(query, live_schema),
        _table_comments(query, staged_schema),
        _table_comments(query, live_schema),
    )


def plan(pairs, staged_cols, live_cols, staged_keys, live_keys, *_comments) -> tuple[str, str]:
    """('atomic' or 'table_by_table', why)."""
    names = [(_schema_table(s)[1], _schema_table(live)[1]) for s, live in pairs]
    for staged, live in names:
        if live not in live_cols:
            return "table_by_table", f"{live} is not in gold yet"
        shape = [(c, t) for c, t, _ in staged_cols.get(staged, [])]
        if shape != [(c, t) for c, t, _ in live_cols[live]]:
            return "table_by_table", f"the columns of {live} changed"
    published = {live for _, live in names}
    if {k for k in staged_keys if k[0] in published} != {k for k in live_keys if k[0] in published}:
        return "table_by_table", "the keys changed"
    return "atomic", "same tables, columns and keys"


def atomic_sql(pairs: list[tuple[str, str]]) -> str:
    body = "".join(f"  INSERT OVERWRITE {live} SELECT * FROM {staged};\n" for staged, live in pairs)
    return f"BEGIN ATOMIC\n{body}END"


def enable_sql(live: str) -> str:
    return f"ALTER TABLE {live} SET TBLPROPERTIES ('{FEATURE}' = 'supported')"


def _quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "''") + "'"


def live_wording(comment: str, staged_schema: str, live_schema: str) -> str:
    """A staged comment as the published table should read: gold_next.x -> gold.x (r8_gold_next.x ->
    r8_gold.x). The word boundary leaves a longer name alone (r8_gold_next is not gold_next)."""
    return re.sub(rf"\b{re.escape(staged_schema)}\.", f"{live_schema}.", comment)


def comment_sql(pairs, staged_cols, live_cols, staged_comments, live_comments) -> list[str]:
    """COMMENT statements for the table and column comments that differ, gold_next's wording winning, with the
    live schema's name in place of the staging schema's."""
    out = []
    for staged, live in pairs:
        (s_schema, s_table), (l_schema, l_table) = _schema_table(staged), _schema_table(live)
        wanted = live_wording(staged_comments.get(s_table, ""), s_schema, l_schema)
        if wanted != live_comments.get(l_table, ""):
            out.append(f"COMMENT ON TABLE {live} IS {_quote(wanted)}")
        live_by_name = {c: comment for c, _, comment in live_cols.get(l_table, [])}
        for column, _, comment in staged_cols.get(s_table, []):
            wanted = live_wording(comment, s_schema, l_schema)
            if wanted != live_by_name.get(column, ""):
                out.append(f"COMMENT ON COLUMN {live}.{column} IS {_quote(wanted)}")
    return out


def _managed(query: Callable, live: str) -> bool:
    return any(row[0] == FEATURE for row in query(f"SHOW TBLPROPERTIES {live}"))


def run(
    pairs: list[tuple[str, str]],
    query: Callable[[str], list[list]],
    execute: Callable[[str], object],
    table_by_table: Callable[[], None] | None = None,
) -> tuple[str, str]:
    """Publish every (staged, live) pair. Returns (mode, why)."""
    metadata = read_metadata(pairs, query)
    mode, why = plan(*metadata)
    if mode == "table_by_table":
        if table_by_table is None:
            raise RuntimeError(f"cannot publish in one transaction: {why}")
        table_by_table()
        for _, live in pairs:  # recreated by the copy: switch the feature on for the next release
            execute(enable_sql(live))
        metadata = read_metadata(pairs, query)  # the copy brought gold_next's comments: name gold in them
    else:
        for _, live in pairs:
            if not _managed(query, live):
                execute(enable_sql(live))
        execute(atomic_sql(pairs))
    _, staged_cols, live_cols, _, _, staged_comments, live_comments = metadata
    for statement in comment_sql(pairs, staged_cols, live_cols, staged_comments, live_comments):
        execute(statement)
    return mode, why
