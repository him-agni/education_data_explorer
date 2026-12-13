"""Unit tests for the app's pure modules (app/config.py, genie_client.py, results.py, events.py).

Genie replies are faked, including the no-query, error and timeout cases. No Streamlit, no workspace.
"""

import json
import pathlib
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))

import pytest  # noqa: E402

import config  # noqa: E402
import events  # noqa: E402
import genie_client as gc  # noqa: E402
import results  # noqa: E402
import sealed  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- scope guard


@pytest.mark.parametrize(
    "question",
    [
        "How many students did Fairfax County have in 2019?",
        "Enrollment in Russell County by year",  # 'ell' inside a word is not English learners
        "How many graduating seniors (grade 12) are there?",
        "Which divisions shrank the most since 2015?",
        "What share of students attend charter schools?",
        "What is the student-teacher ratio in Fairfax County?",  # answerable since v2 (D-042)
        "How many teachers does Montgomery County have?",
        "How many teaching staff does Prince George's County have?",
        "Which schools have the highest poverty rate?",
    ],
)
def test_in_scope_questions_go_to_genie(question):
    assert config.scope_check(question) is None


@pytest.mark.parametrize(
    "question, topic",
    [
        ("Which divisions have the best SOL test scores?", "test scores"),
        ("What are graduation rates by division?", "graduation"),
        ("What is the average class size?", "students per teacher"),  # pointed to the ratio (D-042)
        ("What do teachers earn? Show salaries", "salaries"),
        ("How many custodial staff are there?", "staff"),
        ("How much does Fairfax spend per pupil?", "spending"),
        ("What will enrollment be in 2030?", "forecasts"),
        ("How many English learners are there?", "student programs"),
    ],
)
def test_out_of_scope_questions_are_answered_at_once(question, topic):
    outcome, message = config.scope_check(question)
    assert outcome == "out_of_scope" and topic in message


def test_empty_and_long_questions():
    assert config.scope_check("   ")[0] == "empty"
    assert config.scope_check("x" * (config.MAX_QUESTION_CHARS + 1))[0] == "too_long"


def test_example_questions_match_the_genie_space_samples():
    space = json.loads((REPO / "genie" / "space.json").read_text(encoding="utf-8"))
    assert config.EXAMPLE_QUESTIONS == space["sample_questions"]


def test_examples_pass_the_scope_guard():
    assert all(config.scope_check(q) is None for q in config.EXAMPLE_QUESTIONS)


def grouped_questions(groups):
    return [q for _, questions in groups for q in questions]


def test_example_groups_hold_every_space_sample_and_reach_genie():
    """v2 Phase 8: the start page groups its examples by topic. Every Genie sample question is among them,
    none repeats, and each one goes to Genie (the scope guard would answer it without Genie)."""
    shown = grouped_questions(config.examples_by_topic())
    assert set(config.EXAMPLE_QUESTIONS) <= set(shown)
    assert len(shown) == len(set(shown))
    assert all(config.scope_check(q) is None for q in shown)
    assert all(events.redact(q) == q for q in shown)


def test_demo_mode_groups_only_recorded_questions_and_keeps_the_rest():
    recorded = [
        "How many students are in Montgomery County?",
        "A recorded question in no group",
        "How many students did Howard County Public Schools in Maryland have in each school year?",
    ]
    groups = config.examples_by_topic(recorded)
    assert groups == [
        ("Schools and students", [recorded[2]]),
        ("Handled with care", [recorded[0]]),
        (config.MORE_QUESTIONS, [recorded[1]]),
    ]
    assert config.examples_by_topic([]) == []


def test_every_recorded_demo_question_has_a_topic():
    recording = json.loads((REPO / "app" / "demo_answers.json").read_text(encoding="utf-8"))
    recorded = [a["question"] for a in recording["answers"]]
    topics = [topic for topic, _ in config.examples_by_topic(recorded)]
    assert config.MORE_QUESTIONS not in topics


# ---------------------------------------------------------------- parse_message


def message(status="COMPLETED", attachments=(), error=None):
    return NS(
        status=NS(value=status),
        attachments=list(attachments),
        error=error,
        conversation_id="c1",
        message_id="m1",
    )


def text(content):
    return NS(attachment_id="t", text=NS(content=content), query=None, suggested_questions=None)


def query(sql, description=None):
    return NS(
        attachment_id="a1", text=None, query=NS(query=sql, description=description), suggested_questions=None
    )


def suggestions(*questions):
    return NS(attachment_id="s", text=None, query=None, suggested_questions=NS(questions=list(questions)))


def fetch_rows(columns, rows):
    return lambda attachment_id: (columns, rows)


def test_answer_with_rows():
    msg = message(attachments=[query("SELECT 1", "Total students"), text("Fairfax had 188,887 students.")])
    result = gc.parse_message(msg, fetch_rows(["total_enrollment"], [["188887"]]))
    assert result.kind == "answer" and result.rows == [["188887"]] and result.sql == "SELECT 1"
    assert result.conversation_id == "c1" and result.message_id == "m1"
    assert "Total students" in result.text and "188,887" in result.text


def test_query_with_no_rows_is_empty():
    result = gc.parse_message(message(attachments=[query("SELECT 1")]), fetch_rows(["x"], []))
    assert result.kind == "empty"


def test_no_query_and_a_question_back_is_clarify():
    msg = message(attachments=[text("Please specify whether you mean Richmond City or Richmond County.")])
    assert gc.parse_message(msg, fetch_rows([], [])).kind == "clarify"


def test_no_query_text_only_is_a_message():
    msg = message(attachments=[text("The data does not include test scores.")])
    result = gc.parse_message(msg, fetch_rows([], []))
    assert result.kind == "message" and result.sql == ""


def test_failed_status_is_an_error():
    result = gc.parse_message(
        message(status="FAILED", error=NS(error="warehouse stopped")), fetch_rows([], [])
    )
    assert result.kind == "error" and "FAILED" in result.error and "warehouse stopped" in result.error


def test_repeated_text_is_shown_once_and_suggestions_are_kept():
    msg = message(attachments=[text("Same."), text("Same."), suggestions("Q1?", "Q2?", "Q3?", "Q4?")])
    result = gc.parse_message(msg, fetch_rows([], []))
    assert result.text == "Same." and result.suggestions == ["Q1?", "Q2?", "Q3?"]


# ---------------------------------------------------------------- GenieClient.ask


class FakeGenie:
    """Plays back a list of outcomes: a message object, or an exception to raise."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def _next(self, name, *args):
        self.calls.append(name)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def start_conversation_and_wait(self, space_id, content, timeout=None):
        return self._next("start", space_id, content)

    def create_message_and_wait(self, space_id, conversation_id, content, timeout=None):
        return self._next("follow_up", space_id, conversation_id, content)

    def get_message_attachment_query_result(self, *args):
        manifest = NS(schema=NS(columns=[NS(name="total_enrollment")]))
        return NS(statement_response=NS(manifest=manifest, result=NS(data_array=[["188887"]])))


def client_with(outcomes):
    genie = FakeGenie(outcomes)
    return gc.GenieClient(NS(genie=genie), "space", sleep=lambda s: None), genie


def test_ask_parses_a_good_answer_and_reads_columns():
    client, genie = client_with([message(attachments=[query("SELECT 1")])])
    result = client.ask("Fairfax 2019?")
    assert result.kind == "answer" and result.columns == ["total_enrollment"] and genie.calls == ["start"]


def test_ask_retries_once_after_an_exception():
    client, genie = client_with([RuntimeError("503"), message(attachments=[text("Hello?")])])
    assert client.ask("Q").kind == "clarify" and genie.calls == ["start", "start"]


def test_ask_retries_once_after_failed_status_then_gives_up():
    client, genie = client_with([message(status="FAILED"), message(status="FAILED")])
    result = client.ask("Q")
    assert result.kind == "error" and len(genie.calls) == 2


def test_timeout_is_not_retried():
    client, genie = client_with([TimeoutError("slow")])
    result = client.ask("Q")
    assert result.kind == "timeout" and genie.calls == ["start"]


def test_follow_up_uses_the_conversation():
    client, genie = client_with([message(attachments=[text("Richmond City has 20,962.")])])
    client.ask("Richmond City", conversation_id="c1")
    assert genie.calls == ["follow_up"]


# ---------------------------------------------------------------- results


def test_to_number():
    assert results.to_number("188887") == 188887 and isinstance(results.to_number("188887"), int)
    assert results.to_number("4.69") == 4.69
    assert results.to_number("2019-20") == "2019-20"
    assert results.to_number(None) is None


def test_state_trend_is_a_line_chart():
    rows = results.typed_rows([["2015", "1283548"], ["2016", "1286853"], ["2017", "1291462"]])
    chart = results.choose_chart(["school_year", "total_enrollment"], rows)
    assert chart == {"type": "line", "x": "school_year", "y": ["total_enrollment"], "color": None}


def test_several_districts_over_years_get_one_line_each():
    cols = ["district_name", "school_year_label", "total_enrollment"]
    rows = [
        [d, f"{y}-{(y + 1) % 100:02d}", str(1000 + y)] for d in ("A", "B", "C") for y in range(2019, 2025)
    ]
    chart = results.choose_chart(cols, results.typed_rows(rows))
    assert chart["type"] == "line" and chart["x"] == "school_year_label" and chart["color"] == "district_name"


def test_categories_are_a_bar_chart():
    rows = results.typed_rows([["Suburb, large", "168"], ["Rural, distant", "156"], ["City, midsize", "132"]])
    assert results.choose_chart(["locale", "title_i_schools"], rows)["type"] == "bar"


def test_no_chart_for_one_value_or_a_long_ranking():
    assert results.choose_chart(["total_enrollment"], [[188887]]) is None
    long = results.typed_rows([[f"Division {i}", str(i)] for i in range(131)])
    assert results.choose_chart(["district_name", "change"], long) is None


def test_ids_are_not_measures():
    rows = results.typed_rows([["5102250", "Loudoun", "5284"], ["5100840", "Chesterfield", "4535"]])
    assert results.numeric_columns(["leaid", "district_name", "change"], rows) == [2]


def test_preview_notes_long_tables():
    assert results.preview([[1]] * 5, 25) == ([[1]] * 5, "")
    shown, note = results.preview([[i] for i in range(131)], 25)
    assert len(shown) == 25 and "25 of 131" in note


def test_friendly_column():
    assert results.friendly_column("school_year_label") == "School year label"


# ---------------------------------------------------------------- events


def test_build_event_fills_every_column_and_refuses_unknown_fields():
    event = events.build_event("s1", "question", question="Q?", outcome="answer", row_count=3)
    assert set(event) == set(events.COLUMNS) and event["rating"] is None
    assert len(event["event_id"]) == 32 and event["session_id"] == "s1"
    with pytest.raises(ValueError):
        events.build_event("s1", "question", colour="red")


def test_long_text_is_cut():
    event = events.build_event("s1", "question", question="x" * 10000)
    assert len(event["question"]) == events.MAX_TEXT


def test_event_file_path_and_content():
    event = events.build_event("s1", "question", question="'); DROP TABLE x; --", latency_seconds=14.2)
    path = events.event_path("/Volumes/workspace/ops/app_event_files/", event)
    assert (
        path == f"/Volumes/workspace/ops/app_event_files/{event['created_at'][:10]}/{event['event_id']}.enc"
    )
    data = json.loads(events.event_json(event))
    assert list(data) == sorted(events.COLUMNS) and data["question"] == "'); DROP TABLE x; --"
    assert data["latency_seconds"] == 14.2 and data["rating"] is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("email me at Jane.Doe+x@school.k12.va.us please", "email me at [email] please"),
        ("call (804) 555-0142 or 804.555.0142 or +1 804-555-0142", "call [phone] or [phone] or [phone]"),
        ("my SSN is 123-45-6789", "my SSN is [id number]"),
        # enrollment questions keep their numbers, years, IDs and ranges
        ("Did Fairfax have 188,887 students in 2019-20?", "Did Fairfax have 188,887 students in 2019-20?"),
        ("Show school 510126000476 from 2015-2024", "Show school 510126000476 from 2015-2024"),
        ("Grades 9-12 in 2020-21 and 2021-22", "Grades 9-12 in 2020-21 and 2021-22"),
    ],
)
def test_personal_details_are_redacted_before_logging(text, expected):
    assert events.redact(text) == expected
    assert events.build_event("s", "question", question=text)["question"] == expected


def test_write_event_never_raises():
    class Broken:
        def upload(self, *args, **kwargs):
            raise PermissionError("no WRITE VOLUME")

    _, public = sealed.new_key_pair(2048)
    error = events.write_event(NS(files=Broken()), "/Volumes/w/ops/v", events.build_event("s", "x"), public)
    assert "no WRITE VOLUME" in error


def test_write_event_writes_only_sealed_files():
    calls = []

    class Ok:
        def upload(self, path, contents, overwrite):
            calls.append((path, contents.read(), overwrite))

    private, public = sealed.new_key_pair(2048)
    event = events.build_event("s", "x", question="How many students in Fairfax?")
    assert events.write_event(NS(files=Ok()), "/Volumes/w/ops/v", event, public) == ""
    path, blob, overwrite = calls[0]
    assert path.endswith(f"/{event['event_id']}.enc") and overwrite is False
    assert b"Fairfax" not in blob  # the stored file is ciphertext
    assert json.loads(sealed.open_sealed(blob, private))["question"] == "How many students in Fairfax?"


def test_without_the_public_key_nothing_is_written():
    calls = []
    files = NS(upload=lambda *a, **k: calls.append(a))
    error = events.write_event(NS(files=files), "/Volumes/w/ops/v", events.build_event("s", "x"), b"")
    assert "no public key" in error and calls == []


def test_sealed_files_need_the_right_key_and_detect_tampering():
    private, public = sealed.new_key_pair(2048)
    other_private, _ = sealed.new_key_pair(2048)
    blob = sealed.seal(b'{"a": 1}', public)
    assert sealed.open_sealed(blob, private) == b'{"a": 1}'
    with pytest.raises(sealed.SealError):
        sealed.open_sealed(blob, other_private)
    document = json.loads(blob)
    document["data"] = document["data"][:-4] + "AAAA"
    with pytest.raises(sealed.SealError):
        sealed.open_sealed(json.dumps(document).encode(), private)
    with pytest.raises(sealed.SealError):
        sealed.open_sealed(b'{"question": "plain"}', private)


def test_the_committed_public_key_is_a_public_key_only():
    text = (REPO / "app" / "event_public_key.pem").read_text(encoding="ascii")
    assert text.startswith("-----BEGIN PUBLIC KEY-----") and "PRIVATE" not in text
    assert config.EVENT_PUBLIC_KEY == text.encode("ascii")


def test_data_as_of_line():
    info = {
        "first_school_year_label": "2015-16",
        "latest_school_year_label": "2024-25",
        "source_pulled_on": "2026-11-25",
    }
    assert events.data_as_of(info) == (
        "School years 2015-16 to 2024-25, data as of 2026-11-25 (pulled from the Urban Institute)"
    )
    assert events.data_as_of({}) == ""


@pytest.mark.parametrize(
    "text, expected",
    [  # outside review, 2026-12-03: these used to survive redaction
        ("call 2025550123 tonight", "call [phone] tonight"),
        ("my number is +442079460958", "my number is [phone]"),
        ("or +44 20 7946 0958", "or [phone]"),
        ("SSN 123456789", "SSN [id number]"),
        ("we live at 1234 Oak Hill Road in Reston", "we live at [street address] in Reston"),
        # and real enrollment questions are untouched
        (
            "enrollment of 1271837 rows and school 510126000476",
            "enrollment of 1271837 rows and school 510126000476",
        ),
        ("Route 7 schools and 12 schools on Main", "Route 7 schools and 12 schools on Main"),
    ],
)
def test_broader_redaction(text, expected):
    assert events.redact(text) == expected


def test_every_benchmark_question_reaches_genie_unchanged():
    """Redaction runs before Genie now (D-034), so it must never change a real enrollment question."""
    import csv

    rows = csv.DictReader((REPO / "eval" / "questions.csv").open(encoding="utf-8"))
    questions = [r["question"] for r in rows] + config.EXAMPLE_QUESTIONS
    assert [q for q in questions if events.redact(q) != q] == []


# ---------------------------------------------------------------- Genie conversation expiry (D-035)


def test_only_conversations_past_retention_are_expired():
    day = 86_400_000
    now = 100 * day
    convos = [
        NS(conversation_id="old", created_timestamp=now - 91 * day),
        NS(conversation_id="recent", created_timestamp=now - 89 * day),
        NS(conversation_id="no_time", created_timestamp=None),
    ]
    assert gc.conversations_to_expire(convos, now, 90) == ["old"]


def test_expiry_pages_through_and_deletes_only_old_ones():
    day = 86_400_000
    now_s = 200 * day / 1000
    pages = {
        None: NS(conversations=[NS(conversation_id="a", created_timestamp=10 * day)], next_page_token="p2"),
        "p2": NS(conversations=[NS(conversation_id="b", created_timestamp=199 * day)], next_page_token=None),
    }
    deleted = []

    class Genie:
        def list_conversations(self, space_id, page_size=None, page_token=None):
            return pages[page_token]

        def delete_conversation(self, space_id, conversation_id):
            deleted.append(conversation_id)

    checked, removed = gc.expire_conversations(NS(genie=Genie()), "s", 90, now=lambda: now_s)
    assert (checked, removed, deleted) == (2, 1, ["a"])


def test_a_ranking_bar_chart_shows_the_change_not_the_start_value():
    """Batch C: the demo's "gained the most" chart plotted 2015-16 enrollment, the first numeric column."""
    cols = ["district_name", "students_2015_16", "students_2024_25", "change_in_students"]
    rows = results.typed_rows([["Loudoun", "76202", "81486", "5284"], ["Stafford", "27841", "31812", "3971"]])
    assert results.choose_chart(cols, rows)["y"] == ["change_in_students"]
    plain = results.typed_rows([["A", "1", "2"], ["B", "3", "4"]])
    assert results.choose_chart(["name", "first", "second"], plain)["y"] == ["second"]  # the last number
    assert results.choose_chart(["locale", "title_i_schools"], [["City", 5], ["Rural", 9]])["y"] == [
        "title_i_schools"
    ]


# ---------------------------------------------------------------- tracing (D-038)

import tracing  # noqa: E402


class FakeSpan:
    def __init__(self, fail=False):
        self.inputs, self.outputs, self.fail, self.closed = None, None, fail, False

    def set_inputs(self, inputs):
        self.inputs = inputs

    def set_outputs(self, outputs):
        if self.fail:
            raise RuntimeError("tracking server down")
        self.outputs = outputs

    def set_attribute(self, key, value):
        raise RuntimeError("tracking server down")


class FakeMlflow:
    def __init__(self, span=None, fail_start=False):
        self.span, self.fail_start, self.names = span or FakeSpan(), fail_start, []

    def start_span(self, name, span_type):
        if self.fail_start:
            raise RuntimeError("no experiment")
        self.names.append((name, span_type))
        outer = self

        class Manager:
            def __enter__(self):
                return outer.span

            def __exit__(self, *exc):
                outer.span.closed, outer.span.error = True, exc[1]

        return Manager()


@pytest.fixture
def traced(monkeypatch):
    monkeypatch.setattr(config, "TRACE_EXPERIMENT", "/Shared/test-traces")
    monkeypatch.setattr(config, "DEMO_MODE", False)
    monkeypatch.setattr(tracing, "_state", {})
    return monkeypatch


def test_tracing_is_off_without_an_experiment_or_in_demo_mode(monkeypatch):
    monkeypatch.setattr(config, "TRACE_EXPERIMENT", "")
    assert not tracing.enabled()
    with tracing.span("answer_question", "AGENT", {"question": "q"}) as step:
        step.set_outputs({"kind": "answer"})  # a no-op, no error
    monkeypatch.setattr(config, "TRACE_EXPERIMENT", "/Shared/x")
    monkeypatch.setattr(config, "DEMO_MODE", True)
    assert not tracing.enabled()


def test_span_records_inputs_and_outputs_and_closes(traced):
    fake = FakeMlflow()
    traced.setattr(tracing, "_state", {"mlflow": fake})
    with tracing.span("genie", "TOOL", {"question": "q"}) as step:
        step.set_outputs({"kind": "answer"})
        step.set_attribute("x", 1)  # fails inside MLflow, swallowed
    assert fake.names == [("genie", "TOOL")]
    assert fake.span.inputs == {"question": "q"} and fake.span.outputs == {"kind": "answer"}
    assert fake.span.closed


def test_tracing_failures_never_reach_the_answer(traced):
    traced.setattr(tracing, "_state", {"mlflow": FakeMlflow(fail_start=True)})
    with tracing.span("genie") as step:
        step.set_outputs({"kind": "answer"})
    failing = FakeMlflow(span=FakeSpan(fail=True))
    traced.setattr(tracing, "_state", {"mlflow": failing})
    with tracing.span("genie") as step:
        step.set_outputs({"kind": "answer"})
    assert failing.span.closed


def test_an_error_in_the_traced_code_still_closes_the_span_and_propagates(traced):
    fake = FakeMlflow()
    traced.setattr(tracing, "_state", {"mlflow": fake})
    with pytest.raises(ValueError), tracing.span("genie"):
        raise ValueError("Genie failed")
    assert fake.span.closed and isinstance(fake.span.error, ValueError)


def test_trace_keeps_sql_and_counts_never_rows():
    result = gc.GenieResult(
        kind="answer", sql="SELECT 1" * 1000, rows=[["Fairfax", 180000]] * 3, latency_seconds=12.5
    )
    out = tracing.genie_outputs(result)
    assert out["row_count"] == 3 and out["latency_seconds"] == 12.5 and out["kind"] == "answer"
    assert len(out["sql"]) == tracing.MAX_TEXT
    assert "Fairfax" not in json.dumps(out)


# ---------------------------------------------------------------- v2 Phase 6: picker, scope guard, map


def test_scoped_question_adds_the_picked_scope_only():
    question = "How many students were enrolled in 2023-24?"
    assert config.scoped_question(question, config.ALL_STATES) == question
    assert config.scoped_question(question, "Maryland") == (
        question + "\n\n(Scope picked in the app: Maryland only.)"
    )
    dmv = config.scoped_question(question, "DMV region")
    assert dmv.startswith(question) and "in_dmv_region" in dmv and "dmv_jurisdiction" in dmv
    assert set(config.SCOPE_NOTES) == set(config.SCOPES) - {config.ALL_STATES}


@pytest.mark.parametrize(
    "question, topic",
    [
        ("What is the safest ZIP code in the DMV?", "crime or safety"),
        ("Crime rates by county in Maryland", "crime or safety"),
        ("Which ZIP code has the best schools?", "school ratings"),
        ("Show GreatSchools ratings for Fairfax", "school ratings"),
    ],
)
def test_the_scope_guard_declines_ratings_and_safety(question, topic):
    outcome, message = config.scope_check(question)
    assert outcome == "out_of_scope" and topic in message and "neighborhood" in message


@pytest.mark.parametrize(
    "question",
    [
        "What was the student-teacher ratio in Fairfax County Public Schools in 2023-24?",
        "What was the median household income in ZIP code 22201 in 2020-2024?",
        "How many charter schools operated in Maryland in 2024-25?",
        "How many Title I schools did Maryland have in 2021-22?",
        "What was the poverty rate in the neighborhood around Bethesda-Chevy Chase High School?",
        "Which counties and cities make up the DMV region?",
    ],
)
def test_the_scope_guard_lets_covered_questions_through(question):
    assert config.scope_check(question) is None


def test_map_points_from_school_coordinates():
    columns = ["school_name", "latitude", "longitude", "total_enrollment"]
    rows = [
        ["Annandale High", "38.83", "-77.19", "2400"],
        ["Bad row", "0", "0", "1"],
        ["No place", None, None, "5"],
    ]
    points, missing = results.map_points(columns, rows, {})
    assert points == [{"lat": 38.83, "lon": -77.19, "label": "Annandale High"}] and missing == 2
    assert results.has_coordinates(columns) and not results.has_coordinates(["zcta"])


def test_map_points_from_zip_codes():
    zips = {"20814": [38.99, -77.1], "22201": [38.88, -77.09]}
    rows = [["20814", "2020-2024", "180000"], ["22201", "2015-2019", "150000"], ["99999", "2020-2024", "1"]]
    points, missing = results.map_points(["zcta", "period", "median_household_income"], rows, zips)
    # the period is the first text column, so it labels the point; the ZIP code is the fallback label
    assert [p["label"] for p in points] == ["2020-2024", "2015-2019"] and missing == 1
    numeric, _ = results.map_points(["zip", "schools"], [[20814, 3]], zips)
    assert numeric == [{"lat": 38.99, "lon": -77.1, "label": "20814"}]


def test_no_map_without_a_place_column():
    assert results.map_points(["state_name", "total_enrollment"], [["Maryland", "891525"]], {}) == ([], 0)


def test_map_view_fits_the_points():
    one = results.map_view([{"lat": 38.9, "lon": -77.0}])
    assert one["zoom"] == 11.0 and one["latitude"] == 38.9
    states = results.map_view([{"lat": 36.6, "lon": -83.6}, {"lat": 39.7, "lon": -75.1}])
    assert 5.5 <= states["zoom"] <= 6.5


def test_the_zip_points_file_covers_the_study_area():
    points = json.loads((REPO / "app" / "zip_points.json").read_text(encoding="utf-8"))
    assert len(points) == 1437 and all(len(code) == 5 for code in points)
    box = results.DMV_BOX
    inside = [
        box["lat"][0] <= lat <= box["lat"][1] and box["lon"][0] <= lon <= box["lon"][1]
        for lat, lon in points.values()
    ]
    assert sum(inside) >= 1430  # a few ZIP areas cross into a neighbor state, all near the border


def test_gold_schema_switches_the_allow_list(monkeypatch):
    import importlib

    monkeypatch.setenv("GOLD_SCHEMA", "v2_gold")
    v2 = importlib.reload(config)
    try:
        assert "workspace.v2_gold.area_profile" in v2.ALLOWED_TABLES
        assert not any(".gold." in t for t in v2.ALLOWED_TABLES)
        monkeypatch.setenv("GOLD_SCHEMA", "bronze")
        with pytest.raises(ValueError, match="GOLD_SCHEMA"):
            importlib.reload(config)
    finally:
        monkeypatch.delenv("GOLD_SCHEMA")
        importlib.reload(config)
    assert "workspace.gold.area_profile" in config.ALLOWED_TABLES


def test_a_ranking_within_one_year_is_a_bar_chart_not_a_line():
    """Phase 7 screenshots: a top-five for 2024-25 also returned school_year_label, and the app drew it as a
    line chart over a single year, with one series per district: an empty chart."""
    cols = ["district_name", "total_enrollment", "school_year_label"]
    rows = results.typed_rows(
        [
            ["Montgomery", "159181", "2024-25"],
            ["Prince George's", "132123", "2024-25"],
            ["Baltimore", "110024", "2024-25"],
        ]
    )
    assert results.choose_chart(cols, rows) == {
        "type": "bar",
        "x": "district_name",
        "y": ["total_enrollment"],
        "color": None,
    }


def test_coordinates_are_never_the_charted_measure():
    cols = ["school_name", "total_enrollment", "latitude", "longitude"]
    rows = results.typed_rows([["A High", "2900", "38.88", "-77.11"], ["B High", "149", "38.86", "-77.08"]])
    chart = results.choose_chart(cols, rows)
    assert chart is None or chart["y"] == ["total_enrollment"]
    only_places = results.typed_rows([["A High", "38.88", "-77.11"], ["B High", "38.86", "-77.08"]])
    assert results.choose_chart(["school_name", "latitude", "longitude"], only_places) is None


def test_quality_flags_and_margins_of_error_are_never_charted():
    """Found in the Phase 8 demo answers: DC incomes by ZIP code were drawn as their margins of error summed
    by reliability flag, and a trend was split into a line per 'suspect' flag."""
    income = "median_household_income"
    cols = ["zcta", income, f"{income}_moe", f"{income}_reliability"]
    rows = results.typed_rows(
        [["20001", "138059.0", "8211.0", "reliable"], ["20006", "35011.0", "32229.0", "unreliable"]]
    )
    assert results.choose_chart(cols, rows) == {
        "type": "bar",
        "x": "zcta",
        "y": [income],
        "color": None,
    }
    cols = ["school_year_label", "students_per_teacher", "students_per_teacher_suspect"]
    rows = results.typed_rows([["2015-16", "13.1", "false"], ["2016-17", "15.0", "false"]])
    assert results.choose_chart(cols, rows) == {
        "type": "line",
        "x": "school_year_label",
        "y": ["students_per_teacher"],
        "color": None,
    }
    cols = ["school_name", "meps_poverty_pct", "meps_poverty_se"]
    rows = results.typed_rows([["A High", "19.3", "1.1"], ["B High", "3.3", "0.6"]])
    assert results.choose_chart(cols, rows)["y"] == ["meps_poverty_pct"]


def test_a_column_with_one_value_is_not_a_category():
    """One ZIP code over two periods is one line, not a series named 20814; a district's schools are bars."""
    cols = ["zcta", "period", "median_household_income"]
    rows = results.typed_rows([["20814", "2015-2019", "156937"], ["20814", "2020-2024", "150996"]])
    assert results.choose_chart(cols, rows)["color"] is None
    cols = ["school_name", "district_name", "school_year_label", "meps_poverty_pct", "meps_poverty_se"]
    rows = results.typed_rows(
        [["A HIGH", "Arlington", "2022-23", "19.3", "1.1"], ["B HIGH", "Arlington", "2022-23", "3.3", "0.6"]]
    )
    assert results.choose_chart(cols, rows) == {
        "type": "bar",
        "x": "school_name",
        "y": ["meps_poverty_pct"],
        "color": None,
    }
