"""Re-score every stored Genie evaluation run with the current scoring rules.

Used when a scoring rule changes, so that every run in ops.genie_eval_runs is judged by the same rules:
    2026-12-02  "please specify" counts as asking back (D-024)
    2026-12-03  a decline or clarifying question must state no numbers other than years, and top-n rankings
                must come in the right order (outside review, D-034)

Which rows can be re-scored from what was stored:
    decline and clarify rows   always (they need only Genie's text and rows)
    ranked answer rows         when they passed before: order can only turn a pass into a fail, and a passing
                               top-n answer has at most a few rows, all stored (rows are stored up to 20)
Other answer rows are left as scored.

Usage:
    python eval/rescore_runs.py            # print what would change
    python eval/rescore_runs.py --apply    # also update ops.genie_eval_runs
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "eval"))

import run_eval as ev  # noqa: E402

COLUMNS = (
    "eval_run_id, question_id, question_group, expected, outcome, genie_status, genie_sql, genie_text, "
    "genie_rows, detail"
)


def rescore_record(record: dict, gold: dict, required: dict) -> tuple[str, str, str] | None:
    """(outcome, tag, detail) under today's rules, or None when the row cannot or need not be re-scored."""
    reply = {
        "status": None if record["genie_status"] == "ERROR" else record["genie_status"],
        "error": record["detail"] if record["genie_status"] == "ERROR" else None,
        "sql": record["genie_sql"],
        "text": record["genie_text"],
        "rows": json.loads(record["genie_rows"] or "[]"),
    }
    if record["expected"] in ("decline", "ask to clarify"):
        return ev.score(record["expected"], reply)
    question = gold.get(record["question_id"])
    if not question or not question["ranked"] or record["outcome"] != "pass":
        return None
    columns, rows = question["columns"], question["rows"]
    sets = ev.required_for(record["question_id"], record["question_group"], columns, required)
    return ev.score("answer", reply, rows, columns, sets, ordered=True)


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import ops_log
    import run_sql

    parser = argparse.ArgumentParser(description="Re-score stored evaluation runs with the current rules.")
    parser.add_argument("--apply", action="store_true", help="update ops.genie_eval_runs")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse = run_sql.find_warehouse(client)

    questions = list(csv.DictReader((REPO / "eval" / "questions.csv").open(encoding="utf-8")))
    required = json.loads((REPO / "eval" / "required_columns.json").read_text(encoding="utf-8"))
    gold = {}
    for q in questions:
        if q["expected"] == "answer" and ev.is_ranked(q["gold_sql"]):
            columns, rows = ev.gold_result(client, warehouse, args.catalog, q["gold_sql"])
            gold[q["id"]] = {"ranked": True, "columns": columns, "rows": rows}

    names = [c.strip() for c in COLUMNS.split(",")]
    raw = run_sql.query_rows(client, warehouse, args.catalog, f"SELECT {COLUMNS} FROM ops.genie_eval_runs")
    records = [dict(zip(names, row, strict=True)) for row in raw]
    changes = []
    for record in records:
        result = rescore_record(record, gold, required)
        if result and result[0] != record["outcome"]:
            changes.append((record, result))
    print(f"{len(records)} stored answers; {len(changes)} change under today's rules")
    for record, (outcome, tag, detail) in changes:
        where = f"{record['eval_run_id']} {record['question_id']}"
        print(f"  {where}: {record['outcome']} -> {outcome} ({detail[:80]})")
        if args.apply:
            run_sql.run_statement(
                client,
                warehouse,
                args.catalog,
                "UPDATE ops.genie_eval_runs SET "
                f"outcome = {ops_log.sql_literal(outcome)}, "
                f"failure_tag = {ops_log.sql_literal(tag or None)}, "
                f"detail = {ops_log.sql_literal(detail + ' (re-scored 2026-12-03)')} "
                f"WHERE eval_run_id = {ops_log.sql_literal(record['eval_run_id'])} "
                f"AND question_id = {ops_log.sql_literal(record['question_id'])}",
            )
    if changes and not args.apply:
        print("dry run: nothing written (use --apply)")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
