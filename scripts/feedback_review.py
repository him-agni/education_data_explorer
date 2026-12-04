"""Monthly review of thumbs-down answers: each becomes a candidate benchmark question (D-039).

Reads ops.app_events: every "feedback" event rated down in the last --days days, joined to the answer it rated
(Genie's SQL, outcome, rows). Prints a summary (how many answers were rated, the share rated down) and writes
the candidates to eval/candidates/feedback-<date>.csv: the columns of eval/questions.csv, plus what Genie did.

The file stays on this machine (eval/candidates/ is gitignored): the questions are what people typed, so they
can hold personal details even after redaction. To turn a candidate into a benchmark question, rewrite it in
your own words, write the correct SQL against gold by hand, and add it to a dev split (never straight into a
held-out set: you have now seen it). See "Monthly" in docs/runbook.md.

Usage:
    python scripts/feedback_review.py --days 31
"""

from __future__ import annotations

import argparse
import csv
import os
import pathlib
import re
import sys
from datetime import UTC, datetime

import run_sql

REPO = pathlib.Path(__file__).resolve().parents[1]
COLUMNS = ["id", "question", "group", "category", "split", "gold_sql", "expected"]
EXTRA = ["times_rated_down", "last_rated", "genie_outcome", "genie_sql"]


def normalise(question: str) -> str:
    return re.sub(r"\s+", " ", (question or "").strip().lower()).rstrip("?. ")


def candidates(rows: list[list]) -> list[dict]:
    """One candidate per distinct question, most often rated down first. Pure: unit-tested.

    rows: (rated_at, question, outcome or None, genie_sql or None), oldest first.
    """
    by_question: dict[str, dict] = {}
    for rated_at, question, outcome, sql in rows:
        key = normalise(question)
        if not key:
            continue
        entry = by_question.setdefault(
            key, {"question": question.strip(), "times_rated_down": 0, "genie_outcome": "", "genie_sql": ""}
        )
        entry["times_rated_down"] += 1
        entry["last_rated"] = str(rated_at)
        entry["genie_outcome"] = outcome or entry["genie_outcome"] or "shared answer (cached)"
        entry["genie_sql"] = sql or entry["genie_sql"]
    out = sorted(by_question.values(), key=lambda e: (-e["times_rated_down"], e["question"].lower()))
    for entry in out:
        entry.update(
            {"id": "", "group": "", "category": "", "split": "candidate", "gold_sql": "", "expected": ""}
        )
    return out


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    parser = argparse.ArgumentParser(description="Thumbs-down answers as candidate benchmark questions.")
    parser.add_argument("--days", type=int, default=31)
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--out-dir", default=str(REPO / "eval" / "candidates"))
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    days = max(1, min(args.days, 90))  # events are kept for 90 days
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse = run_sql.find_warehouse(client)

    def q(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse, args.catalog, sql)

    since = f"current_timestamp() - INTERVAL {days} DAYS"
    totals = dict(
        q(
            "SELECT rating, COUNT(*) FROM ops.app_events "
            f"WHERE event_type = 'feedback' AND created_at >= {since} GROUP BY 1"
        )
    )
    answers = q(
        f"SELECT COUNT(*) FROM ops.app_events WHERE event_type = 'question' AND created_at >= {since}"
    )[0][0]
    rows = q(
        "SELECT f.created_at, f.question, a.outcome, a.genie_sql FROM ops.app_events AS f "
        "LEFT JOIN ops.app_events AS a ON a.event_type = 'question' AND a.message_id = f.message_id "
        f"WHERE f.event_type = 'feedback' AND f.rating = 'down' AND f.created_at >= {since} "
        "ORDER BY f.created_at"
    )
    up, down = int(totals.get("up", 0)), int(totals.get("down", 0))
    rated = up + down
    print(f"Last {days} days: {answers} questions answered, {rated} rated ({up} up, {down} down)", end="")
    print(f", {100 * down / rated:.0f}% of ratings down" if rated else "")
    found = candidates(rows)
    if not found:
        print("No thumbs-down answers: nothing to review.")
        return 0
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"feedback-{datetime.now(UTC):%Y-%m-%d}.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS + EXTRA, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(found)
    print(f"{len(found)} distinct questions rated down, written to {path} (stays local: gitignored)")
    for entry in found[:10]:
        print(f"  {entry['times_rated_down']}x  {entry['genie_outcome']:<24} {entry['question'][:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
