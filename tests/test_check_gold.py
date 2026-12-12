"""Unit tests for scripts/check_gold.py (pure arithmetic only)."""

import check_gold as cg


def test_percent_gap():
    assert cg.percent_gap(1000, 999) == 0.1
    assert cg.percent_gap(1000, 1000) == 0.0


def test_percent_gap_with_empty_state_total_is_zero():
    assert cg.percent_gap(0, 0) == 0.0


def test_gap_within_limit_is_fine():
    assert cg.gap_problems([(51, 2024, 1257315, 1257250)]) == []


def test_gap_over_limit_is_reported_with_state_and_year():
    problems = cg.gap_problems([(51, 2015, 1283548, 1283451), (51, 2016, 1000000, 990000)])
    assert len(problems) == 1 and problems[0].startswith("51 2016:")


def test_district_total_above_state_total_is_reported():
    # districts are a subset of the state, so a larger sum means a double count
    problems = cg.gap_problems([(51, 2020, 1000, 1005)])
    assert len(problems) == 1


def test_gap_limit_is_per_state():
    # DC's state-run programs hold a larger share than Virginia's, so the same gap passes for DC only (D-041)
    row_gap = 0.15  # percent
    rows = [(fips, 2024, 100000, int(100000 * (1 - row_gap / 100))) for fips in (51, 11)]
    problems = cg.gap_problems(rows)
    assert [p.split()[0] for p in problems] == ["51"]


def test_unknown_state_gets_the_strictest_default():
    assert cg.gap_limit(99) == cg.DEFAULT_GAP_PCT
    assert cg.gap_problems([(99, 2024, 100000, 99900)])  # 0.1% is over the default


def test_every_gold_table_has_a_key():
    assert len(cg.KEYS) == 12
    assert all(cols for cols in cg.KEYS.values())
