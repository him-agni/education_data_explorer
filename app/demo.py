"""Demo mode: the real app, offline, with answers recorded from Genie (DEMO_MODE=1).

Anyone can run the app on a laptop and click through it (answers, charts, tables, the SQL Genie wrote, the
scope guard, the limits) without a Databricks account:
    pip install -r app/requirements.txt
    DEMO_MODE=1 streamlit run app/app.py          # add ?q=<a recorded question> to the URL to ask it at once

Answers come from app/demo_answers.json, recorded from the live Genie space by scripts/record_demo.py. A
question that was not recorded gets a short note instead. Nothing is sent anywhere and nothing is logged.
"""

from __future__ import annotations

import json
import os

from genie_client import GenieResult
from guard import normalize_question

ANSWERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_answers.json")


def load(path: str = ANSWERS_FILE) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class DemoGenie:
    """Stands in for GenieClient: same ask() and send_feedback(), answers from the recording."""

    def __init__(self, recording: dict):
        self.recording = recording
        self.by_question = {normalize_question(a["question"]): a for a in recording["answers"]}

    def ask(self, question: str, conversation_id: str | None = None) -> GenieResult:
        answer = self.by_question.get(normalize_question(question))
        if answer is None:
            return GenieResult(
                kind="message",
                text="Demo mode answers only the recorded questions (the buttons above). With a Databricks "
                "workspace, every question goes to Genie.",
            )
        return GenieResult(
            kind=answer["kind"],
            text=answer.get("text", ""),
            sql=answer.get("sql", ""),
            columns=list(answer.get("columns") or []),
            rows=[list(r) for r in answer.get("rows") or []],
            suggestions=list(answer.get("suggestions") or []),
            latency_seconds=float(answer.get("latency_seconds") or 0.0),
            truncated=bool(answer.get("truncated")),
            message_id=f"demo-{normalize_question(question)[:40]}",  # so the feedback buttons show
        )

    def send_feedback(self, conversation_id: str, message_id: str, positive: bool) -> None:
        """Feedback stays on the page in demo mode."""
