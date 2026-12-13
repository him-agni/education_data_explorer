"""Numbers in Genie's reply text that its result table does not back (v2 Phase 8, part C)."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))

import claims  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
COLS = ["state_name", "school_year_label", "total_enrollment"]
ROWS = [["District of Columbia", "2024-25", "93638"], ["Maryland", "2024-25", "891525"]]


def test_numbers_found_in_the_table_are_backed():
    text = "Maryland had **891,525** students in 2024-25 and DC had 93,638."
    assert claims.unbacked_numbers(text, "", COLS, ROWS) == []


def test_a_number_not_in_the_table_is_reported_as_written():
    text = "Maryland had 891,525 students and DC had 95,100."
    assert claims.unbacked_numbers(text, "", COLS, ROWS) == ["95,100"]


def test_rounding_money_and_percent_signs_match_the_cell():
    cols = ["period", "median_home_value", "meps_poverty_pct"]
    rows = [["2015-2019", "882047.0", "14.214"], ["2020-2024", "781600.0", "3.25"]]
    text = "The value was $882,047, then $781,600. Poverty was 14.21% and 3.3%, or about 14%."
    assert claims.unbacked_numbers(text, "", cols, rows) == []


def test_a_number_rounded_wrongly_is_reported():
    cols = ["district_name", "students_per_teacher"]
    rows = [["Fairfax", "13.14"], ["Arlington", "12.0"]]
    assert claims.unbacked_numbers("Fairfax had 13.2 students per teacher.", "", cols, rows) == ["13.2"]


def test_years_labels_and_numbers_from_the_question_are_not_claims():
    question = "What was the median gross rent in ZIP code 20001 in each period?"
    cols = ["period", "median_gross_rent"]
    rows = [["2015-2019", "2568.0"], ["2020-2024", "2499.0"]]
    text = "In ZIP code 20001 the rent was $2,568 in 2015-2019 and $2,499 in 2020-2024 (school year 2024-25)."
    assert claims.unbacked_numbers(text, question, cols, rows) == []


def test_row_counts_and_differences_within_a_column_are_backed():
    cols = ["school_year_label", "total_enrollment"]
    rows = [["2015-16", "128922"], ["2024-25", "132123"]]
    text = "Across the 2 years shown, enrollment rose by 3,201 students, from 128,922 to 132,123."
    assert claims.unbacked_numbers(text, "", cols, rows) == []


def test_no_table_means_nothing_to_check():
    assert claims.unbacked_numbers("There are 57 ZIP areas.", "", [], []) == []
    assert claims.unbacked_numbers("", "", COLS, ROWS) == []


def test_a_percent_stored_as_a_fraction_is_backed():
    cols = ["race", "share"]
    rows = [["Asian", "0.1421"], ["Black", "0.2"]]
    assert claims.unbacked_numbers("Asian students were 14.21% of the total.", "", cols, rows) == []


def test_note_names_the_numbers_and_points_to_the_table():
    assert claims.note([]) is None
    note = claims.note(["95,100", "12"])
    assert "95,100" in note and "12" in note and "table" in note


def test_every_recorded_demo_answer_is_backed_by_its_table():
    """The 24 demo answers were checked against gold by hand; the check must not flag any of them."""
    recording = json.loads((REPO / "app" / "demo_answers.json").read_text(encoding="utf-8"))
    flagged = {
        a["question"]: claims.unbacked_numbers(a["text"], a["question"], a["columns"], a["rows"])
        for a in recording["answers"]
        if a["kind"] == "answer"
    }
    assert {q: n for q, n in flagged.items() if n} == {}


def test_a_loss_stated_without_its_minus_sign_is_backed():
    cols = ["district_name", "change"]
    rows = [["Baltimore City", "-6859"], ["Calvert", "-1168"]]
    text = "Baltimore City lost 6,859 students (-8.2% is not shown)."
    assert claims.unbacked_numbers(text, "", cols, rows) == ["8.2"]


def test_a_hedged_round_number_is_backed_at_its_own_precision():
    cols = ["school_year_label", "total_enrollment"]
    rows = [["2015-16", "1283548"], ["2024-25", "1257315"]]
    assert claims.unbacked_numbers("It fell by about 26,000 students.", "", cols, rows) == []
    assert claims.unbacked_numbers("It fell by 26,000 students.", "", cols, rows) == ["26,000"]


def test_a_wrong_difference_is_reported():
    """Found in a stored evaluation reply: "declined by 334 students, from 7,319 to 7,285" (it is 34)."""
    cols = ["school_year_label", "kindergarten_enrollment"]
    rows = [["2015-16", "7319"], ["2016-17", "7573"], ["2024-25", "7285"]]
    text = "Kindergartners declined by **334** students, from 7,319 in 2015-16 to 7,285 in 2024-25."
    assert claims.unbacked_numbers(text, "", cols, rows) == ["334"]


def test_ratios_age_ranges_and_offers_are_not_reported():
    """False alarms found in the stored evaluation replies (v2 Phase 8)."""
    cols = ["state_name", "total_enrollment"]
    rows = [["District of Columbia", "93638"], ["Maryland", "891525"], ["Virginia", "1257315"]]
    text = "Virginia has more than 13 times DC's students. Would you like to see the top 10 districts?"
    assert claims.unbacked_numbers(text, "", cols, rows) == []
    saipe = "The rate was **24.8%**, for children aged 5 to 17 (ages 5-17) living in the district's area."
    assert claims.unbacked_numbers(saipe, "", ["district", "pct"], [["Baltimore City", "24.8"]]) == []


def test_wrong_numbers_found_in_stored_replies_are_reported():
    """Three replies whose tables were right but whose text was not (evaluation runs 2026-12-12 and 13)."""
    cols = ["school_year_label", "total_enrollment"]
    virginia = [["2015-16", "1283548"], ["2021-22", "1244624"], ["2024-25", "1257315"]]
    text = "Enrollment ranged from **1,243,624** to 1,283,548, a decrease of **72,233** from 2015-16."
    assert claims.unbacked_numbers(text, "", cols, virginia) == ["1,243,624", "72,233"]
    baltimore = [["2015-16", "83666"], ["2023-24", "75811"], ["2024-25", "76807"]]
    text = "Over the period, the district saw a total decrease of **7,859** students."
    assert claims.unbacked_numbers(text, "", cols, baltimore) == ["7,859"]


def test_an_answer_entry_gets_a_note_unless_its_table_was_cut_short():
    entry = {
        "kind": "answer",
        "question": "How many students?",
        "text": "There were 95,100 students.",
        "columns": ["total_enrollment"],
        "rows": [["93638"]],
    }
    assert "95,100" in claims.entry_note(entry)
    assert claims.entry_note(entry | {"truncated": True}) is None  # Genie saw rows the app did not get
    assert claims.entry_note(entry | {"row_total": 5000}) is None
    assert claims.entry_note(entry | {"kind": "clarify"}) is None
    assert claims.entry_note(entry | {"text": "There were 93,638 students."}) is None
