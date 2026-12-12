"""Figures and the table of every result for docs/findings.md (docs/analysis_plan_v2.md, D-045).

Reads gold.area_profile and gold.area_correlations (written by area_correlations.py) and draws, in a light
and a dark version:

- one scatter plot per pair: a panel per period, each dot a ZIP area, colored and shaped by state;
- two interval charts: every correlation with its 95% interval, the findings in one and the check pairs in the
  other, with the boundary sensitivity check beside its main result.

It also writes the table of every result into docs/findings.md, between the RESULTS markers, so that no number
in the findings is copied by hand.

The points are chosen by area_correlations.points(), the same function the correlations use, so a plot shows
exactly the ZIP areas its correlation counts.

Usage:
    python analysis/area_plots.py --schema-prefix v2_
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import (  # noqa: E402
    FixedLocator,
    FuncFormatter,
    MaxNLocator,
    NullFormatter,
    NullLocator,
)

import area_correlations as ac  # noqa: E402

ROOT = ac.ROOT
FIGURES = ROOT / "docs" / "images" / "findings"
FINDINGS = ROOT / "docs" / "findings.md"
START, END = "<!-- RESULTS:START (written by analysis/area_plots.py) -->", "<!-- RESULTS:END -->"
DPI = 150

# Reference palette of the dataviz method: three categorical slots, validated all-pairs in both modes
# (scatter caps at three); text stays in the ink colors, never the series color.
THEMES = {
    "light": {
        "surface": "#ffffff",
        "ink": "#191919",
        "ink2": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "states": ["#257de0", "#f47230", "#00b894"],
    },
    "dark": {
        "surface": "#191919",
        "ink": "#efefef",
        "ink2": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "states": ["#338ced", "#e76624", "#00a888"],
    },
}
# The state is also a marker shape, so it never rests on color alone
STATES = [("Virginia", "o"), ("Maryland", "s"), ("District of Columbia", "^")]

LABELS = {
    "zillow_home_value": "Zillow home value",
    "median_household_income": "Median household income",
    "renter_occupied_pct": "Homes rented",
    "poverty_pct": "Residents in poverty",
    "tract_poverty_pct_avg": "Poverty in the schools' census tracts",
    "median_home_value": "Median home value (Census)",
    "meps_poverty_pct_avg": "Students in poverty (MEPS)",
    "white_nh_pct": "Residents White",
    "black_nh_pct": "Residents Black",
    "hispanic_pct": "Residents Hispanic",
    "asian_nh_pct": "Residents Asian",
    "students_white_pct": "Students White",
    "students_black_pct": "Students Black",
    "students_hispanic_pct": "Students Hispanic",
    "students_asian_pct": "Students Asian",
}
TITLES = {
    "P1": "Zillow home values and students in poverty",
    "P2": "Household income and students in poverty",
    "P3": "Renting and students in poverty",
    "P4": "Residents in poverty and students in poverty (check)",
    "P5": "Poverty around the schools and students in poverty (check)",
    "P6": "Census and Zillow home values (check)",
    "P7": "White residents and White students",
    "P8": "Black residents and Black students",
    "P9": "Hispanic residents and Hispanic students",
    "P10": "Asian residents and Asian students",
}
REAL_DOLLARS = {"median_household_income", "median_home_value"}
DOLLARS = REAL_DOLLARS | ac.NOMINAL
FINDING_PAIRS = [p.pair_id for p in ac.PAIRS if p.role == "finding"]
CHECK_PAIRS = [p.pair_id for p in ac.PAIRS if p.role == "check"]

MINUS = "−"
ZILLOW_CREDIT = "Home values: Zillow Home Value Index (ZHVI), Zillow Research."


def sources(columns: set[str]) -> str:
    """The sources line for the columns a figure shows (Zillow is credited on its own line)."""
    names = ["U.S. Census Bureau, ACS 5-year estimates"]
    school = columns & ({"meps_poverty_pct_avg", "tract_poverty_pct_avg"} | ac.STUDENT_SHARES)
    if school:
        meps = " and Model Estimates of Poverty in Schools (MEPS)" if "meps_poverty_pct_avg" in school else ""
        names.append(f"NCES Common Core of Data{meps}, via the Urban Institute Education Data Portal")
    return "Sources: " + "; ".join(names) + "."


MEPS_NOTE = "MEPS ends with 2022-23, so 2020-2024 school poverty covers 2020-21 to 2022-23."


# ---------------------------------------------------------------- words and numbers


def signed(value: float, digits: int = 2) -> str:
    """A number with a real minus sign, e.g. -0.74 as '−0.74'."""
    text = f"{value:+.{digits}f}"
    return text.replace("-", MINUS) if value < 0 else text


def unit(column: str, period: str) -> str:
    if period == ac.CHANGE:
        if column in ac.NOMINAL:
            return "% change"
        return "2024 dollars" if column in REAL_DOLLARS else "percentage points"
    if column in ac.NOMINAL:
        return "nominal dollars"
    return "2024 dollars" if column in REAL_DOLLARS else "%"


def axis_label(column: str, period: str) -> str:
    name = LABELS[column]
    if period == ac.CHANGE:
        name = f"Change in {name if name.startswith('Zillow') else name[0].lower() + name[1:]}"
    return f"{name} ({unit(column, period)})"


def result_text(result: dict) -> str:
    """'rho -0.74 (-0.77 to -0.71), 1,084 ZIP areas', or the count when there are too few."""
    if result["rho"] is None:
        return f"too few ZIP areas ({result['n']})"
    return (
        f"ρ {signed(result['rho'])} ({signed(result['ci_low'])} to {signed(result['ci_high'])}), "
        f"{result['n']:,} ZIP areas"
    )


def words(result: dict) -> str:
    if result["direction"] in (None, "none"):
        return result["strength"]
    return f"{result['strength']}, {result['direction']}"


def money(value: float, _position=None) -> str:
    if value >= 1_000_000:
        return f"${value / 1_000_000:g}M"
    return f"${value / 1_000:g}K"


def money_change(value: float, _position=None) -> str:
    """A signed dollar change for an axis: '−$200K', '$0', '+$400K'."""
    if value == 0:
        return "$0"
    return ("+" if value > 0 else MINUS) + money(abs(value))


def find(results: list[dict], pair_id: str, scope: str, period: str, variant: str = "main") -> dict | None:
    for result in results:
        key = (result["pair_id"], result["scope"], result["period"], result["variant"])
        if key == (pair_id, scope, period, variant):
            return result
    return None


# ---------------------------------------------------------------- the table in findings.md


def results_markdown(results: list[dict]) -> str:
    def interval(r):
        return "" if r["rho"] is None else f"{signed(r['ci_low'], 3)} to {signed(r['ci_high'], 3)}"

    def rho(r):
        return "" if r["rho"] is None else signed(r["rho"], 3)

    def left_out(r):
        return " / ".join(str(r[f"left_out_{reason}"]) for reason in ac.REASONS)

    lines = [
        "| Pair | Scope | Period | ZIP areas | ρ | 95% interval | Words | Left out: missing / "
        "unreliable / Zillow months / school students |",
        "|---|---|---|---:|---:|---|---|---|",
    ]
    for r in (r for r in results if r["variant"] == "main"):
        lines.append(
            f"| {r['pair_id']} | {r['scope']} | {r['period']} | {r['n']:,} | {rho(r)} | {interval(r)} | "
            f"{words(r)} | {left_out(r)} |"
        )
    lines += [
        "",
        "Boundary sensitivity check: all three states, leaving out ZIP areas whose boundary changed in 2020.",
        "",
        "| Pair | Period | ZIP areas | ρ | 95% interval | Words | Main ρ |",
        "|---|---|---:|---:|---|---|---:|",
    ]
    for r in (r for r in results if r["variant"] == "boundary_unchanged"):
        main = find(results, r["pair_id"], r["scope"], r["period"])
        lines.append(
            f"| {r['pair_id']} | {r['period']} | {r['n']:,} | {rho(r)} | {interval(r)} | {words(r)} | "
            f"{rho(main) if main else ''} |"
        )
    return "\n".join(lines)


def replace_results(text: str, table: str) -> str:
    """Put the table between the markers of findings.md; the text around it is left as written."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError("findings.md needs exactly one RESULTS:START and one RESULTS:END marker, in order")
    head, rest = text.split(START)
    _, tail = rest.split(END)
    return f"{head}{START}\n\n{table}\n\n{END}{tail}"


# ---------------------------------------------------------------- drawing


def use_font() -> None:
    names = {f.name for f in font_manager.fontManager.ttflist}
    family = [name for name in ("Segoe UI", "Helvetica Neue", "Arial") if name in names] + ["DejaVu Sans"]
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": family, "axes.unicode_minus": True})


def style_axis(ax, theme: dict) -> None:
    ax.set_facecolor(theme["surface"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(theme["axis"])
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=theme["ink2"], labelsize=8, length=3, width=0.8)
    ax.grid(True, color=theme["grid"], linewidth=0.6, linestyle="-")
    ax.set_axisbelow(True)


def dollar_axis(axis, values: list[float]) -> None:
    """A log scale for dollar levels (home values are skewed), labelled $50K, $1M."""
    low, high = min(values), max(values)
    ticks = [m * 10**e for e in range(3, 8) for m in (1, 2, 5) if low * 0.8 <= m * 10**e <= high * 1.25]
    axis.set_major_locator(FixedLocator(ticks))
    axis.set_major_formatter(FuncFormatter(money))
    axis.set_minor_locator(NullLocator())
    axis.set_minor_formatter(NullFormatter())


def figure_text(fig, theme: dict, title: str, subtitle: str, notes: list[str]) -> None:
    fig.text(0.012, 0.985, title, ha="left", va="top", fontsize=12.5, weight="bold", color=theme["ink"])
    fig.text(
        0.012,
        0.985 - 0.32 / fig.get_figheight(),
        subtitle,
        ha="left",
        va="top",
        fontsize=9,
        color=theme["ink2"],
    )
    for i, note in enumerate(reversed(notes)):
        fig.text(
            0.012,
            (0.1 + 0.17 * i) / fig.get_figheight(),
            note,
            ha="left",
            va="bottom",
            fontsize=7.5,
            color=theme["ink2"],
        )


def scatter_figure(rows: dict, pair: ac.Pair, results: list[dict], theme: dict):
    fig, axes = plt.subplots(1, 3, figsize=(11, 5.0), dpi=DPI)
    fig.patch.set_facecolor(theme["surface"])
    fig.subplots_adjust(left=0.065, right=0.97, top=1 - 1.45 / 5.0, bottom=1.42 / 5.0, wspace=0.34)
    for ax, period in zip(axes, ac.PERIODS, strict=True):
        style_axis(ax, theme)
        xs_all, ys_all = [], []
        for (scope, marker), color in zip(STATES, theme["states"], strict=True):
            xs, ys, _ = ac.points(rows, pair, scope, period)
            xs_all += xs
            ys_all += ys
            ax.scatter(
                xs,
                ys,
                s=15,
                marker=marker,
                color=color,
                edgecolors=theme["surface"],
                linewidths=0.6,
                zorder=3,
            )
        if period == ac.CHANGE:
            ax.axhline(0, color=theme["axis"], linewidth=0.8, zorder=2)
            ax.axvline(0, color=theme["axis"], linewidth=0.8, zorder=2)
        for column, values, axis in ((pair.x, xs_all, ax.xaxis), (pair.y, ys_all, ax.yaxis)):
            if column in DOLLARS and period != ac.CHANGE and values:
                (ax.set_xscale if axis is ax.xaxis else ax.set_yscale)("log")
                dollar_axis(axis, values)
            elif column in REAL_DOLLARS and period == ac.CHANGE:
                axis.set_major_locator(MaxNLocator(nbins=4))
                axis.set_major_formatter(FuncFormatter(money_change))
        ax.set_xlabel(axis_label(pair.x, period), fontsize=8.5, color=theme["ink2"])
        ax.set_ylabel(axis_label(pair.y, period), fontsize=8.5, color=theme["ink2"])
        heading = "Change, 2015-2019 to 2020-2024" if period == ac.CHANGE else period
        result = find(results, pair.pair_id, "All three states", period)
        ax.text(0, 1.13, heading, transform=ax.transAxes, fontsize=10, weight="bold", color=theme["ink"])
        ax.text(
            0,
            1.04,
            result_text(result) if result else "",
            transform=ax.transAxes,
            fontsize=8.5,
            color=theme["ink"],
        )
    handles = [
        Line2D(
            [],
            [],
            marker=marker,
            linestyle="",
            markersize=6,
            color=color,
            markeredgecolor=theme["surface"],
            label=scope,
        )
        for (scope, marker), color in zip(STATES, theme["states"], strict=True)
    ]
    legend = fig.legend(
        handles=handles,
        loc="upper right",
        bbox_to_anchor=(0.99, 0.995),
        ncol=3,
        frameon=False,
        fontsize=8.5,
        handletextpad=0.3,
        columnspacing=1.2,
    )
    for text in legend.get_texts():
        text.set_color(theme["ink"])
    notes = [
        "Each dot is a ZIP area (2020 boundaries) whose values pass the plan's rules; ρ is Spearman's rank "
        "correlation over all three states, with its 95% bootstrap interval. Description, not cause: ZIP "
        "areas are not attendance zones.",
    ]
    if "meps_poverty_pct_avg" in (pair.x, pair.y):
        notes.append(MEPS_NOTE)
    notes.append(sources({pair.x, pair.y}))
    if "zillow_home_value" in (pair.x, pair.y):
        notes.append(ZILLOW_CREDIT)
    figure_text(
        fig,
        theme,
        f"{pair.pair_id}. {TITLES[pair.pair_id]}",
        "ZIP areas in Virginia, Maryland and DC, two five-year periods and the change between them",
        notes,
    )
    return fig


def forest_rows(pair_ids: list[str]) -> list[tuple[str, str | None, float]]:
    """(pair_id, scope or None for the pair's heading, y position), top to bottom."""
    rows, y = [], 0.0
    for pair_id in pair_ids:
        rows.append((pair_id, None, y))
        y += 1
        for scope in ac.SCOPES:
            rows.append((pair_id, scope, y))
            y += 1.35 if scope == ac.BOUNDARY_SCOPE and pair_id in ac.BOUNDARY_PAIRS else 1
        y += 0.5
    return rows


def forest_figure(results: list[dict], pair_ids: list[str], theme: dict, title: str):
    layout = forest_rows(pair_ids)
    bottom_y = layout[-1][2] + 0.6
    height = 2.0 + 0.19 * bottom_y
    fig, axes = plt.subplots(1, 3, figsize=(10, height), dpi=DPI, sharey=True)
    fig.patch.set_facecolor(theme["surface"])
    fig.subplots_adjust(left=0.24, right=0.985, top=1 - 0.95 / height, bottom=1.02 / height, wspace=0.1)
    for ax, period in zip(axes, ac.PERIODS, strict=True):
        style_axis(ax, theme)
        ax.grid(False)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        for x in (-0.5, 0.5):
            ax.axvline(x, color=theme["grid"], linewidth=0.6, zorder=1)
        ax.axvline(0, color=theme["axis"], linewidth=0.9, zorder=1)
        ax.set_xlim(-1.05, 1.05)
        ax.set_xticks([-1, -0.5, 0, 0.5, 1])
        ax.xaxis.set_major_formatter(
            FuncFormatter(lambda v, _p: "0" if v == 0 else signed(v, 1).replace(".0", ""))
        )
        heading = "Change" if period == ac.CHANGE else period
        ax.set_title(heading, loc="left", fontsize=10, weight="bold", color=theme["ink"])
        for pair_id, scope, y in layout:
            if scope is None:
                continue
            main = find(results, pair_id, scope, period)
            draw_interval(ax, main, y, theme, boundary=False)
            other = find(results, pair_id, scope, period, "boundary_unchanged")
            if other:
                draw_interval(ax, other, y + 0.38, theme, boundary=True)
    ax = axes[0]
    ax.set_ylim(bottom_y, -0.6)
    scope_rows = [(s, y) for _, s, y in layout if s is not None]
    ax.set_yticks([y for _, y in scope_rows])
    ax.set_yticklabels([s for s, _ in scope_rows], fontsize=8, color=theme["ink2"])
    # each pair's name on its own row, from the figure's left edge, over the first panel's empty row
    left = (0.012 - ax.get_position().x0) / ax.get_position().width
    for pair_id, scope, y in layout:
        if scope is None:
            ax.text(
                left,
                y,
                f"{pair_id}. {TITLES[pair_id]}",
                transform=ax.get_yaxis_transform(),
                va="center",
                fontsize=8.5,
                weight="bold",
                color=theme["ink"],
                clip_on=False,
                zorder=5,
                bbox={"facecolor": theme["surface"], "edgecolor": "none", "pad": 1.5},
            )
    handles = [
        Line2D(
            [],
            [],
            marker="o",
            color=theme["ink"],
            markeredgecolor=theme["surface"],
            markersize=6,
            linewidth=1.5,
            label="Main result, with 95% interval",
        ),
        Line2D(
            [],
            [],
            marker="D",
            color=theme["ink2"],
            markerfacecolor=theme["surface"],
            markersize=5,
            linewidth=1,
            label="All three states, without ZIP areas whose boundary changed",
        ),
    ]
    legend = fig.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.012, 1 - 0.38 / height),
        ncol=2,
        frameon=False,
        fontsize=8.5,
        handletextpad=0.4,
        columnspacing=1.6,
    )
    for text in legend.get_texts():
        text.set_color(theme["ink"])
    notes = [
        "ρ: Spearman's rank correlation across ZIP areas; interval: 2,000 bootstrap resamples. An interval "
        'that crosses 0 is "no clear relationship". Under 20 ZIP areas: no result. Description, not cause.',
        sources({c for p in ac.PAIRS if p.pair_id in pair_ids for c in (p.x, p.y)}),
        ZILLOW_CREDIT,
    ]
    fig.text(
        0.012, 1 - 0.12 / height, title, ha="left", va="top", fontsize=12.5, weight="bold", color=theme["ink"]
    )
    for i, note in enumerate(reversed(notes)):
        fig.text(
            0.012, (0.1 + 0.17 * i) / height, note, ha="left", va="bottom", fontsize=7.5, color=theme["ink2"]
        )
    return fig


def draw_interval(ax, result: dict | None, y: float, theme: dict, boundary: bool) -> None:
    if result is None:
        return
    if result["rho"] is None:
        ax.text(0.04, y, f"too few ZIP areas ({result['n']})", va="center", fontsize=7.5, color=theme["ink2"])
        return
    color = theme["ink2"] if boundary else theme["ink"]
    ax.hlines(y, result["ci_low"], result["ci_high"], color=color, linewidth=1 if boundary else 1.5, zorder=2)
    if boundary:
        ax.scatter(
            [result["rho"]],
            [y],
            s=14,
            marker="D",
            facecolors=theme["surface"],
            edgecolors=color,
            linewidths=1,
            zorder=3,
        )
    else:
        ax.scatter(
            [result["rho"]],
            [y],
            s=20,
            marker="o",
            color=color,
            edgecolors=theme["surface"],
            linewidths=0.8,
            zorder=3,
        )


def figure_names(pair_ids: list[str]) -> list[str]:
    """The files main() writes, light then dark."""
    stems = [f"{p.lower()}_scatter" for p in pair_ids] + ["intervals_findings", "intervals_checks"]
    return [f"{stem}{'' if theme == 'light' else '_dark'}.png" for stem in stems for theme in THEMES]


def save(fig, path: pathlib.Path, theme: dict) -> None:
    fig.savefig(path, dpi=DPI, facecolor=theme["surface"])
    plt.close(fig)


# ---------------------------------------------------------------- reading and main

RESULT_NUMBERS = {"n", "resamples", "seed", *(f"left_out_{reason}" for reason in ac.REASONS)}
RESULT_FLOATS = {"rho", "ci_low", "ci_high"}


def results_query(prefix: str) -> str:
    names = [name for name, _, _ in ac.COLUMNS if name != "computed_at"]
    return f"SELECT {', '.join(names)} FROM {prefix}gold.area_correlations"


def parse_results(raw: list[list]) -> list[dict]:
    names = [name for name, _, _ in ac.COLUMNS if name != "computed_at"]
    out = []
    for values in raw:
        row = dict(zip(names, values, strict=True))
        for name in RESULT_NUMBERS:
            row[name] = int(row[name])
        for name in RESULT_FLOATS:
            row[name] = None if row[name] is None else float(row[name])
        out.append(row)
    order = {
        (p.pair_id, s, t): i
        for i, (p, s, t) in enumerate((p, s, t) for p in ac.PAIRS for s in ac.SCOPES for t in ac.PERIODS)
    }
    return sorted(out, key=lambda r: (r["variant"] != "main", order[(r["pair_id"], r["scope"], r["period"])]))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Draw the findings figures and write the results table.")
    parser.add_argument("--catalog", type=ac.run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None)
    parser.add_argument("--schema-prefix", type=ac.run_sql.schema_prefix, default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from databricks.sdk import WorkspaceClient  # imported here so tests need no SDK

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or ac.run_sql.find_warehouse(client)
    rows = ac.parse(
        ac.run_sql.query_rows(client, warehouse_id, args.catalog, ac.read_query(args.schema_prefix))
    )
    results = parse_results(
        ac.run_sql.query_rows(client, warehouse_id, args.catalog, results_query(args.schema_prefix))
    )
    if len(results) != len(ac.all_results({}, resamples=1)):
        print(
            f"gold.area_correlations has {len(results)} rows; run area_correlations.py first", file=sys.stderr
        )
        return 1
    use_font()
    FIGURES.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        suffix = "" if name == "light" else "_dark"
        for pair in ac.PAIRS:
            save(
                scatter_figure(rows, pair, results, theme),
                FIGURES / f"{pair.pair_id.lower()}_scatter{suffix}.png",
                theme,
            )
        save(
            forest_figure(results, FINDING_PAIRS, theme, "Neighborhoods and their schools: every finding"),
            FIGURES / f"intervals_findings{suffix}.png",
            theme,
        )
        save(
            forest_figure(results, CHECK_PAIRS, theme, "Check pairs: do the data agree with themselves?"),
            FIGURES / f"intervals_checks{suffix}.png",
            theme,
        )
    print(f"wrote {len(figure_names([p.pair_id for p in ac.PAIRS]))} figures to {FIGURES}")
    if FINDINGS.exists():
        text = FINDINGS.read_text(encoding="utf-8")
        FINDINGS.write_text(replace_results(text, results_markdown(results)), encoding="utf-8", newline="\n")
        print(f"wrote the results table into {FINDINGS}")
    else:
        print(f"{FINDINGS} does not exist; table not written")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
