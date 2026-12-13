"""Recording the demo answers (scripts/record_demo.py): --add keeps the checked answers (v2 Phase 8)."""

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import record_demo  # noqa: E402


def recorded(question):
    return {"question": question, "kind": "answer", "text": f"old {question}"}


def test_add_asks_only_questions_not_yet_recorded():
    existing = [recorded("B"), recorded("Dropped from the list")]
    assert record_demo.to_ask(["A", "B", "C"], existing, add=True) == ["A", "C"]
    assert record_demo.to_ask(["A", "B", "C"], existing, add=False) == ["A", "B", "C"]


def test_merge_keeps_checked_answers_and_follows_the_list_order():
    existing = [recorded("B"), recorded("Dropped from the list")]
    new = [recorded("C") | {"text": "new C"}, recorded("A") | {"text": "new A"}]
    merged = record_demo.merge(["A", "B", "C"], existing, new)
    assert [a["question"] for a in merged] == ["A", "B", "C"]
    assert [a["text"] for a in merged] == ["new A", "old B", "new C"]


def test_every_listed_question_is_recorded():
    recording = json.loads((REPO / "app" / "demo_answers.json").read_text(encoding="utf-8"))
    assert [a["question"] for a in recording["answers"]] == record_demo.QUESTIONS
