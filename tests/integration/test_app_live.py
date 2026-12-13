"""Integration test: drive the real Streamlit page headlessly (streamlit.testing AppTest) against the real
Genie space and warehouse, then check that the event files reached the volume ops.app_event_files.

Needs a workspace, so it is skipped unless RUN_APP_TESTS=1. Run:
    RUN_APP_TESTS=1 DATABRICKS_CONFIG_PROFILE=<profile> GENIE_SPACE_ID=<id> DATABRICKS_WAREHOUSE_ID=<id> \
        python -m pytest tests/integration/test_app_live.py -q
Before the v2 switch-over, test the new app on the v2 build space: GOLD_SCHEMA=v2_gold and that space's ID.
It asks Genie three questions (about 15 s each) and writes a few event files to ops.app_event_files.
"""

import os
import pathlib
import sys

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_APP_TESTS"), reason="needs RUN_APP_TESTS=1")

REPO = pathlib.Path(__file__).resolve().parents[2]
APP = REPO / "app"


@pytest.fixture(scope="module")
def app():
    from streamlit.testing.v1 import AppTest

    sys.path.insert(0, str(APP))
    modules = ("config", "events", "results", "genie_client", "guard", "citations")
    for name in modules:  # re-read config with this env
        sys.modules.pop(name, None)
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=240)
    at.run()
    assert not at.exception, at.exception
    return at


def all_text(at) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption] + [e.value for e in at.info]
    parts += [e.value for e in at.text]  # Genie's text and the question are plain st.text since D-034
    parts += [e.value for e in at.sidebar.markdown] + [e.value for e in at.sidebar.caption]  # Phase 8
    return "\n".join(str(p) for p in parts)


def test_page_loads_with_examples_and_data_as_of(app):
    import config  # the fixture put app/ on the path

    assert app.title[0].value == "DMV School Explorer"
    shown = [q for _, questions in config.examples_by_topic() for q in questions]
    assert len([b for b in app.button if b.key and b.key.startswith("example_")]) == len(shown)
    assert app.radio(key="scope").value == "All three states"
    assert "data as of" in all_text(app), "gold.dataset_info line missing"


def test_question_gets_an_answer_table_and_sql(app):
    app.chat_input[0].set_value("How many students did Fairfax County have in the 2019-20 school year?").run()
    assert not app.exception, app.exception
    assert app.dataframe, "no result table"
    values = app.dataframe[0].value.astype(str).to_numpy().ravel().tolist()
    assert "188887" in values, values
    assert any("SQL" in e.label for e in app.expander)
    assert "Sources: NCES Common Core of Data" in all_text(app)  # named under every answer (Phase 8)


def test_feedback_is_recorded_once(app):
    app.button(key="feedback_up_0").click().run()
    assert not app.exception, app.exception
    assert app.session_state["history"][0]["rated"] == "up"
    assert "Thanks for the feedback." in all_text(app)


def test_out_of_scope_is_answered_at_once(app):
    app.chat_input[0].set_value("Which divisions have the best SOL test scores?").run()
    assert "does not include test scores" in all_text(app)
    app.chat_input[0].set_value("What is the safest ZIP code in the DMV?").run()
    assert "does not include crime or safety" in all_text(app)


def test_a_zip_answer_gets_a_map(app):
    question = "What was the median household income in ZIP code 20814 in each period?"
    app.chat_input[0].set_value(question).run()
    assert not app.exception, app.exception
    assert app.get("deck_gl_json_chart"), "no map for a ZIP answer"
    assert "center of their ZIP area" in all_text(app)


def test_a_school_list_gets_a_map(app):
    # Himani's browser check, 2026-12-13: Genie listed the schools without their coordinates, so no map.
    # The ZIP 20852 example and the "Places on the map" instruction now ask for latitude and longitude.
    question = (
        "Which public schools had an address in ZIP code 20852 in 2023-24, "
        "and how many students did each have?"
    )
    app.chat_input[0].set_value(question).run()
    assert not app.exception, app.exception
    entry = app.session_state["history"][-1]
    assert {"latitude", "longitude"} <= set(entry["columns"]), entry["columns"]
    assert app.get("deck_gl_json_chart"), "no map for a list of schools"


def test_the_picked_scope_reaches_genie(app):
    app.radio(key="scope").set_value("Maryland").run()
    app.chat_input[0].set_value("How many students were enrolled in public schools in 2023-24?").run()
    assert not app.exception, app.exception
    entry = app.session_state["history"][-1]
    assert entry["scope"] == "Maryland" and "Scope: Maryland" in all_text(app)
    values = app.dataframe[-1].value.astype(str).to_numpy().ravel().tolist()
    assert "890122" in values, values


def test_events_were_recorded(app):
    """Events are files in ops.app_event_files (D-032), written in the background, so wait for them."""
    import json
    import time

    sys.path.insert(0, str(APP))
    from databricks.sdk import WorkspaceClient

    import config

    client = WorkspaceClient()
    session = app.session_state["session_id"]
    print(f"session {session}")
    import base64

    import sealed

    sys.path.insert(0, str(REPO / "scripts"))
    from ops_maintenance import SECRET_KEY, SECRET_SCOPE

    private_key = base64.b64decode(client.secrets.get_secret(SECRET_SCOPE, SECRET_KEY).value)
    found = []
    for _ in range(20):
        found = []
        for day in client.files.list_directory_contents(config.EVENTS_VOLUME):
            for entry in client.files.list_directory_contents(day.path):
                blob = client.files.download(entry.path).contents.read()
                if entry.name.endswith(".enc"):
                    assert b"question" not in blob  # sealed on disk (D-035)
                    blob = sealed.open_sealed(blob, private_key)
                event = json.loads(blob)
                if event["session_id"] == session:
                    found.append([event["event_type"], event["outcome"]])
        if len(found) >= 3:
            break
        time.sleep(1)
    assert ["question", "answer"] in found, found
    assert ["feedback", None] in found, found
    assert ["blocked", "out_of_scope"] in found, found
