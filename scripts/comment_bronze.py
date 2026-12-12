"""Add column comments to the bronze tables from each source's codebook labels.

Each comment reads "<label>. Raw string, as delivered by <source>, pulled on <date>." Urban's labels come from
its own codebook (docs/codebook/api-variables.json); the Census, HRSA and Zillow labels are written down in
docs/codebook/neighborhood-variables.json (D-043). Zillow's month columns are labelled from their names.
Lineage columns get their own wording. Safe to re-run: comments are simply replaced.

Usage:
    python scripts/comment_bronze.py --pulled-on 2026-11-25
"""

from __future__ import annotations

import argparse
import html
import json
import os
import pathlib
import re
import sys

try:  # a Databricks spark_python_task may not define __file__
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
except NameError:
    pass

import check_bronze  # noqa: E402

TABLES = check_bronze.tables_for(["urban"])  # what main() comments: Urban's tables, from Urban's codebook
DELIVERED = {
    "urban": "as delivered by Urban Institute, pulled on",
    "census": "as delivered by the U.S. Census Bureau, pulled on",
    "hrsa": "as delivered by HRSA (GeoCare Navigator), pulled on",
    "zillow": "as delivered by Zillow Research, downloaded by hand on",
}
CODEBOOK = {
    "urban": "the Urban codebook",
    "census": "neighborhood-variables.json",
    "hrsa": "neighborhood-variables.json",
    "zillow": "neighborhood-variables.json",
}
ZILLOW_MONTH = re.compile(r"\d{4}-\d{2}-\d{2}")
LINEAGE = {
    "_source_file": "Lineage: path of the raw file this row was loaded from.",
    "_ingested_at": "Lineage: timestamp when this row was loaded into bronze.",
}


def load_labels(codebook_path: pathlib.Path) -> dict[str, str]:
    """variable name -> cleaned label, from Urban's api-variables.json."""
    results = json.loads(codebook_path.read_text(encoding="utf-8"))["results"]
    return {item["variable"]: clean_text(item["label"]) for item in results if item.get("label")}


def all_labels(codebook_dir: pathlib.Path) -> dict[str, dict[str, str]]:
    """source -> {column -> label}: Urban's codebook plus the neighborhood sources' labels."""
    labels = {"urban": load_labels(codebook_dir / "api-variables.json")}
    others = json.loads((codebook_dir / "neighborhood-variables.json").read_text(encoding="utf-8"))
    for source in check_bronze.SOURCES:
        if source != "urban":
            labels[source] = {column: clean_text(text) for column, text in others[source].items()}
    return labels


def clean_text(text: str) -> str:
    """Remove HTML tags and entities and collapse whitespace."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return " ".join(text.replace("�", "-").split())


def build_comment(column: str, labels: dict[str, str], pulled_on: str, source: str = "urban") -> str:
    if column in LINEAGE:
        return LINEAGE[column]
    label = labels.get(column)
    if not label and source == "zillow" and ZILLOW_MONTH.fullmatch(column):
        label = f"Zillow Home Value Index for the month ending {column}, in dollars of that time (nominal)"
    suffix = f"Raw string, {DELIVERED[source]} {pulled_on}."
    if label:
        return f"{label.rstrip('.')}. {suffix}"
    return f"No label in {CODEBOOK[source]}. {suffix}"


def sql_literal(text: str) -> str:
    """A single-quoted SQL string literal (quotes doubled)."""
    return "'" + text.replace("'", "''") + "'"


def comment_statement(table: str, column: str, comment: str) -> str:
    return f"ALTER TABLE {table} ALTER COLUMN `{column}` COMMENT {sql_literal(comment)}"


def comment_table(
    execute, query, table: str, labels: dict[str, str], pulled_on: str, source: str = "urban"
) -> int:
    """Comment every column of one table. execute runs a statement, query returns rows. Returns the count."""
    described = query(f"DESCRIBE TABLE {table}")
    columns = [row[0] for row in described if row[0] and not row[0].startswith("#")]
    for column in columns:
        execute(comment_statement(table, column, build_comment(column, labels, pulled_on, source)))
    return len(columns)


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import run_sql

    parser = argparse.ArgumentParser(description="Comment bronze columns from the Urban codebook.")
    parser.add_argument("--pulled-on", required=True, help="pull date, YYYY-MM-DD")
    parser.add_argument(
        "--codebook", type=pathlib.Path, default=pathlib.Path("docs/codebook/api-variables.json")
    )
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)

    labels = load_labels(args.codebook)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)
    for table in TABLES:
        commented = comment_table(
            lambda sql: run_sql.run_statement(client, warehouse_id, args.catalog, sql),
            lambda sql: run_sql.query_rows(client, warehouse_id, args.catalog, sql),
            table,
            labels,
            args.pulled_on,
        )
        print(f"commented {commented} columns on {table}")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
