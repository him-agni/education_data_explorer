"""Unit tests for analysis/area_correlations.py. No warehouse: rows are built in memory."""

import pathlib
import re

import numpy as np
import pytest

import area_correlations as ac

PLAN = pathlib.Path(__file__).resolve().parent.parent / "docs" / "analysis_plan_v2.md"


def area(zcta, period, **values):
    row = {
        "zcta": zcta,
        "period": period,
        "state_fips": 51,
        "in_dmv_region": False,
        "boundary_changed": False,
        "students_per_year": 500.0,
        "meps_students_covered_pct": 100.0,
        "zillow_status": "complete",
        **{flag: "reliable" for flag in ac.RELIABILITY.values()},
    }
    row.update(values)
    return row


def table(*rows):
    return {(r["zcta"], r["period"]): r for r in rows}


P2 = next(p for p in ac.PAIRS if p.pair_id == "P2")
P1 = next(p for p in ac.PAIRS if p.pair_id == "P1")


def test_the_pairs_are_the_approved_plans():
    """The code must test exactly the pairs written down in advance (D-045)."""
    rows = re.findall(r"^\| (P\d+) \| `(\w+)`[^|]*\| `(\w+)` \|", PLAN.read_text(encoding="utf-8"), re.M)
    assert [(p.pair_id, p.x, p.y) for p in ac.PAIRS] == rows
    assert len(ac.PAIRS) == 10
    assert [p.pair_id for p in ac.PAIRS if p.role == "check"] == ["P4", "P5", "P6"]


def test_plan_constants():
    assert (ac.SEED, ac.RESAMPLES, ac.MIN_ZIP_AREAS) == (20261212, 2000, 20)
    assert len(ac.SCOPES) == 5 and ac.PERIODS == ["2015-2019", "2020-2024", "change"]


def test_average_ranks_share_ties():
    assert ac.average_ranks(np.array([10.0, 30.0, 20.0, 20.0])).tolist() == [1.0, 4.0, 2.5, 2.5]


def test_spearman():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert ac.spearman(x, x**3) == pytest.approx(1.0)
    assert ac.spearman(x, -x) == pytest.approx(-1.0)
    assert np.isnan(ac.spearman(x, np.ones(5)))
    # textbook formula 1 - 6 * sum(d^2) / (n (n^2 - 1)): sum(d^2) = 2 gives 0.9, 4 gives 0.8
    assert ac.spearman(x, np.array([2.0, 1.0, 3.0, 4.0, 5.0])) == pytest.approx(0.9)
    assert ac.spearman(x, np.array([2.0, 1.0, 4.0, 3.0, 5.0])) == pytest.approx(0.8)


def test_bootstrap_is_reproducible_and_brackets_a_strong_relationship():
    rng = np.random.default_rng(1)
    x = rng.normal(size=200)
    y = x + rng.normal(scale=0.3, size=200)
    first = ac.bootstrap_interval(x, y, resamples=300)
    assert first == ac.bootstrap_interval(x, y, resamples=300)
    assert first[0] < ac.spearman(x, y) < first[1] and first[0] > 0.8


def test_describe_uses_the_plans_words():
    assert ac.describe(0.05, 0.01, 0.09) == ("little or no relationship", "positive")
    assert ac.describe(-0.2, -0.3, -0.1) == ("weak", "negative")
    assert ac.describe(0.4, 0.3, 0.5) == ("moderate", "positive")
    assert ac.describe(-0.5, -0.6, -0.4) == ("strong", "negative")
    assert ac.describe(0.4, -0.05, 0.7) == ("no clear relationship", "none")


def test_problem_follows_the_inclusion_rules():
    ok = area("1", "2015-2019", median_household_income=1.0, zillow_home_value=1.0, meps_poverty_pct_avg=5.0)
    assert ac.problem(ok, "median_household_income") is None
    assert ac.problem(ok, "poverty_pct") == "missing"
    assert ac.problem(
        {**ok, "median_household_income_reliability": "unreliable"}, "median_household_income"
    ) == ("unreliable")
    assert (
        ac.problem(
            {**ok, "median_household_income_reliability": "use_with_caution"}, "median_household_income"
        )
        is None
    )
    assert ac.problem({**ok, "zillow_status": "too_few"}, "zillow_home_value") == "zillow_months"
    assert ac.problem({**ok, "zillow_status": "partial"}, "zillow_home_value") is None
    assert ac.problem({**ok, "students_per_year": 99.0}, "meps_poverty_pct_avg") == "school_students"
    assert ac.problem({**ok, "meps_students_covered_pct": 89.9}, "meps_poverty_pct_avg") == "school_students"
    shares = {**ok, "students_black_pct": 10.0, "students_per_year": 50.0}
    assert ac.problem(shares, "students_black_pct") == "school_students"


def test_change_is_a_difference_except_for_zillow():
    assert ac.change("median_household_income", 100.0, 120.0) == 20.0
    assert ac.change("zillow_home_value", 200.0, 250.0) == 25.0
    assert ac.change("zillow_home_value", 0.0, 250.0) is None


def test_points_filter_scope_reliability_and_both_periods():
    rows = table(
        area("a", "2015-2019", median_household_income=1.0, meps_poverty_pct_avg=10.0),
        area("a", "2020-2024", median_household_income=2.0, meps_poverty_pct_avg=8.0),
        area("b", "2015-2019", median_household_income=3.0, meps_poverty_pct_avg=5.0),
        area("b", "2020-2024", median_household_income=None, meps_poverty_pct_avg=5.0),
        area("c", "2015-2019", median_household_income=4.0, meps_poverty_pct_avg=1.0, state_fips=24),
        area(
            "d",
            "2015-2019",
            median_household_income=5.0,
            meps_poverty_pct_avg=1.0,
            median_household_income_reliability="unreliable",
        ),
    )
    xs, ys, left_out = ac.points(rows, P2, "Virginia", "2015-2019")
    assert (xs, ys) == ([1.0, 3.0], [10.0, 5.0]) and left_out == {"unreliable": 1}
    xs, ys, left_out = ac.points(rows, P2, "Virginia", "change")
    assert (xs, ys) == ([1.0], [-2.0]) and left_out == {"missing": 1, "unreliable": 1}
    xs, _, _ = ac.points(rows, P2, "All three states", "2015-2019")
    assert xs == [1.0, 3.0, 4.0]


def test_boundary_variant_leaves_changed_zip_areas_out():
    rows = table(
        area("a", "2015-2019", median_household_income=1.0, meps_poverty_pct_avg=1.0),
        area("b", "2015-2019", median_household_income=2.0, meps_poverty_pct_avg=2.0, boundary_changed=True),
    )
    assert ac.points(rows, P2, "Virginia", "2015-2019", boundary_unchanged_only=True)[0] == [1.0]


def test_too_few_zip_areas_gives_no_correlation():
    rows = table(
        *[
            area(str(i), "2020-2024", median_household_income=float(i), meps_poverty_pct_avg=float(i))
            for i in range(19)
        ]
    )
    result = ac.correlate(rows, P2, "Virginia", "2020-2024", resamples=10)
    assert result["n"] == 19 and result["rho"] is None and result["strength"] == "too few ZIP areas"


def test_correlate_reports_rho_interval_and_words():
    rows = table(
        *[
            area(str(i), "2020-2024", zillow_home_value=float(1000 + i), meps_poverty_pct_avg=float(50 - i))
            for i in range(30)
        ]
    )
    result = ac.correlate(rows, P1, "Virginia", "2020-2024", resamples=50)
    assert result["n"] == 30 and result["rho"] == -1.0
    assert (result["strength"], result["direction"]) == ("strong", "negative")


def test_all_results_cover_the_plan():
    results = ac.all_results({}, resamples=1)
    main = [r for r in results if r["variant"] == "main"]
    sensitivity = [r for r in results if r["variant"] == "boundary_unchanged"]
    assert len(main) == 150 and len(sensitivity) == 16
    assert {r["scope"] for r in sensitivity} == {"All three states"}
    assert {r["period"] for r in sensitivity} == {"2015-2019", "change"}


def test_parse_types_the_warehouse_strings():
    names = ["zcta", "period", "state_fips", "in_dmv_region", "boundary_changed", *ac.NUMBERS, *ac.TEXTS]
    raw = [
        [
            "20001",
            "2020-2024",
            "11",
            "true",
            "false",
            *["1.5"] * len(ac.NUMBERS),
            *["reliable"] * len(ac.TEXTS),
        ]
    ]
    row = ac.parse(raw)[("20001", "2020-2024")]
    assert row["state_fips"] == 11 and row["in_dmv_region"] is True and row["boundary_changed"] is False
    assert row["median_household_income"] == 1.5 and len(row) == len(names)
    assert "FROM v2_gold.area_profile" in ac.read_query("v2_")


def test_create_statement_comments_every_column():
    sql = ac.create_statement("v2_gold.area_correlations")
    assert sql.startswith("CREATE OR REPLACE TABLE v2_gold.area_correlations")
    assert sql.count(" COMMENT ") == len(ac.COLUMNS) and "\nCOMMENT 'Correlations" in sql
    result = ac.correlate({}, P2, "Virginia", "2015-2019", resamples=1)
    assert {name for name, _, _ in ac.COLUMNS} - {"computed_at"} == set(result)
