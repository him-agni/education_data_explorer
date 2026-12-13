"""Unit tests for scripts/genie_space.py (parsing, leak check, payload). No workspace needed."""

import csv
import json
import pathlib

import pytest

import genie_space as gs

REPO = pathlib.Path(__file__).resolve().parents[1]

EXAMPLES = """-- header comment, ignored
-- question: How many students in Henrico?
SELECT total_enrollment FROM gold.district_year_enrollment WHERE district_name LIKE '%Henrico%';

-- question: Latest statewide total?
-- an explanatory comment inside the example is dropped
SELECT total_enrollment
FROM gold.state_year_enrollment;
"""


def test_parse_examples_pairs_questions_with_sql():
    pairs = gs.parse_examples(EXAMPLES)
    assert [q for q, _ in pairs] == ["How many students in Henrico?", "Latest statewide total?"]
    assert pairs[1][1] == "SELECT total_enrollment\nFROM gold.state_year_enrollment"


def test_example_without_sql_is_refused():
    with pytest.raises(gs.SpaceError):
        gs.parse_examples("-- question: Empty?\n\n-- question: Next?\nSELECT 1;")


def test_normalize_ignores_case_spacing_and_punctuation():
    assert gs.normalize("How many  students, in Richmond?") == gs.normalize("how many students in richmond")


BENCHMARK = [
    {"id": "q001", "group": "g01", "question": "How many students are in Richmond?", "gold_sql": "SELECT 1"},
    {"id": "q002", "group": "o01", "question": "What are SOL scores?", "gold_sql": ""},
]


def test_leak_check_catches_repeated_questions_and_sql():
    problems = gs.leak_problems(
        examples=[("how many students are in richmond", "SELECT 2"), ("Other?", "select  1")],
        samples=["What are SOL scores"],
        benchmark=BENCHMARK,
    )
    assert len(problems) == 3
    assert "q001" in problems[0] and "g01" in problems[1] and "q002" in problems[2]


def test_leak_check_passes_new_content():
    assert gs.leak_problems([("Henrico 2020?", "SELECT 3")], ["Arlington pre-K?"], BENCHMARK) == []


def test_qualify_adds_catalog_once():
    sql = "SELECT * FROM gold.a JOIN workspace.gold.b JOIN `gold`.c"
    assert (
        gs.qualify(sql, "workspace") == "SELECT * FROM workspace.gold.a JOIN workspace.gold.b JOIN `gold`.c"
    )


def test_qualify_and_title_with_a_schema_prefix():
    assert gs.qualify("SELECT * FROM gold.a", "workspace", "v2_") == "SELECT * FROM workspace.v2_gold.a"
    space = {"title": "Explorer", "tables": ["gold.a"], "sample_questions": []}
    assert gs.space_title(space) == "Explorer"
    assert gs.space_title(space, "v2_") == "Explorer (v2 build)"
    doc = gs.build_space(
        space, "", [("Ex?", "SELECT 1 FROM gold.a")], "workspace", ["tables", "examples"], "v2_"
    )
    assert doc["data_sources"]["tables"] == [{"identifier": "workspace.v2_gold.a"}]
    assert doc["instructions"]["example_question_sqls"][0]["sql"] == ["SELECT 1 FROM workspace.v2_gold.a"]


def test_build_space_sections():
    space = {"tables": ["gold.b", "gold.a"], "sample_questions": ["Q1?"]}
    examples = [("Ex?", "SELECT * FROM gold.a")]
    baseline = gs.build_space(space, "Rule one.\nRule two.", examples, "workspace", ["tables"])
    assert baseline == {
        "version": 2,
        "data_sources": {"tables": [{"identifier": "workspace.gold.a"}, {"identifier": "workspace.gold.b"}]},
    }
    full = gs.build_space(space, "Rule one.\nRule two.", examples, "workspace", list(gs.SECTIONS))
    assert full["instructions"]["text_instructions"][0]["content"] == ["Rule one.\n", "Rule two."]
    assert full["instructions"]["example_question_sqls"][0]["sql"] == ["SELECT * FROM workspace.gold.a"]
    assert full["config"]["sample_questions"][0]["question"] == ["Q1?"]
    assert len(full["config"]["sample_questions"][0]["id"]) == 32


def test_ids_are_stable_across_builds():
    space = {"tables": ["gold.a"], "sample_questions": ["Q1?", "Q2?"]}
    one = gs.build_space(space, "x", [("E?", "SELECT 1")], "workspace", list(gs.SECTIONS))
    two = gs.build_space(space, "x", [("E?", "SELECT 1")], "workspace", list(gs.SECTIONS))
    assert one == two


def test_unknown_section_is_refused():
    with pytest.raises(gs.SpaceError):
        gs.build_space({"tables": [], "sample_questions": []}, "", [], "workspace", ["tables", "magic"])


def test_repo_space_has_no_benchmark_leaks_and_only_gold_tables():
    space = json.loads((REPO / "genie" / "space.json").read_text(encoding="utf-8"))
    examples = gs.parse_examples((REPO / "genie" / "examples.sql").read_text(encoding="utf-8"))
    benchmark = list(csv.DictReader((REPO / "eval" / "questions.csv").open(encoding="utf-8")))
    assert gs.leak_problems(examples, space["sample_questions"], benchmark) == []
    assert all(t.startswith("gold.") for t in space["tables"])
    assert len(space["tables"]) == 12 and 8 <= len(examples) <= 25
    for _, sql in examples:
        assert "silver." not in sql and "bronze." not in sql


def test_record_space_id_keeps_other_overrides(tmp_path):
    path = tmp_path / "bundle" / "variable-overrides.json"
    gs.record_space_id(path, "space-1")
    assert json.loads(path.read_text(encoding="utf-8")) == {"genie_space_id": "space-1"}
    path.write_text(json.dumps({"alert_email": "a@example.com", "genie_space_id": "old"}), encoding="utf-8")
    gs.record_space_id(path, "space-2")
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "alert_email": "a@example.com",
        "genie_space_id": "space-2",
    }
