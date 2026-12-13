"""Record the answers that demo mode replays (app/demo_answers.json, batch C).

Asks the live Genie space each question below, once, and saves what came back: kind, text, SQL, columns, rows
(at most 200), suggestions and latency, plus the data-as-of line. Re-run it after changing the space or the
data, and commit the file. The answers are public enrollment figures, credited in the app's footer.

Usage:
    python scripts/record_demo.py
"""

from __future__ import annotations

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
]
OUT = REPO / "app" / "demo_answers.json"
MAX_ROWS = 200


def main() -> int:
    from databricks.sdk import WorkspaceClient

    import config
    import events
    import genie_space
    import run_sql
    from genie_client import GenieClient

    client = WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    space = genie_space.find_space(client, config.APP_TITLE)
    genie = GenieClient(client, space.space_id)
    answers = []
    for question in QUESTIONS:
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
        "answers": answers,
    }
    OUT.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(REPO)}: {len(answers)} answers")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
