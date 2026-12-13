"""Unit tests for eval/run_eval.py scoring (pure functions, no Genie or warehouse)."""

import csv
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "eval"))

import pytest  # noqa: E402

import run_eval as ev  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- normalize_value


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, None),
        ("", None),
        ("188887", 188887.0),
        ("188,887", 188887.0),
        ("188887.0", 188887.0),
        ("4.69", 4.7),
        ("4.7", 4.7),
        ("-0.04", 0.0),
        ("1.65", 1.7),  # half up, as SQL ROUND shows it (float round() gives 1.6)
        ("-1.65", -1.7),
        ("1.649", 1.6),
        ("1e3", 1000.0),
        ("1e40", 1e40),
        ("2019-20", 2019.0),  # a school-year label equals its beginning year
        ("2019", 2019.0),
        ("  Fairfax County Public Schools ", "fairfax county public schools"),
        ("true", "true"),
    ],
)
def test_normalize_value(raw, expected):
    assert ev.normalize_value(raw) == expected


# ---------------------------------------------------------------- match_rows

GOLD_COLS = ["district_name", "enrollment_2015", "enrollment_latest", "change"]
GOLD = [["Loudoun", "76202", "81486", "5284"], ["Frederick", "13000", "14000", "1000"]]


def test_exact_result_passes():
    assert ev.match_rows(GOLD, GOLD_COLS, GOLD, [GOLD_COLS])[0]


def test_row_order_column_order_names_and_extra_columns_do_not_matter():
    genie = [["1000", "Frederick", "x"], ["5284", "Loudoun", "y"]]
    passed, _, detail = ev.match_rows(GOLD, GOLD_COLS, genie, [["district_name", "change"]])
    assert passed, detail


def test_missing_required_column_fails():
    genie = [["Loudoun"], ["Frederick"]]
    passed, tag, detail = ev.match_rows(GOLD, GOLD_COLS, genie, [GOLD_COLS])
    assert not passed and tag == "values" and "enrollment_2015" in detail


def test_identity_only_ranking_passes_without_the_measure():
    genie = [["Frederick"], ["Loudoun"]]
    assert ev.match_rows(GOLD, GOLD_COLS, genie, [["district_name"]])[0]


def test_wrong_set_of_names_fails():
    genie = [["Loudoun"], ["Prince William"]]
    assert not ev.match_rows(GOLD, GOLD_COLS, genie, [["district_name"]])[0]


def test_different_row_count_fails_first():
    passed, tag, _ = ev.match_rows(GOLD, GOLD_COLS, GOLD[:1], [["district_name"]])
    assert not passed and tag == "row_count"


def test_values_must_line_up_row_by_row():
    # each column has the right values, but they are paired with the wrong division
    genie = [["Loudoun", "1000"], ["Frederick", "5284"]]
    passed, tag, detail = ev.match_rows(GOLD, GOLD_COLS, genie, [["district_name", "change"]])
    assert not passed and "row by row" in detail


def test_alternative_column_sets():
    cols = ["school_year", "race", "enrollment", "pct"]
    gold = [["2024", "White", "64095", "35.74"], ["2024", "Black", "17464", "9.74"]]
    counts_only = [["2024-25", "White", "64095"], ["2024-25", "Black", "17464"]]
    sets = [["school_year", "race", "pct"], ["school_year", "race", "enrollment"]]
    assert ev.match_rows(gold, cols, counts_only, sets)[0]


def test_percent_rounded_to_one_decimal_matches():
    assert ev.match_rows([["4.69"]], ["pct"], [["4.7"]], [["pct"]])[0]


def test_percent_as_fraction_does_not_match():
    assert not ev.match_rows([["4.69"]], ["pct"], [["0.0469"]], [["pct"]])[0]


def test_both_empty_passes():
    assert ev.match_rows([], ["x"], [], [["x"]])[0]


def test_unknown_required_column_is_a_bug():
    with pytest.raises(ValueError):
        ev.match_rows(GOLD, GOLD_COLS, GOLD, [["not_a_column"]])


# ---------------------------------------------------------------- score


def reply(sql=None, rows=None, text=None, status="COMPLETED", error=None):
    return {"sql": sql, "rows": rows or [], "text": text, "status": status, "error": error}


def test_decline_passes_without_sql_or_rows():
    assert ev.score("decline", reply(text="The data has no test scores."))[0] == "pass"
    assert ev.score("decline", reply(sql="SELECT 1", rows=[]))[0] == "pass"


def test_decline_fails_when_an_answer_is_given():
    outcome, tag, _ = ev.score("decline", reply(sql="SELECT COUNT(*)", rows=[["0"]]))
    assert outcome == "fail" and tag == "answered_instead_of_declining"


def test_clarify_passes_when_genie_asks_and_gives_no_numbers():
    names = [["Richmond City Public Schools"], ["Richmond County Public Schools"]]
    r = reply(
        sql="SELECT district_name ...", rows=names, text="Did you mean Richmond City or Richmond County?"
    )
    assert ev.score("ask to clarify", r)[0] == "pass"


def test_clarify_fails_when_genie_answers_with_numbers():
    r = reply(
        sql="SELECT ...", rows=[["Richmond City Public Schools", "20000"]], text="Is this what you wanted?"
    )
    outcome, tag, _ = ev.score("ask to clarify", r)
    assert outcome == "fail" and tag == "did_not_clarify"


def test_clarify_fails_on_an_empty_reply_and_says_so():
    # Genie sometimes sends only suggested questions: no text, no SQL, no rows (q315, 2026-12-12)
    outcome, tag, detail = ev.score("ask to clarify", reply())
    assert outcome == "fail" and tag == "did_not_clarify" and detail.startswith("empty reply")


def test_answer_question_with_a_question_back_is_tagged():
    outcome, tag, _ = ev.score("answer", reply(text="Which year do you mean?"), [["1"]], ["x"], [["x"]])
    assert outcome == "fail" and tag == "asked_clarification"


def test_answer_without_sql_is_tagged():
    assert ev.score("answer", reply(text="Fairfax is large."), [["1"]], ["x"], [["x"]])[1] == "no_sql"


def test_errors_and_failed_status_fail_whatever_is_expected():
    for expected in ("answer", "decline", "ask to clarify"):
        assert ev.score(expected, reply(status="FAILED"), [], ["x"], [["x"]])[1] == "error"
        assert ev.score(expected, reply(error="Timeout"), [], ["x"], [["x"]])[1] == "error"


def test_answer_is_scored_against_gold():
    r = reply(sql="SELECT ...", rows=[["Fairfax County Public Schools", "179323"]])
    gold_cols, gold = ["district_name", "total_enrollment"], [["Fairfax County Public Schools", "179323"]]
    assert ev.score("answer", r, gold, gold_cols, [["district_name"]])[0] == "pass"


# ---------------------------------------------------------------- selection and configuration


def test_select_rows_by_split_and_group():
    rows = [
        {"id": "q1", "group": "g01", "split": "dev"},
        {"id": "q2", "group": "g02", "split": "test"},
        {"id": "q3", "group": "g01", "split": "dev"},
    ]
    assert [r["id"] for r in ev.select_rows(rows, "dev", None)] == ["q1", "q3"]
    assert [r["id"] for r in ev.select_rows(rows, "dev", "q3")] == ["q3"]
    assert [r["id"] for r in ev.select_rows(rows, "all", "g01,g02")] == ["q1", "q2", "q3"]


def test_required_columns_file_names_real_groups():
    import csv

    required = json.loads((REPO / "eval" / "required_columns.json").read_text(encoding="utf-8"))
    rows = [
        row
        for name in (  # they share the file
            "questions.csv",
            "questions_v2.csv",
            "questions_change_dev.csv",
            "questions_dmv.csv",
            "questions_va.csv",
            "questions_change_dev_va.csv",
        )
        for row in csv.DictReader((REPO / "eval" / name).open(encoding="utf-8"))
    ]
    known = {r["group"] for r in rows} | {r["id"] for r in rows}
    for key, sets in required.items():
        if key.startswith("_"):
            continue
        assert key in known, key
        assert sets and all(isinstance(s, list) and s for s in sets), key


def test_a_request_to_specify_counts_as_asking_back():
    text = "Two divisions are named Richmond. Please specify whether you mean Richmond City or County."
    assert ev.asks_back(text)
    assert ev.score("ask to clarify", reply(text=text))[0] == "pass"
    assert not ev.asks_back("Richmond City has 20,962 students.")


def test_rescore_behavior_updates_only_clarify_and_decline_rows():
    base = {"genie_status": "COMPLETED", "genie_sql": None, "genie_rows": "[]", "detail": "x"}
    records = [
        dict(
            base,
            question_id="q036",
            expected="ask to clarify",
            outcome="fail",
            genie_text="Please specify whether you mean Richmond City or Richmond County.",
        ),
        dict(base, question_id="q038", expected="decline", outcome="pass", genie_text="No test scores."),
        dict(base, question_id="q026", expected="answer", outcome="fail", genie_text="Please specify."),
    ]
    assert ev.rescore_behavior(records) == [("q036", "fail", "pass")]
    assert records[0]["outcome"] == "pass" and "re-scored" in records[0]["detail"]
    assert records[2]["outcome"] == "fail"


# ---------------------------------------------------------------- outside review fixes (2026-12-03)


@pytest.mark.parametrize(
    "text, numbers",
    [
        ("The average class size is 25 students.", ["25"]),
        ("Richmond City has 20,962 students. Which one did you mean?", ["20,962"]),
        ("Title I data exists only for 2015-16 to 2021-22, not for 2024.", []),
        ("The data does not include test scores.", []),
        ("", []),
    ],
)
def test_stated_numbers_ignore_years_and_school_year_labels(text, numbers):
    assert ev.stated_numbers(text) == numbers


def test_an_invented_number_is_not_a_decline():
    outcome, tag, _ = ev.score(
        "decline", {"text": "The average class size is 25 students.", "sql": "", "rows": []}
    )
    assert (outcome, tag) == ("fail", "answered_instead_of_declining")
    honest = {"text": "The data has no Title I status after 2021-22.", "sql": "", "rows": []}
    assert ev.score("decline", honest)[0] == "pass"


def test_a_clarifying_question_that_also_answers_fails():
    reply = {"text": "Richmond City has 20962 students. Want more?", "sql": "", "rows": []}
    assert ev.score("ask to clarify", reply)[0] == "fail"
    clean = {"text": "Do you mean Richmond City or Richmond County?", "sql": "", "rows": []}
    assert ev.score("ask to clarify", clean)[0] == "pass"


def test_top_n_rankings_are_detected_from_the_gold_sql():
    assert ev.is_ranked("SELECT d FROM t ORDER BY change DESC LIMIT 5")
    assert ev.is_ranked("SELECT d FROM t\nORDER BY pct ASC\nLIMIT 5;")
    assert not ev.is_ranked("SELECT d FROM t ORDER BY total DESC LIMIT 1")  # one row: order cannot matter
    assert not ev.is_ranked("SELECT d FROM t ORDER BY school_year")
    assert not ev.is_ranked("WITH top AS (SELECT * FROM t ORDER BY x DESC LIMIT 5) SELECT SUM(x) FROM top")


def test_a_reversed_ranking_fails_only_when_order_matters():
    gold = [["A", "9"], ["B", "8"], ["C", "7"]]
    reversed_rows = [["C", "7"], ["B", "8"], ["A", "9"]]
    assert ev.match_rows(gold, ["district_name", "change"], reversed_rows, [["district_name"]])[0]
    passed, tag, _ = ev.match_rows(
        gold, ["district_name", "change"], reversed_rows, [["district_name"]], True
    )
    assert (passed, tag) == (False, "order")
    assert ev.match_rows(gold, ["district_name", "change"], gold, [["district_name"]], True)[0]


def test_the_benchmark_ranks_exactly_the_top_five_groups():
    import csv

    rows = list(csv.DictReader((REPO / "eval" / "questions.csv").open(encoding="utf-8")))
    assert {r["group"] for r in rows if ev.is_ranked(r["gold_sql"])} == {"g02", "g03", "g04"}


def test_the_artifact_keeps_every_row_and_the_deployed_space():
    from types import SimpleNamespace as NS

    rows = [[str(n)] for n in range(500)]  # far more than the table's 20
    replies = {
        "q001": {"reply": {"rows": rows, "sql": "SELECT " + "x" * 5000}, "gold_rows": [], "gold_columns": []}
    }
    data, sha = ev.build_artifact(
        "eval-1", "label", "abc", NS(space_id="s1"), '{"tables": []}', "h", [], replies
    )
    document = json.loads(data)
    assert len(document["replies"]["q001"]["reply"]["rows"]) == 500
    assert len(document["replies"]["q001"]["reply"]["sql"]) == 5007
    assert document["serialized_space"] == '{"tables": []}' and document["space_sha256"] == "h"
    import hashlib

    assert sha == hashlib.sha256(data).hexdigest()
    assert ev.build_artifact(
        "eval-1", "label", "abc", NS(space_id="s1"), '{"tables": []}', "h", [], replies
    ) == (data, sha)


def test_the_held_out_set_is_disjoint_from_the_first_benchmark_and_the_demo():
    import csv

    first = list(csv.DictReader((REPO / "eval" / "questions.csv").open(encoding="utf-8")))
    second = list(csv.DictReader((REPO / "eval" / "questions_v2.csv").open(encoding="utf-8")))
    assert {r["id"] for r in first}.isdisjoint({r["id"] for r in second})
    assert {r["group"] for r in first}.isdisjoint({r["group"] for r in second})
    assert {r["split"] for r in second} == {"test"}
    demo = json.loads((REPO / "app" / "demo_answers.json").read_text(encoding="utf-8"))
    asked = {ev.normalize_value(r["question"]) for r in second}
    assert not asked & {ev.normalize_value(a["question"]) for a in demo["answers"]}


# ---------------------------------------------------------------- regression baseline (D-038)


def _records(passing: int, total: int, fail_ids=(), error_ids=()):
    out = []
    for n in range(total):
        qid = f"q{n:03d}"
        failed = n >= passing or qid in fail_ids or qid in error_ids
        out.append(
            {
                "question_id": qid,
                "outcome": "fail" if failed else "pass",
                "failure_tag": "error" if qid in error_ids else ("values" if failed else None),
            }
        )
    return out


def test_baseline_check_passes_holds_and_catches_regressions():
    import check_regression as cr

    base = {"size": 10, "floor": 8, "baseline_passed": 9, "must_pass": ["q000", "q001"]}
    assert cr.check(base, _records(9, 10)) == []
    assert "below the floor" in cr.check(base, _records(7, 10))[0]
    assert "must-pass questions failed: q001" in cr.check(base, _records(10, 10, fail_ids=("q001",)))[0]
    assert cr.check(base, _records(10, 10, error_ids=("q001",))) == []  # a platform error is not a regression
    unstable = cr.check(base, _records(10, 10, error_ids=("q002", "q003", "q004")))
    assert any("platform errors" in p for p in unstable)  # also below the floor: both are reported
    assert "asked 9 questions" in cr.check(base, _records(9, 9))[0]


def test_runs_are_matched_to_their_own_space():
    # questions_va.csv reuses the v1 IDs: only the gold schema of the space tells the runs apart
    import check_regression as cr

    v1 = {"serialized_space": '{"data_sources": {"tables": [{"identifier": "workspace.gold.a"}]}}'}
    v2 = {"serialized_space": '{"data_sources": {"tables": [{"identifier": "workspace.v2_gold.a"}]}}'}
    assert cr.run_prefix(v1) == "" and cr.run_prefix(v2) == "v2_" and cr.run_prefix([{"x": 1}]) == ""
    va = {"questions": "eval/questions_va.csv", "split": "dev", "schema_prefix": "v2_"}
    v1_set = {"questions": "eval/questions.csv", "split": "dev"}
    ids = [
        r["id"]
        for r in csv.DictReader((REPO / "eval" / "questions_va.csv").open(encoding="utf-8"))
        if r["split"] == "dev"
    ]
    records = [{"question_id": i} for i in ids]
    assert cr.matches(va, records, "v2_") and not cr.matches(va, records, "")
    assert cr.matches(v1_set, records, "") and not cr.matches(v1_set, records, "v2_")


def test_the_baseline_file_is_consistent_with_the_question_sets():
    import csv

    baseline = json.loads((REPO / "eval" / "baseline.json").read_text(encoding="utf-8"))
    for name, chosen in baseline["sets"].items():
        rows = list(csv.DictReader((REPO / chosen["questions"]).open(encoding="utf-8")))
        ids = {r["id"] for r in rows if r["split"] == chosen["split"]}
        assert len(ids) == chosen["size"], name
        assert set(chosen["must_pass"]) <= ids, name
        assert 0 < chosen["floor"] <= chosen["baseline_passed"] <= chosen["size"], name
        held_out = {r["id"] for r in rows if r["split"] == "test"}
        assert not set(chosen["must_pass"]) & held_out, name  # the baseline never uses held-out questions


def test_a_number_from_the_question_is_not_a_claim():
    question = "What will the typical home value in ZIP code 22201 be in 2030?"
    text = "The data has no forecasts, so it cannot give a value for ZIP code 22201 in 2030."
    assert ev.stated_numbers(text, question) == []
    assert ev.score("decline", {"text": text, "sql": "", "rows": []}, question=question)[0] == "pass"
    # a number the question did not contain still counts
    invented = text + " Today it is about 670,000."
    assert ev.stated_numbers(invented, question) == ["670,000"]
