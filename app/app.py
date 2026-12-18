"""DMV School Explorer: ask Genie plain-English questions about the gold tables (VA, MD and DC).

Run on Databricks Apps (see app.yaml and resources/dmv_explorer.app.yml). Free Edition stops the app 24 hours
after it starts: restart it with `databricks bundle run dmv_explorer` from the repo folder.
The app's service principal needs "Can run" on the Genie space, "Can use" on the SQL warehouse, SELECT on
the gold tables, and WRITE plus READ VOLUME on ops.app_event_files (sql/governance/grants.sql).
Locally: set GENIE_SPACE_ID, DATABRICKS_WAREHOUSE_ID and a Databricks CLI profile, then
`streamlit run app/app.py`.
"""

from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pydeck as pdk
import streamlit as st
from databricks.sdk import WorkspaceClient

import citations
import claims
import config
import demo
import events
import guard
import results
import tracing
from genie_client import GenieClient, GenieResult, expire_conversations

st.set_page_config(page_title=config.APP_TITLE, page_icon=":school:", layout="centered")

NOTICE_KINDS = ("out_of_scope", "too_long", "limit", "rate_limited", "busy", "withheld")


@st.cache_resource
def workspace() -> WorkspaceClient:
    return WorkspaceClient()  # the app's service principal on Databricks Apps


@st.cache_resource
def shared() -> dict:
    """One set for the whole app process, shared by every session: limits, answer cache, Genie gate."""
    return {
        "submissions": guard.RateLimiter(config.SUBMISSION_LIMITS),
        "genie_limits": guard.RateLimiter(config.GENIE_LIMITS),
        "cache": guard.AnswerCache(config.ANSWER_CACHE_SECONDS, config.ANSWER_CACHE_ENTRIES),
        "genie_gate": threading.BoundedSemaphore(config.MAX_CONCURRENT_GENIE),
        "event_writer": ThreadPoolExecutor(max_workers=2, thread_name_prefix="events"),
    }


def housekeeping(client, space_id: str) -> None:
    """Background loop: expire the app's Genie conversations past retention (D-035). Never raises."""
    while True:
        try:
            checked, deleted = expire_conversations(client, space_id, config.GENIE_CONVERSATION_DAYS)
            print(
                f"housekeeping: {checked} Genie conversations checked, {deleted} older than "
                f"{config.GENIE_CONVERSATION_DAYS} days deleted"
            )
        except Exception as exc:  # noqa: BLE001 - housekeeping must never stop the app
            print(f"housekeeping failed: {type(exc).__name__}: {exc}")
        time.sleep(config.HOUSEKEEPING_EVERY_SECONDS)


@st.cache_resource
def start_housekeeping() -> threading.Thread | None:
    """Once per app process (Free Edition restarts the app at least daily, so this also runs daily)."""
    if config.DEMO_MODE or not config.GENIE_SPACE_ID:
        return None
    thread = threading.Thread(target=housekeeping, args=(workspace(), config.GENIE_SPACE_ID), daemon=True)
    thread.start()
    return thread


@st.cache_data(ttl=3600, show_spinner=False)
def dataset_info() -> dict:
    if config.DEMO_MODE:
        return recording().get("dataset_info", {})
    return events.read_dataset_info(workspace(), config.WAREHOUSE_ID, config.CATALOG, config.GOLD_SCHEMA)


def data_line() -> str:
    return events.data_as_of(dataset_info())


def data_version() -> str:
    info = dataset_info()
    return str(info.get("_built_at") or info.get("source_pulled_on") or "")


def user() -> str:
    try:
        headers = st.context.headers
    except Exception:  # noqa: BLE001 - no request context (tests): fall back to the session
        headers = None
    return guard.user_key(headers, st.session_state.session_id)


@st.cache_resource
def zip_points() -> dict:
    """ZIP area center points for the map (app/zip_points.json, scripts/make_zip_points.py)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zip_points.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


@st.cache_resource
def recording() -> dict:
    return demo.load()


def write_in_background(event: dict) -> None:
    error = events.write_event(workspace(), config.EVENTS_VOLUME, event, config.EVENT_PUBLIC_KEY)
    if error:
        print(error)  # visible in the app logs; never shown to users


def log(event_type: str, **fields) -> None:
    """Record an event without making the user wait: the file is written on a background thread (D-032)."""
    event = events.build_event(st.session_state.session_id, event_type, **fields)
    if config.DEMO_MODE:
        return  # demo mode records nothing
    shared()["event_writer"].submit(write_in_background, event)


def init_state() -> None:
    state = st.session_state
    state.setdefault("session_id", events.new_session_id())
    state.setdefault("history", [])
    state.setdefault("asked", 0)
    state.setdefault("conversation_id", None)
    state.setdefault("pending", None)
    state.setdefault("scope", config.ALL_STATES)


def ask(question: str) -> None:
    st.session_state.pending = question


def new_conversation() -> None:
    """Clear the chat and Genie's context. The question count stays, so the session limit still holds."""
    st.session_state.history = []
    st.session_state.conversation_id = None
    for key in [k for k in st.session_state if str(k).startswith(("feedback_", "retry_", "suggest_"))]:
        del st.session_state[key]


def scope_changed() -> None:
    """A new scope starts a new Genie conversation, so its context never mixes two scopes."""
    st.session_state.conversation_id = None


def notice(question: str, kind: str, text: str, record: bool = True) -> None:
    st.session_state.history.append({"question": question, "kind": kind, "text": text})
    if record:
        log("blocked", question=question, outcome=kind)


def ask_genie(question: str) -> GenieResult | None:
    """Genie's answer, or None when too many calls are already in flight (the caller says so)."""
    gate = shared()["genie_gate"]
    if not gate.acquire(blocking=False):
        return None
    try:
        with st.spinner("Asking Genie. Answers usually take about 15 seconds..."):
            if config.DEMO_MODE:
                genie = demo.DemoGenie(recording())
            else:
                genie = GenieClient(workspace(), config.GENIE_SPACE_ID, config.GENIE_TIMEOUT_SECONDS)
            with tracing.span("genie", "TOOL", {"question": question}) as step:
                result = genie.ask(question, st.session_state.conversation_id)
                step.set_outputs(tracing.genie_outputs(result))
            return result
    finally:
        gate.release()


def handle_pending() -> None:
    """Redact first (D-034): Genie, the cache, the history and the log only ever see the redacted question."""
    state = st.session_state
    typed, state.pending = (state.pending or "").strip(), None
    if not typed:
        return
    question = events.redact(typed)
    before = len(state.history)
    answer(question)
    if question != typed:
        for entry in state.history[before:]:
            entry["redacted"] = True


def answer(question: str) -> None:
    """Answer one (already redacted) question inside one trace (D-038)."""
    state = st.session_state
    before = len(state.history)
    inputs = {"question": question, "follow_up": bool(state.conversation_id)}
    with tracing.span("answer_question", "AGENT", inputs) as root:
        _answer(question)
        added = state.history[before:]
        entry = added[-1] if added else {}
        root.set_outputs(
            {
                "kind": entry.get("kind", "none"),
                "cached": bool(entry.get("cached")),
                "row_count": entry.get("row_total"),
                "error": (entry.get("error") or "")[: tracing.MAX_TEXT],
            }
        )


def _answer(question: str) -> None:
    """Checks run cheapest first: flood limit, scope, session limit, cache, Genie limits, Genie gate."""
    state = st.session_state
    who, tools = user(), shared()

    # 1. Every submission counts, blocked ones too, so nobody can flood the event log. Not logged itself.
    wait, _ = tools["submissions"].hit([("user", who)])
    if wait:
        notice(question, "rate_limited", guard.wait_message(wait, "user"), record=False)
        return
    # 2. Scope guard and the per-session limit (as before).
    blocked = config.scope_check(question)
    if blocked is None and state.asked >= config.MAX_QUESTIONS_PER_SESSION:
        blocked = (
            "limit",
            f"This session has reached its limit of {config.MAX_QUESTIONS_PER_SESSION} questions. "
            "Reload the page to start a new session (the per-user limits still apply).",
        )
    if blocked:
        notice(question, *blocked, record=blocked[0] != "empty")
        return
    # 3. A first question someone already asked: shared answer, no Genie call, no limit used.
    picked = state.scope if not config.DEMO_MODE else config.ALL_STATES
    sent = config.scoped_question(question, picked)  # what Genie sees, with the picked scope (v2 Phase 6)
    key = guard.cache_key(question, data_version(), picked)
    first_question = not state.conversation_id  # a follow-up's answer depends on its conversation
    if first_question:
        cached = tools["cache"].get(key)
        if cached:
            state.history.append({"question": question, **cached, "cached": True, "scope": picked})
            log("cached", question=sent, outcome=cached["kind"], row_count=cached.get("row_total"))
            return
    # 4. Genie limits: per user (minute and day) and for the whole app.
    wait, scope = tools["genie_limits"].hit([("user", who), ("app", "all")])
    if wait:
        notice(question, "rate_limited", guard.wait_message(wait, scope))
        return
    # 5. Ask, unless too many questions are already in flight.
    result = ask_genie(sent)
    if result is None:
        notice(
            question, "busy", "The app is answering several questions right now. Please try again shortly."
        )
        return
    state.asked += 1
    problem = guard.query_problem(result.sql, config.ALLOWED_TABLES) if result.sql else ""
    if problem:
        result.kind, result.text, result.columns, result.rows = "withheld", guard.WITHHELD_TEXT, [], []
        result.suggestions = []
        result.error = f"withheld: {problem}"
    row_total = len(result.rows)
    result.rows = result.rows[: config.MAX_ROWS_KEPT]
    if result.conversation_id:
        state.conversation_id = result.conversation_id
    entry = {"question": question, **result.__dict__, "row_total": row_total, "scope": picked}
    state.history.append(entry)
    shareable = guard.cacheable(entry) if first_question and not config.DEMO_MODE else None
    if shareable:
        tools["cache"].put(key, shareable)
    log(
        "question",
        question=sent,
        outcome=result.kind,
        latency_seconds=result.latency_seconds,
        row_count=row_total,
        genie_sql=result.sql or None,
        conversation_id=result.conversation_id or None,
        message_id=result.message_id or None,
        error=result.error or None,
    )


def on_feedback(index: int, positive: bool) -> None:
    entry = st.session_state.history[index]
    if entry.get("rated") or not (entry.get("message_id") or entry.get("cached")):
        return
    entry["rated"] = "up" if positive else "down"
    log(
        "feedback",
        question=entry["question"],
        rating=entry["rated"],
        conversation_id=entry.get("conversation_id") or None,
        message_id=entry.get("message_id") or None,
    )
    if not entry.get("message_id") or config.DEMO_MODE:
        return  # a shared (cached) answer, or demo mode: nothing is sent to Genie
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
    for name in columns:  # a ZIP code is a label: 20001, not 20,001 on a number scale
        if name.lower() in results.ZIP_COLUMNS:
            frame[name] = frame[name].map(results.zip_text)
    if chart:
        if chart["type"] == "line":
            st.line_chart(frame, x=chart["x"], y=chart["y"], color=chart["color"], height=280)
        else:  # horizontal keeps long names readable; sort=False keeps a ranking in its order
            st.bar_chart(frame, x=chart["x"], y=chart["y"], horizontal=True, sort=False, height=280)
    show_map(columns, entry["rows"])
    shown, note = results.preview(rows, config.TABLE_PREVIEW_ROWS, entry.get("row_total"))
    if entry.get("truncated"):
        note = (note + " " if note else "") + "Genie's result was cut short, so this is not the whole answer."
    table = pd.DataFrame(shown, columns=[results.friendly_column(c) for c in columns])
    st.dataframe(table, hide_index=True, width="stretch")
    if note:
        st.caption(note)
    flagged = citations.reliability_note(columns, rows)
    if flagged:
        st.warning(flagged)


def show_map(columns: list[str], rows: list[list]) -> None:
    """Schools by their coordinates, or ZIP codes at their ZIP area's center (v2 Phase 6, D-049)."""
    points, missing = results.map_points(columns, rows, zip_points())
    if not points:
        return
    layer = pdk.Layer(
        "ScatterplotLayer",
        data=pd.DataFrame(points),
        get_position="[lon, lat]",
        get_fill_color=[37, 125, 224, 190],
        get_line_color=[255, 255, 255],
        line_width_min_pixels=1,
        stroked=True,
        radius_min_pixels=5,
        radius_max_pixels=9,
        pickable=True,
    )
    view = pdk.ViewState(**results.map_view(points))
    deck = pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "{label}"})
    st.pydeck_chart(deck, height=320)
    by_zip = not results.has_coordinates(columns)
    note = "ZIP codes are placed at the center of their ZIP area. " if by_zip else ""
    if missing:
        note += f"{missing} row(s) could not be placed on the map."
    if note:
        st.caption(note.strip())


def show_entry(entry: dict, index: int) -> None:
    with st.chat_message("user"):
        st.text(entry["question"])
        if entry.get("redacted"):
            st.caption(
                "Personal details (an email address, phone number, ID number or street address) were removed."
            )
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
        if kind in NOTICE_KINDS or (kind == "empty" and not entry.get("sql")):
            st.info(entry["text"])
            return
        if entry.get("scope") and entry["scope"] != config.ALL_STATES:
            st.caption(f"Scope: {entry['scope']}")
        if entry.get("text"):
            st.text(guard.plain_text(entry["text"]))
            unbacked = claims.entry_note(entry)  # numbers in the words that the table does not hold (D-052)
            if unbacked:
                st.warning(unbacked)
        if kind == "answer":
            show_table_and_chart(entry, index)
        elif kind == "empty":
            st.caption("The query ran but returned no rows.")
        sources = citations.sources_for(entry.get("sql"))
        if sources:
            st.caption("Sources: " + "; ".join(sources) + ".")
            census = citations.census_note(sources)
            if census:
                st.caption(census)
        if entry.get("sql"):
            with st.expander("SQL that Genie ran"):
                st.code(entry["sql"], language="sql")
        if entry.get("cached"):
            st.caption(
                "Same answer as a recent identical question, so no wait. "
                "A follow-up starts a new conversation."
            )
        elif entry.get("latency_seconds"):
            st.caption(f"Answered in {entry['latency_seconds']:.0f} s")
        for s, suggestion in enumerate(entry.get("suggestions") or []):
            label = guard.escape_markdown(suggestion)
            st.button(label, key=f"suggest_{index}_{s}", on_click=ask, args=(suggestion,))
        if entry.get("message_id") or entry.get("cached"):
            if entry.get("rated"):
                st.caption("Thanks for the feedback.")
            else:  # plain buttons with text labels: keyboard and screen-reader friendly
                up, down = st.columns(2)
                up.button("👍 Helpful", key=f"feedback_up_{index}", on_click=on_feedback, args=(index, True))
                down.button(
                    "👎 Not helpful", key=f"feedback_down_{index}", on_click=on_feedback, args=(index, False)
                )


def show_sidebar(line: str) -> None:
    """What the app is, what it can answer, the scope picker and where the data comes from (v2 Phase 8)."""
    with st.sidebar:
        st.header(config.APP_TITLE)
        st.write(config.SIDEBAR_ABOUT)
        st.subheader("What you can ask")
        st.markdown("\n".join(f"- {item}" for item in config.CAN_ANSWER))
        st.caption(config.CANNOT_ANSWER)
        if not config.DEMO_MODE:  # demo answers were recorded for all three states
            st.subheader("Settings")
            st.radio(
                "Area to ask about",
                config.SCOPES,
                key="scope",
                on_change=scope_changed,
                help="Added to your question. A question that names a place is answered for that place.",
            )
        with st.expander("About the data"):
            st.markdown(config.ABOUT_DATA)
        if line:
            st.caption(line)
        st.caption(config.DEMO_PRIVACY_NOTE if config.DEMO_MODE else config.PRIVACY_NOTE)


def show_how_it_works() -> None:
    for column, (title, text) in zip(st.columns(len(config.HOW_IT_WORKS)), config.HOW_IT_WORKS, strict=True):
        with column.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(text)


def show_welcome(groups: list[tuple[str, list[str]]]) -> None:
    """The first message, with example questions as buttons, one tab per topic and one button per row so the
    whole question shows. Keys run example_0, example_1, ... in the order of the groups."""
    with st.chat_message("assistant"):
        st.write(config.WELCOME)
        if not groups:
            return
        index = 0
        for tab, (_, questions) in zip(st.tabs([topic for topic, _ in groups]), groups, strict=True):
            with tab:
                for question in questions:
                    key = f"example_{index}"
                    st.button(question, key=key, on_click=ask, args=(question,), width="stretch")
                    index += 1


def main() -> None:
    init_state()
    start_housekeeping()
    show_sidebar(data_line())
    st.title(config.APP_TITLE)
    st.caption(config.TAGLINE)
    groups = config.examples_by_topic()
    if config.DEMO_MODE:
        st.info(
            f"Demo mode: answers were recorded from Databricks Genie on {recording()['recorded_on']}. "
            "Nothing is sent anywhere. With a Databricks workspace, any question goes to Genie."
        )
        groups = config.examples_by_topic([a["question"] for a in recording()["answers"]])
        asked_by_link = st.query_params.get(
            "q"
        )  # ?q=... asks a recorded question at once (screenshots, links)
        if asked_by_link and not st.session_state.history and not st.session_state.get("link_used"):
            st.session_state.link_used = True
            ask(asked_by_link)
    elif not config.GENIE_SPACE_ID:
        st.error("GENIE_SPACE_ID is not set: attach the Genie space as an app resource named genie-space.")
        st.stop()

    if st.session_state.pending:  # before the examples, so they disappear as soon as a question is asked
        handle_pending()
    if not st.session_state.history:
        show_how_it_works()
        show_welcome(groups)
    for index, entry in enumerate(st.session_state.history):
        show_entry(entry, index)

    remaining = config.MAX_QUESTIONS_PER_SESSION - st.session_state.asked
    # Inside a container the input sits at the end of the page instead of pinned to the window, so the
    # page opens at the top, where a new visitor starts (a pinned input scrolls the page to the bottom).
    question = st.container().chat_input(
        "Ask about schools or neighborhoods in VA, MD or DC"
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
