"""Unit tests for analysis/area_plots.py. No warehouse: rows and results are built in memory."""

import re

import pytest

import area_correlations as ac
import area_plots as ap

P1 = next(p for p in ac.PAIRS if p.pair_id == "P1")


def result(pair_id="P2", scope="All three states", period="2015-2019", variant="main", **values):
    base = ac.correlate({}, next(p for p in ac.PAIRS if p.pair_id == pair_id), scope, period, variant, 1)
    return {**base, **values}


def test_signed_uses_a_real_minus():
    assert ap.signed(-0.742) == "−0.74" and ap.signed(0.4) == "+0.40" and ap.signed(-0.5, 3) == "−0.500"


def test_axis_labels_name_the_unit():
    assert ap.axis_label("median_household_income", "2015-2019") == "Median household income (2024 dollars)"
    assert ap.axis_label("zillow_home_value", "2020-2024") == "Zillow home value (nominal dollars)"
    assert ap.axis_label("zillow_home_value", "change") == "Change in Zillow home value (% change)"
    assert ap.axis_label("poverty_pct", "change") == "Change in residents in poverty (percentage points)"
    assert set(ap.LABELS) == {c for p in ac.PAIRS for c in (p.x, p.y)}
    assert set(ap.TITLES) == {p.pair_id for p in ac.PAIRS}


def test_result_text_and_words():
    done = result(n=1084, rho=-0.742, ci_low=-0.77, ci_high=-0.71, strength="strong", direction="negative")
    assert ap.result_text(done) == "ρ −0.74 (−0.77 to −0.71), 1,084 ZIP areas"
    assert ap.words(done) == "strong, negative"
    few = result(n=19)
    assert ap.result_text(few) == "too few ZIP areas (19)" and ap.words(few) == "too few ZIP areas"
    unclear = result(rho=0.2, ci_low=-0.1, ci_high=0.4, strength="no clear relationship", direction="none")
    assert ap.words(unclear) == "no clear relationship"


def test_money_labels():
    assert [ap.money(v) for v in (50_000, 200_000, 1_000_000, 2_500_000)] == ["$50K", "$200K", "$1M", "$2.5M"]
    assert [ap.money_change(v) for v in (-200_000, 0, 400_000)] == ["−$200K", "$0", "+$400K"]


def test_sources_name_only_what_the_figure_shows():
    assert "MEPS" in ap.sources({"zillow_home_value", "meps_poverty_pct_avg"})
    race = ap.sources({"black_nh_pct", "students_black_pct"})
    assert "Common Core of Data" in race and "MEPS" not in race
    assert ap.sources({"median_home_value", "zillow_home_value"}) == (
        "Sources: U.S. Census Bureau, ACS 5-year estimates."
    )


def test_results_markdown_has_every_result():
    results = ac.all_results({}, resamples=1)
    results[0] = {
        **results[0],
        "n": 1084,
        "rho": -0.742,
        "ci_low": -0.773,
        "ci_high": -0.708,
        "strength": "strong",
        "direction": "negative",
        "left_out_unreliable": 7,
    }
    table = ap.results_markdown(results)
    rows = [line for line in table.splitlines() if re.match(r"\| P\d", line)]
    assert len(rows) == 150 + 16
    assert rows[0] == (
        "| P1 | Virginia | 2015-2019 | 1,084 | −0.742 | −0.773 to −0.708 | strong, negative | 0 / 7 / 0 / 0 |"
    )
    assert "| P1 | 2015-2019 | 0 |  |  | too few ZIP areas |  |" in table


def test_replace_results_keeps_the_text_around_the_table():
    text = f"# Findings\n\nbefore\n\n{ap.START}\nold\n{ap.END}\n\nafter\n"
    once = ap.replace_results(text, "| new |")
    assert once == f"# Findings\n\nbefore\n\n{ap.START}\n\n| new |\n\n{ap.END}\n\nafter\n"
    assert ap.replace_results(once, "| new |") == once
    with pytest.raises(ValueError):
        ap.replace_results("no markers", "| new |")
    with pytest.raises(ValueError):
        ap.replace_results(f"{ap.END}\n{ap.START}", "| new |")


def test_forest_rows_give_each_pair_a_heading_and_five_scopes():
    layout = ap.forest_rows(["P1", "P5"])
    assert len(layout) == 2 * (1 + len(ac.SCOPES))
    assert [s for p, s, _ in layout if p == "P1"] == [None, *ac.SCOPES]
    ys = [y for _, _, y in layout]
    assert ys == sorted(ys)
    # room under "All three states" for the boundary check, only for the pairs that have one
    p1 = {s: y for p, s, y in layout if p == "P1"}
    p5 = {s: y for p, s, y in layout if p == "P5"}
    assert p1["DMV region"] - p1["All three states"] > p5["DMV region"] - p5["All three states"]


def test_figure_names():
    names = ap.figure_names([p.pair_id for p in ac.PAIRS])
    assert len(names) == 24 and "p1_scatter.png" in names and "intervals_checks_dark.png" in names


def test_parse_results_types_and_orders():
    names = [name for name, _, _ in ac.COLUMNS if name != "computed_at"]

    def raw(pair_id, period, variant, rho):
        values = dict.fromkeys(names, "0")
        values.update(
            pair_id=pair_id,
            scope="Virginia",
            period=period,
            variant=variant,
            rho=rho,
            ci_low=None,
            ci_high=None,
        )
        return [values[name] for name in names]

    parsed = ap.parse_results(
        [
            raw("P2", "2015-2019", "main", "0.5"),
            raw("P1", "change", "boundary_unchanged", None),
            raw("P1", "2015-2019", "main", "-0.25"),
        ]
    )
    assert [(r["pair_id"], r["variant"]) for r in parsed] == [
        ("P1", "main"),
        ("P2", "main"),
        ("P1", "boundary_unchanged"),
    ]
    assert parsed[0]["rho"] == -0.25 and parsed[0]["n"] == 0 and parsed[2]["rho"] is None
    assert "FROM v2_gold.area_correlations" in ap.results_query("v2_")


def test_figures_render(tmp_path):
    rows = {}
    for i in range(30):
        for period, shift in (("2015-2019", 0), ("2020-2024", i % 7)):
            row = {
                "zcta": f"{i:05d}",
                "period": period,
                "state_fips": [51, 24, 11][i % 3],
                "in_dmv_region": i % 2 == 0,
                "boundary_changed": False,
                "students_per_year": 500.0,
                "meps_students_covered_pct": 100.0,
                "zillow_status": "complete",
                "zillow_home_value": 100_000.0 + 20_000 * i + shift,
                "meps_poverty_pct_avg": 40.0 - i + shift,
                **{flag: "reliable" for flag in ac.RELIABILITY.values()},
            }
            rows[(row["zcta"], period)] = row
    results = ac.all_results(rows, resamples=5)
    for name, theme in ap.THEMES.items():
        ap.save(ap.scatter_figure(rows, P1, results, theme), tmp_path / f"p1_{name}.png", theme)
        ap.save(ap.forest_figure(results, ap.CHECK_PAIRS, theme, "Checks"), tmp_path / f"f_{name}.png", theme)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "f_dark.png",
        "f_light.png",
        "p1_dark.png",
        "p1_light.png",
    ]
    assert all(p.stat().st_size > 10_000 for p in tmp_path.iterdir())
