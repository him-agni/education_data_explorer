"""The real app page in demo mode: no Databricks, no network (batch C). Runs in CI.

Drives app/app.py headlessly with DEMO_MODE=1 and the recorded answers in app/demo_answers.json.
"""

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
APP = REPO / "app"
APP_MODULES = ("config", "demo", "events", "guard", "results", "genie_client", "sealed")


@pytest.fixture
def demo_app(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.delenv("GENIE_SPACE_ID", raising=False)
    sys.path.insert(0, str(APP))
    for name in APP_MODULES:  # re-read config with DEMO_MODE set
        sys.modules.pop(name, None)
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=90)  # a busy machine or CI runner is slow
    yield at
    for name in APP_MODULES:
        sys.modules.pop(name, None)


def recording():
    return json.loads((APP / "demo_answers.json").read_text(encoding="utf-8"))


def test_the_recording_is_complete_and_safe_to_publish():
    data = recording()
    assert data["recorded_on"] and data["dataset_info"]["latest_school_year_label"]
    assert len(data["answers"]) >= 6
    kinds = {a["kind"] for a in data["answers"]}
    assert "answer" in kinds and "clarify" in kinds and not kinds & {"error", "timeout"}
    for answer in data["answers"]:
        assert not {"conversation_id", "message_id"} & set(
            answer
        )  # nothing that points at a real conversation
        assert len(answer.get("rows") or []) <= 200


def test_demo_page_loads_offline_with_every_recorded_question(demo_app):
    demo_app.run()
    assert not demo_app.exception, demo_app.exception
    assert any("Demo mode" in i.value for i in demo_app.info)
    buttons = [b.label for b in demo_app.button if b.key and b.key.startswith("example_")]
    recorded = [a["question"] for a in recording()["answers"]]
    assert sorted(buttons) == sorted(recorded)  # grouped by topic since v2 Phase 8
    assert buttons[0] == recorded[0]  # Howard County stays example_0
    captions = [c.value for c in demo_app.caption] + [c.value for c in demo_app.sidebar.caption]
    assert any("data as of" in c for c in captions)


def test_the_demo_privacy_note_does_not_say_questions_are_sent(demo_app):
    """Found on the public demo (v2 Phase 8): the sidebar said questions go to Genie and are kept for 90 days,
    under a banner saying nothing is sent anywhere. In demo mode nothing is sent, so the note says that."""
    demo_app.run()
    captions = " ".join(c.value for c in demo_app.sidebar.caption)
    assert "kept for 90 days" not in captions
    assert "not sent to Genie or saved by the app" in captions


def test_a_recorded_question_shows_its_table_and_sql(demo_app):
    demo_app.run()
    demo_app.button(key="example_0").click().run()  # Howard County, each school year
    assert not demo_app.exception, demo_app.exception
    assert demo_app.dataframe and len(demo_app.dataframe[0].value) == 10
    assert any("SQL" in e.label for e in demo_app.expander)
    assert any(b.key and b.key.startswith("feedback_up_") for b in demo_app.button)


def test_unrecorded_and_out_of_scope_questions(demo_app):
    demo_app.run()
    demo_app.chat_input[0].set_value("How many students are in Loudoun County?").run()
    assert any("Demo mode answers only the recorded questions" in t.value for t in demo_app.text)
    demo_app.chat_input[0].set_value("What is the average class size?").run()  # the scope guard, offline
    assert any("does not include" in i.value for i in demo_app.info)


def test_a_link_can_ask_a_recorded_question(demo_app):
    demo_app.query_params["q"] = "How many students are in Montgomery County?"
    demo_app.run()
    assert not demo_app.exception, demo_app.exception
    entry = demo_app.session_state["history"][0]
    assert entry["kind"] == "clarify" and "Maryland" in entry["text"] and "Virginia" in entry["text"]


def test_a_recorded_school_list_draws_a_map(demo_app):
    demo_app.query_params["q"] = "List the high schools in Arlington in 2023-24."
    demo_app.run()
    assert not demo_app.exception, demo_app.exception
    assert demo_app.get("deck_gl_json_chart"), "no map for the recorded school list"


def test_the_public_demo_entry_point_needs_no_settings(monkeypatch):
    """v2 Phase 8: app/demo_app.py is what the public demo host runs. It must open in demo mode with no
    environment variables at all, so nothing can reach Databricks from the public page."""
    from streamlit.testing.v1 import AppTest

    for name in ("DEMO_MODE", "GENIE_SPACE_ID", "DATABRICKS_WAREHOUSE_ID", "DATABRICKS_HOST"):
        monkeypatch.delenv(name, raising=False)
    sys.path.insert(0, str(APP))
    for name in APP_MODULES + ("citations",):
        sys.modules.pop(name, None)
    at = AppTest.from_file(str(APP / "demo_app.py"), default_timeout=90).run()
    try:
        assert not at.exception, at.exception
        assert any("Demo mode" in i.value for i in at.info)
        assert any(b.key == "example_0" for b in at.button)
    finally:
        for name in APP_MODULES + ("citations",):
            sys.modules.pop(name, None)
