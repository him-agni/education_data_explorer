"""Virginia School Enrollment Explorer: ask Genie plain-English questions about the gold tables.

Run on Databricks Apps (see app.yaml and resources/explorer.app.yml). Free Edition stops the app 24 hours
after it starts: restart it with `databricks bundle run explorer` from the repo folder.
The app's service principal needs "Can run" on the Genie space, "Can use" on the SQL warehouse, SELECT on
the gold tables, and MODIFY plus SELECT on ops.app_events (sql/governance/grants.sql).
Locally: set GENIE_SPACE_ID, DATABRICKS_WAREHOUSE_ID and a Databricks CLI profile, then
`streamlit run app/app.py`.
"""

from __future__ import annotations

import config
import events
import pandas as pd
import results
import streamlit as st
from databricks.sdk import WorkspaceClient
from genie_client import GenieClient

st.set_page_config(page_title=config.APP_TITLE, page_icon=":school:", layout="centered")


@st.cache_resource
def workspace() -> WorkspaceClient:
    return WorkspaceClient()  # the app's service principal on Databricks Apps


@st.cache_data(ttl=3600, show_spinner=False)
def data_line() -> str:
    return events.data_as_of(events.read_dataset_info(workspace(), config.WAREHOUSE_ID, config.CATALOG))


def log(event_type: str, **fields) -> None:
    event = events.build_event(st.session_state.session_id, event_type, **fields)
    error = events.write_event(workspace(), config.WAREHOUSE_ID, config.CATALOG, event)
    if error:
        print(error)  # visible in the app logs; never shown to users


def init_state() -> None:
    state = st.session_state
    state.setdefault("session_id", events.new_session_id())
    state.setdefault("history", [])
    state.setdefault("asked", 0)
    state.setdefault("conversation_id", None)
    state.setdefault("pending", None)


def ask(question: str) -> None:
    st.session_state.pending = question


def new_conversation() -> None:
    """Clear the chat and Genie's context. The question count stays, so the session limit still holds."""
    st.session_state.history = []
    st.session_state.conversation_id = None
    for key in [k for k in st.session_state if str(k).startswith(("feedback_", "retry_", "suggest_"))]:
        del st.session_state[key]


def handle_pending() -> None:
    state = st.session_state
    question, state.pending = (state.pending or "").strip(), None
    if not question:
        return
    blocked = config.scope_check(question)
    if blocked is None and state.asked >= config.MAX_QUESTIONS_PER_SESSION:
        blocked = (
            "limit",
            f"This session has reached its limit of {config.MAX_QUESTIONS_PER_SESSION} questions. "
            "Reload the page to start a new session.",
        )
    if blocked:
        outcome, message = blocked
        state.history.append({"question": question, "kind": outcome, "text": message})
        if outcome != "empty":
            log("blocked", question=question, outcome=outcome)
        return

    state.asked += 1
    with st.spinner("Asking Genie. Answers usually take about 15 seconds..."):
        genie = GenieClient(workspace(), config.GENIE_SPACE_ID, config.GENIE_TIMEOUT_SECONDS)
        result = genie.ask(question, state.conversation_id)
    if result.conversation_id:
        state.conversation_id = result.conversation_id
    state.history.append({"question": question, **result.__dict__})
    log(
        "question",
        question=question,
        outcome=result.kind,
        latency_seconds=result.latency_seconds,
        row_count=len(result.rows),
        genie_sql=result.sql or None,
        conversation_id=result.conversation_id or None,
        message_id=result.message_id or None,
        error=result.error or None,
    )


def on_feedback(index: int, positive: bool) -> None:
    entry = st.session_state.history[index]
    if entry.get("rated") or not entry.get("message_id"):
        return
    entry["rated"] = "up" if positive else "down"
    log(
        "feedback",
        question=entry["question"],
        rating=entry["rated"],
        conversation_id=entry["conversation_id"],
        message_id=entry["message_id"],
    )
    try:
        GenieClient(workspace(), config.GENIE_SPACE_ID).send_feedback(
            entry["conversation_id"], entry["message_id"], positive
        )
    except Exception as exc:  # noqa: BLE001 - Genie's copy of the rating is a bonus, ours is in ops
        print(f"Genie feedback not sent: {exc}")


def show_table_and_chart(entry: dict, index: int) -> None:
    rows = results.typed_rows(entry["rows"])
    columns = entry["columns"] or [f"column_{i + 1}" for i in range(len(rows[0]) if rows else 0)]
    chart = results.choose_chart(columns, rows)
    frame = pd.DataFrame(rows, columns=columns)
    if chart:
        plot = st.line_chart if chart["type"] == "line" else st.bar_chart
        plot(frame, x=chart["x"], y=chart["y"], color=chart["color"], height=280)
    shown, note = results.preview(rows, config.TABLE_PREVIEW_ROWS)
    table = pd.DataFrame(shown, columns=[results.friendly_column(c) for c in columns])
    st.dataframe(table, hide_index=True, width="stretch")
    if note:
        st.caption(note)


def show_entry(entry: dict, index: int) -> None:
    with st.chat_message("user"):
        st.write(entry["question"])
    with st.chat_message("assistant"):
        kind = entry["kind"]
        if kind in ("error", "timeout"):
            st.error(
                "Genie could not answer this time"
                + (" (no reply within two minutes)." if kind == "timeout" else ".")
                + " Please try again, or rephrase the question."
            )
            st.button("Try again", key=f"retry_{index}", on_click=ask, args=(entry["question"],))
            return
        if kind in ("out_of_scope", "too_long", "limit", "empty"):
            st.info(entry["text"])
            return
        if entry.get("text"):
            st.markdown(entry["text"])
        if kind == "answer":
            show_table_and_chart(entry, index)
        elif kind == "empty":
            st.caption("The query ran but returned no rows.")
        if entry.get("sql"):
            with st.expander("SQL that Genie ran"):
                st.code(entry["sql"], language="sql")
        if entry.get("latency_seconds"):
            st.caption(f"Answered in {entry['latency_seconds']:.0f} s")
        for s, suggestion in enumerate(entry.get("suggestions") or []):
            st.button(suggestion, key=f"suggest_{index}_{s}", on_click=ask, args=(suggestion,))
        if entry.get("message_id"):
            if entry.get("rated"):
                st.caption("Thanks for the feedback.")
            else:  # plain buttons with text labels: keyboard and screen-reader friendly
                up, down = st.columns(2)
                up.button("👍 Helpful", key=f"feedback_up_{index}", on_click=on_feedback, args=(index, True))
                down.button(
                    "👎 Not helpful", key=f"feedback_down_{index}", on_click=on_feedback, args=(index, False)
                )


def main() -> None:
    init_state()
    st.title(config.APP_TITLE)
    st.write(config.INTRO)
    line = data_line()
    if line:
        st.caption(line)
    if not config.GENIE_SPACE_ID:
        st.error("GENIE_SPACE_ID is not set: attach the Genie space as an app resource named genie-space.")
        st.stop()

    if not st.session_state.history:
        st.write("Try one of these:")
        for i, example in enumerate(config.EXAMPLE_QUESTIONS):
            st.button(example, key=f"example_{i}", on_click=ask, args=(example,))

    if st.session_state.pending:
        handle_pending()
    for index, entry in enumerate(st.session_state.history):
        show_entry(entry, index)

    remaining = config.MAX_QUESTIONS_PER_SESSION - st.session_state.asked
    question = st.chat_input(
        "Ask about Virginia school enrollment"
        if remaining > 0
        else "Question limit reached for this session",
        disabled=remaining <= 0,
        max_chars=config.MAX_QUESTION_CHARS,
    )
    if question:
        ask(question)
        st.rerun()
    if st.session_state.history:
        st.button("Start a new conversation", on_click=new_conversation)
    st.divider()
    st.caption(config.FOOTER)


main()
