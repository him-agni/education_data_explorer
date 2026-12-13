"""Unit tests for app/guard.py: rate limits, the shared answer cache, the user key, the gold-only SQL check
and the markdown sanitiser. A fake clock drives time; no Streamlit, no workspace."""

import pathlib
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))

import pytest  # noqa: E402

import config  # noqa: E402
import guard  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# ---------------------------------------------------------------- rate limits


def test_limiter_allows_up_to_the_count_then_says_how_long_to_wait():
    clock = Clock()
    limiter = guard.RateLimiter({"user": [(3, 60)]}, clock=clock)
    assert [limiter.hit([("user", "a")]) for _ in range(3)] == [(0.0, "")] * 3
    clock.now += 10
    assert limiter.hit([("user", "a")]) == (50.0, "user")  # the oldest of the three leaves the window at 60 s
    clock.now += 50
    assert limiter.hit([("user", "a")]) == (0.0, "")


def test_limiter_keeps_users_apart():
    limiter = guard.RateLimiter({"user": [(1, 60)]}, clock=Clock())
    assert limiter.hit([("user", "a")]) == (0.0, "")
    assert limiter.hit([("user", "b")]) == (0.0, "")
    assert limiter.hit([("user", "a")])[0] > 0


def test_limiter_applies_every_window():
    clock = Clock()
    limiter = guard.RateLimiter({"user": [(5, 60), (6, 86_400)]}, clock=clock)
    for _ in range(5):
        assert limiter.hit([("user", "a")])[0] == 0
        clock.now += 15
    assert limiter.hit([("user", "a")])[0] == 0  # sixth: the minute window has moved on
    clock.now += 120
    wait, scope = limiter.hit([("user", "a")])  # seventh: over the daily count
    assert scope == "user" and wait > 3600


def test_a_refused_hit_uses_nothing_and_names_the_scope_that_refused():
    limiter = guard.RateLimiter({"user": [(5, 60)], "app": [(2, 60)]}, clock=Clock())
    assert limiter.hit([("user", "a"), ("app", "all")])[0] == 0
    assert limiter.hit([("user", "b"), ("app", "all")])[0] == 0
    assert limiter.hit([("user", "c"), ("app", "all")])[1] == "app"
    # user c was refused by the app limit, so c's own allowance is untouched
    assert limiter.hit([("user", "c")]) == (0.0, "")


def test_limiter_forgets_idle_keys_when_it_holds_too_many():
    clock = Clock()
    limiter = guard.RateLimiter({"user": [(1, 60)]}, clock=clock, max_keys=10)
    for n in range(11):
        limiter.hit([("user", str(n))])
    clock.now += 61
    limiter.hit([("user", "new")])
    assert len(limiter._hits) == 1


def test_limiter_is_safe_across_threads():
    limiter = guard.RateLimiter({"app": [(50, 60)]})
    allowed = []

    def worker():
        for _ in range(20):
            allowed.append(limiter.hit([("app", "all")])[0] == 0)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(allowed) == 50


def test_wait_messages():
    assert "30 seconds" in guard.wait_message(29.6, "user")
    assert "other people" in guard.wait_message(5, "app")
    assert "today" in guard.wait_message(40_000, "user")


def test_config_limits_have_the_shape_the_limiter_expects():
    for limits in (config.SUBMISSION_LIMITS, config.GENIE_LIMITS):
        for pairs in limits.values():
            assert all(count > 0 and window > 0 for count, window in pairs)
    assert set(config.GENIE_LIMITS) == {"user", "app"}


# ---------------------------------------------------------------- answer cache


def test_cache_key_ignores_case_spacing_and_end_punctuation_but_not_the_data_version():
    a = guard.cache_key("How many students in Fairfax County?", "v1")
    assert a == guard.cache_key("  how many  students in fairfax county ", "v1")
    assert a != guard.cache_key("How many students in Fairfax County?", "v2")
    assert a != guard.cache_key("How many students in Arlington County?", "v1")


def test_cache_expires_and_evicts_the_least_recently_used():
    clock = Clock()
    cache = guard.AnswerCache(ttl_seconds=100, max_entries=2, clock=clock)
    cache.put("a", {"n": 1})
    cache.put("b", {"n": 2})
    assert cache.get("a") == {"n": 1}  # a is now the most recently used
    cache.put("c", {"n": 3})
    assert cache.get("b") is None and len(cache) == 2
    clock.now += 101
    assert cache.get("a") is None


def test_cache_hands_out_copies():
    cache = guard.AnswerCache(60, 10, clock=Clock())
    value = {"rows": [[1, 2]]}
    cache.put("k", value)
    value["rows"].append([3, 4])
    got = cache.get("k")
    got["rated"] = "up"
    assert cache.get("k") == {"rows": [[1, 2]]}


def test_cache_can_be_switched_off():
    cache = guard.AnswerCache(0, 10, clock=Clock())
    cache.put("k", {"n": 1})
    assert cache.get("k") is None


@pytest.mark.parametrize("kind", ["clarify", "error", "timeout", "withheld"])
def test_only_finished_standalone_answers_are_shared(kind):
    assert guard.cacheable({"kind": kind}) is None


def test_shared_answers_drop_the_askers_conversation():
    entry = {
        "kind": "answer",
        "question": "q",
        "rows": [["1"]],
        "conversation_id": "c1",
        "message_id": "m1",
        "latency_seconds": 14.2,
        "error": "",
        "rated": "up",
    }
    shared = guard.cacheable(entry)
    assert shared["conversation_id"] == "" and shared["message_id"] == "" and shared["latency_seconds"] == 0.0
    assert shared["rows"] == [["1"]]


# ---------------------------------------------------------------- who is asking


def test_user_key_hashes_the_proxy_identity_and_falls_back_to_the_session():
    key = guard.user_key({"X-Forwarded-Email": "Someone@Example.com"}, "s1")
    assert key.startswith("u:") and "example" not in key.lower()
    assert key == guard.user_key({"X-Forwarded-Email": " someone@example.com"}, "other")
    assert guard.user_key({"X-Forwarded-User": "123@456"}, "s1").startswith("u:")
    assert guard.user_key({}, "s1") == "s:s1"
    assert guard.user_key(None, "s1") == "s:s1"


# ---------------------------------------------------------------- what Genie ran (allow-list, D-034)

ALLOWED = config.ALLOWED_TABLES


def test_allowed_tables_are_the_genie_space_tables():
    import json

    space = json.loads((pathlib.Path(__file__).resolve().parents[1] / "genie" / "space.json").read_text())
    assert config.GENIE_TABLES == space["tables"]
    assert ALLOWED == {f"workspace.{t}" for t in space["tables"]}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT school_year, total_enrollment FROM workspace.gold.state_year_enrollment ORDER BY 1",
        "WITH t AS (SELECT * FROM `workspace`.`gold`.`district_year_enrollment`) SELECT * FROM t",
        "-- totals\nSELECT COUNT(*) FROM workspace.gold.school_year_profile WHERE school_name ILIKE '%fax%'",
        "SELECT a.x FROM workspace.gold.district_year_grade AS a "
        "JOIN workspace.gold.district_year_enrollment b ON a.leaid = b.leaid",
        "SELECT * FROM gold.state_year_enrollment",  # schema.table: the session catalog
        "SELECT EXTRACT(YEAR FROM current_date()) AS y FROM workspace.gold.state_year_enrollment",
        "SELECT TRIM(BOTH ' ' FROM school_name) FROM workspace.gold.school_year_profile",
        "SELECT * FROM workspace.gold.state_year_enrollment WHERE note = 'FROM ops.app_events; x'",
        "WITH a AS (SELECT 1 AS x), b AS (SELECT * FROM a) SELECT * FROM b",
        "SELECT * FROM VALUES (1), (2) AS t(x)",
        "SELECT 1;",
        "",
    ],
)
def test_published_reads_are_shown(sql):
    assert guard.query_problem(sql, ALLOWED) == ""
    assert not guard.reads_outside_gold(sql, ALLOWED)


@pytest.mark.parametrize(
    "sql, reason",
    [
        ("SELECT * FROM other_catalog.private.customer_records", "not a published table"),  # outside review
        (
            "SELECT * FROM csv.`/Volumes/workspace/ops/app_event_files/2026-12-02/`",
            "file path",
        ),  # outside review
        ("SELECT * FROM json.`/Volumes/workspace/ops/app_event_files/`", "file path"),
        ("SELECT * FROM read_files('/Volumes/workspace/bronze/raw/urban')", "file, network or secret"),
        ("SELECT secret('scope', 'key')", "file, network or secret"),
        ("SELECT * FROM range(10)", "function range"),
        ("SELECT question FROM workspace.ops.app_events", "not a published table"),
        ("SELECT * FROM `ops`.`app_events`", "not a published table"),
        ("SELECT * FROM app_events", "not a published table"),
        ("SELECT * FROM workspace.gold.dataset_info", "not a published table"),  # gold, but not in the space
        ("SELECT * FROM workspace.silver.school_year", "not a published table"),
        ("SELECT * FROM workspace.information_schema.tables", "not a published table"),
        ("SELECT * FROM workspace.gold.district_year_grade g, workspace.ops.app_events e", "app_events"),
        (
            "SELECT * FROM workspace.gold.district_year_grade "
            "JOIN workspace.silver.school_year USING (leaid)",
            "silver",
        ),
        ("SELECT * FROM (SELECT * FROM `workspace`.`ops`.`app_events`)", "app_events"),
        (
            "SELECT * FROM gold.state_year_enrollment WHERE leaid IN (SELECT leaid FROM ops.run_log)",
            "run_log",
        ),
        ("WITH x AS (SELECT * FROM system.access.audit) SELECT * FROM x", "system.access.audit"),
        ("DELETE FROM workspace.gold.state_year_enrollment", "not a read query"),
        ("INSERT INTO workspace.gold.dataset_info VALUES (1)", "not a read query"),
        ("SELECT 1; DROP TABLE workspace.gold.dataset_info", "more than one statement"),
        ("/* hide */ UPDATE workspace.gold.dataset_info SET x = 1", "not a read query"),
    ],
)
def test_anything_else_is_withheld_with_a_reason(sql, reason):
    problem = guard.query_problem(sql, ALLOWED)
    assert reason in problem, problem
    assert guard.reads_outside_gold(sql, ALLOWED)


# ---------------------------------------------------------------- showing text (plain text, D-034)


def test_plain_text_drops_bold_markers_and_nothing_else():
    assert guard.plain_text("In 2024-25, **17.22%** were Asian.") == "In 2024-25, 17.22% were Asian."
    hostile = "![a [b] c](//attacker.example/pixel) [x](https://e.example) <img src=x>"
    assert guard.plain_text(hostile) == hostile  # shown by st.text, which renders no Markdown or HTML
    assert guard.plain_text(None) == ""


@pytest.mark.parametrize(
    "label",
    [
        "![a [b] c](//attacker.example/pixel)",  # the outside review's bypass of the old sanitiser
        "![x](https://attacker.example/p.png?d=1)",
        "[click](https://attacker.example)",
        "**bold** _it_ `code` :red[x] $x$",
    ],
)
def test_escaped_labels_contain_no_live_markdown(label):
    escaped = guard.escape_markdown(label)
    unescaped = [
        ch for i, ch in enumerate(escaped) if ch in "![]()*_`:$" and (i == 0 or escaped[i - 1] != "\\")
    ]
    assert unescaped == []
    assert escaped.replace("\\", "") == label.replace("\\", "")


def test_ordinary_questions_survive_escaping_readably():
    assert guard.escape_markdown("How many students in Fairfax?") == "How many students in Fairfax?"


def test_cache_key_keeps_scopes_apart():
    question = "How many students were enrolled in 2023-24?"
    assert guard.cache_key(question, "v1", "Maryland") != guard.cache_key(question, "v1", "Virginia")
    assert guard.cache_key(question, "v1") == guard.cache_key(question, "v1", "")
