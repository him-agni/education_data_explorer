"""Run the repo's .sql files on a Databricks SQL warehouse, one statement at a time.

Files use two-part names (bronze.ccd_enrollment) and the placeholder ${catalog}
where a full path is unavoidable (for example Volume paths). The catalog is also
set as the session catalog, so two-part names resolve inside it.

Usage:
    python scripts/run_sql.py sql/silver/*.sql --catalog workspace
    python scripts/run_sql.py sql/bronze/*.sql --set raw_root=/Volumes/workspace/bronze/raw/urban \
        --set pulled_on=2026-11-25
    python scripts/run_sql.py sql/silver/*.sql --schema-prefix test_   # scratch schemas test_bronze, ...
The pipeline job runs the same files through scripts/run_step.py.

Auth uses the Databricks CLI profile (--profile, or DATABRICKS_CONFIG_PROFILE).
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys
import time

PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
TERMINAL_STATES = {"SUCCEEDED", "FAILED", "CANCELED", "CLOSED"}
LAYER_NAME = re.compile(r"\b(bronze|silver|gold|ops)\.")


IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
SCHEMA_PREFIX = re.compile(r"[a-z0-9_]{0,32}")
VOLUME_PATH = re.compile(r"/Volumes(/[A-Za-z0-9_][A-Za-z0-9_.=-]*){3,}/?")


class SqlError(Exception):
    """A statement failed, or a placeholder had no value."""


# Argument checks. Catalog names, schema prefixes and Volume paths are pasted into SQL text (they cannot be
# statement parameters), and job parameters can be changed per run, so each is held to a safe shape here.
def identifier(text: str) -> str:
    """argparse type: a plain catalog or schema name."""
    if not IDENTIFIER.fullmatch(text or ""):
        raise argparse.ArgumentTypeError(f"not a plain name (letters, digits, _): {text!r}")
    return text


def schema_prefix(text: str) -> str:
    """argparse type: '' or a short lowercase prefix such as test_."""
    if not SCHEMA_PREFIX.fullmatch(text or ""):
        raise argparse.ArgumentTypeError(f"schema prefix must be lowercase letters, digits or _: {text!r}")
    return text


def volume_path(text: str) -> str:
    """argparse type: a /Volumes/<catalog>/<schema>/<volume>/... path with no quotes, spaces or '..'."""
    if not VOLUME_PATH.fullmatch(text or "") or "/../" in text + "/":
        raise argparse.ArgumentTypeError(f"not a plain /Volumes/... path: {text!r}")
    return text


def split_statements(text: str) -> list[str]:
    """Split SQL text on semicolons that are outside quotes and comments.

    Comments are dropped. Handles '...' strings (with '' escapes), "..." and `...`
    identifiers, -- line comments and /* ... */ block comments.
    """
    statements: list[str] = []
    current: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "-" and nxt == "-":  # line comment
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":  # block comment
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            current.append(" ")
            continue
        if ch in ("'", '"', "`"):  # quoted string or identifier
            quote = ch
            current.append(ch)
            i += 1
            while i < n:
                current.append(text[i])
                if text[i] == quote:
                    if i + 1 < n and text[i + 1] == quote:  # doubled quote = escaped
                        current.append(text[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch == ";":
            _flush(current, statements)
            i += 1
            continue
        current.append(ch)
        i += 1
    _flush(current, statements)
    return statements


def _flush(current: list[str], statements: list[str]) -> None:
    statement = "".join(current).strip()
    if statement:
        statements.append(statement)
    current.clear()


def render(statement: str, variables: dict[str, str]) -> str:
    """Replace ${name} placeholders. A placeholder with no value is an error."""

    def substitute(match: re.Match) -> str:
        name = match.group(1)
        if name not in variables:
            raise SqlError(f"no value for placeholder ${{{name}}}")
        return variables[name]

    return PLACEHOLDER.sub(substitute, statement)


def redirect(statement: str, prefix: str) -> str:
    """Point two-part names at prefixed schemas: bronze.x -> test_bronze.x when prefix is 'test_'.

    Used to run the real SQL against scratch schemas. The word boundary leaves names that already carry the
    prefix (test_bronze.x) alone. An empty prefix changes nothing.
    """
    if not prefix:
        return statement
    return LAYER_NAME.sub(lambda match: f"{prefix}{match.group(1)}.", statement)


DEFAULT_TIMEOUT_SECONDS = 1800  # no pipeline statement takes more than a few minutes


STAGE_SCHEMA = "gold_next"


def stage_gold(statement: str, prefix: str = "") -> str:
    """Point gold at its staging schema: gold.x -> gold_next.x (test_gold.x -> test_gold_next.x) (D-035).

    Gold is built and checked in staging, and published to gold only when every rule passes.
    """
    return re.sub(rf"\b{re.escape(prefix)}gold\.", f"{prefix}{STAGE_SCHEMA}.", statement)


def run_statement(
    client,
    warehouse_id: str,
    catalog: str,
    statement: str,
    poll_seconds: float = 2.0,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    clock=time.monotonic,
    sleep=time.sleep,
):
    """Execute one statement and wait for it to finish. Returns the SDK response.

    A statement still running after timeout_seconds is cancelled on the warehouse and raises (D-035).
    """
    deadline = clock() + timeout_seconds
    response = client.statement_execution.execute_statement(
        warehouse_id=warehouse_id, catalog=catalog, statement=statement, wait_timeout="50s"
    )
    while response.status.state.value not in TERMINAL_STATES:
        if clock() > deadline:
            client.statement_execution.cancel_execution(response.statement_id)
            raise SqlError(
                f"still running after {timeout_seconds:.0f} s, cancelled: {' '.join(statement.split())[:80]}"
            )
        sleep(poll_seconds)
        response = client.statement_execution.get_statement(response.statement_id)
    if response.status.state.value != "SUCCEEDED":
        error = response.status.error
        detail = f"{error.error_code}: {error.message}" if error else response.status.state.value
        raise SqlError(detail)
    return response


def all_rows(client, response) -> list[list]:
    """Every row of a finished statement: the warehouse splits large results into chunks (D-035).

    A result the warehouse cut short (manifest.truncated) raises rather than returning part of it.
    """
    rows = list((response.result.data_array if response.result else None) or [])
    manifest = response.manifest
    if manifest is not None and getattr(manifest, "truncated", False):
        raise SqlError("the warehouse truncated the result; narrow the query")
    chunks = (getattr(manifest, "total_chunk_count", None) or 1) if manifest is not None else 1
    for index in range(1, chunks):
        chunk = client.statement_execution.get_statement_result_chunk_n(response.statement_id, index)
        rows.extend(chunk.data_array or [])
    return rows


def query_rows(client, warehouse_id: str, catalog: str, statement: str) -> list[list]:
    """Run a SELECT and return all its rows (all values come back as strings or None)."""
    return all_rows(client, run_statement(client, warehouse_id, catalog, statement))


def run_file(
    client,
    warehouse_id: str,
    catalog: str,
    path: pathlib.Path,
    variables: dict[str, str],
    schema_prefix: str = "",
    transform=None,
) -> None:
    statements = split_statements(path.read_text(encoding="utf-8"))
    print(f"== {path} ({len(statements)} statement(s))")
    for number, raw in enumerate(statements, start=1):
        statement = redirect(render(raw, variables), schema_prefix)
        if transform:
            statement = transform(statement)
        headline = " ".join(statement.split())[:90]
        started = time.time()
        response = run_statement(client, warehouse_id, catalog, statement)
        rows = all_rows(client, response)
        print(f"  [{number}] OK {time.time() - started:.1f}s  {headline}")
        for row in rows[:20]:
            print(f"      {row}")


def find_warehouse(client) -> str:
    warehouses = list(client.warehouses.list())
    if len(warehouses) != 1:
        raise SqlError(f"found {len(warehouses)} warehouses; pass --warehouse-id")
    return warehouses[0].id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run .sql files on a Databricks SQL warehouse.")
    parser.add_argument("files", nargs="+", type=pathlib.Path)
    parser.add_argument(
        "--catalog", type=identifier, default="workspace", help="catalog name (default workspace)"
    )
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None, help="default: the only warehouse")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="extra ${NAME}")
    parser.add_argument(
        "--schema-prefix", type=schema_prefix, default="", help="run against prefixed schemas, e.g. test_"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient  # imported here so tests need no SDK

    args = build_parser().parse_args(argv)
    variables = {"catalog": args.catalog}
    for item in args.set:
        name, _, value = item.partition("=")
        variables[name] = value
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    try:
        warehouse_id = args.warehouse_id or find_warehouse(client)
        for path in args.files:
            run_file(client, warehouse_id, args.catalog, path, variables, args.schema_prefix)
    except SqlError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
