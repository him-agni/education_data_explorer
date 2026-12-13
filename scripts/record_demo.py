"""Record the answers that demo mode replays (app/demo_answers.json, batch C).

Asks the live Genie space each question below, once, and saves what came back: kind, text, SQL, columns, rows
(at most 200), suggestions and latency, plus the data-as-of line. Re-run it after changing the space or the
data, and commit the file. The answers are public enrollment figures, credited in the app's footer.

With --add, the answers already in the file are kept as they are (they were checked against gold) and only
the questions not yet recorded are asked. Answers whose question left the list are dropped either way.

Usage:
    python scripts/record_demo.py [--add]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from datetime import UTC, datetime

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(REPO / "scripts"))

QUESTIONS = [  # v2 (Phase 7): one per feature of the DMV School Explorer; each answer checked against gold
    "How many students did Howard County Public Schools in Maryland have in each school year?",  # trend
    "Which five Maryland school districts had the most students in 2024-25?",  # ranking
    "List the high schools in Arlington in 2023-24.",  # schools on the map
    "What was the median household income in ZIP code 20814 in each period?",  # a ZIP area, two periods
    "What was the poverty rate in the neighborhood around Annandale High School?",  # tract poverty
    "How many public charter schools operated in DC in each school year?",  # DC
    "Which DMV neighborhood is the best place to buy a house?",  # declined: the data does not rate places
    "How many students are in Montgomery County?",  # asked back: Maryland or Virginia
    # v2 Phase 8: more answers for the public demo, approved by Himani; each checked against gold
    "Compare total enrollment in Virginia, Maryland and DC in 2024-25.",  # three states side by side
    "How did Prince George's County Public Schools enrollment change from 2015-16 to 2024-25?",  # change
    "What share of Montgomery County Public Schools students in Maryland were Asian in each school year?",
    "How many schools opened and closed in Maryland in each school year?",  # openings and closings
    "How many kindergarten students did DC have in each school year?",  # one grade
    "What was the student-teacher ratio in Fairfax County Public Schools in each school year?",  # teachers
    "Which five Virginia school districts had the highest child poverty in 2024-25?",  # SAIPE
    "What was the estimated student poverty at each Arlington high school in 2022-23?",  # MEPS
    "Compare the median home value from the Census and Zillow in ZIP code 22201 in each period.",  # both
    "What was the median gross rent in ZIP code 20001 in each period?",  # rent
    "Show the median household income of each DC ZIP code in 2020-2024.",  # ZIP map
    "How many ZIP areas are in the DMV region in each state?",  # geography
    "How many students are in Prince George's County?",  # answered: only Maryland has one
    "How many students are in Richmond?",  # asked back: the city or the county
    "Which ZIP codes in Maryland have the highest share of Black residents?",  # declined: no ranking by race
    "Do higher home prices cause lower school poverty?",  # declined: the data cannot show causes
]
OUT = REPO / "app" / "demo_answers.json"
MAX_ROWS = 200


def to_ask(questions: list[str], existing: list[dict], add: bool) -> list[str]:
    """The questions to send to Genie: all of them, or with --add only those not recorded yet."""
    done = {a["question"] for a in existing} if add else set()
    return [q for q in questions if q not in done]


def merge(questions: list[str], existing: list[dict], new: list[dict]) -> list[dict]:
    """One answer per listed question, in the list's order: a new answer wins over an old one."""
    by_question = {a["question"]: a for a in existing} | {a["question"]: a for a in new}
    return [by_question[q] for q in questions if q in by_question]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--add", action="store_true", help="ask only questions not yet recorded")
    args = parser.parse_args(argv)

    from databricks.sdk import WorkspaceClient

    import config
    import events
    import genie_space
    import run_sql
    from genie_client import GenieClient

    client = WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    space = genie_space.find_space(client, config.APP_TITLE)
    genie = GenieClient(client, space.space_id)
    existing = json.loads(OUT.read_text(encoding="utf-8"))["answers"] if args.add and OUT.exists() else []
    answers = []
    for question in to_ask(QUESTIONS, existing, args.add):
        result = genie.ask(question)
        print(f"{result.kind:8} {result.latency_seconds:5.1f}s {len(result.rows):4} rows  {question}")
        if result.kind in ("error", "timeout"):
            print("  not recorded: Genie failed; run the script again", file=sys.stderr)
            return 1
        answers.append(
            {
                "question": question,
                "kind": result.kind,
                "text": result.text,
                "sql": result.sql,
                "columns": result.columns,
                "rows": result.rows[:MAX_ROWS],
                "truncated": result.truncated or len(result.rows) > MAX_ROWS,
                # Genie's follow-up suggestions are unverified model output (one offered a "Virginia Beach
                # County" that does not exist), so the demo does not replay them
                "suggestions": [],
                "latency_seconds": result.latency_seconds,
            }
        )
    info = events.read_dataset_info(client, run_sql.find_warehouse(client), config.CATALOG)
    recording = {
        "recorded_on": datetime.now(UTC).strftime("%Y-%m-%d"),
        "dataset_info": {k: v for k, v in info.items() if not k.startswith("_")},
        "answers": merge(QUESTIONS, existing, answers),
    }
    OUT.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(REPO)}: {len(recording['answers'])} answers, {len(answers)} new")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
