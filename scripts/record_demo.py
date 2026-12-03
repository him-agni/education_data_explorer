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

QUESTIONS = [
    "How many students did Virginia Beach have in each school year?",
    "Show pre-kindergarten enrollment by year for Arlington County.",
    "What share of Prince William County students were Hispanic in each school year?",
    "Which schools in Henrico County opened after 2018?",
    "What percentage of Fairfax County elementary students were Asian in 2024-25?",
    "Which five school divisions gained the most students from 2015-16 to 2024-25?",
    # Not "How did statewide kindergarten enrollment change from 2015-16 to 2024-25?": Genie reversed that
    # trend in 2 of 4 tries (MIN/MAX as start and end, batch C). The fresh benchmark measures that pattern.
    "Show statewide kindergarten enrollment for each school year.",
    "How many students are in Richmond?",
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
