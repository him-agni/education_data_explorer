"""Correlations between neighborhoods and their schools, fixed in advance in docs/analysis_plan_v2.md (D-045).

Reads gold.area_profile (one row per 2020 ZIP area and period), and for each pair, scope and period computes
the Spearman rank correlation with a 95% bootstrap interval over ZIP areas. Writes gold.area_correlations, one
row per pair, scope, period and variant ("main", or "boundary_unchanged" for the sensitivity check).

Everything the plan fixes is a constant here: the pairs, the scopes, the periods, which ZIP areas count, the
minimum of 20 ZIP areas, 2,000 resamples, the seed and the words for size. Changing any of them means changing
the plan first, with a dated entry in its "Changes after approval".

No p-values: the interval shows the uncertainty. Correlation is not cause, and ZIP areas are not attendance
zones.

Usage:
    python analysis/area_correlations.py --schema-prefix v2_              # compute and write the table
    python analysis/area_correlations.py --schema-prefix v2_ --dry-run    # compute and print only
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

try:
    ROOT = pathlib.Path(__file__).resolve().parent.parent
except NameError:  # a Databricks spark_python_task may not define __file__
    ROOT = pathlib.Path(sys.argv[0]).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ops_log  # noqa: E402
import run_sql  # noqa: E402

SEED = 20261212
RESAMPLES = 2000
MIN_ZIP_AREAS = 20
EARLY, LATE, CHANGE = "2015-2019", "2020-2024", "change"
PERIODS = [EARLY, LATE, CHANGE]
OK_RELIABILITY = {"reliable", "use_with_caution"}
OK_ZILLOW = {"complete", "partial"}
MIN_STUDENTS = 100
MIN_MEPS_COVERED_PCT = 90.0

# ACS values and the column holding their reliability flag (D-044)
RELIABILITY = {
    "median_household_income": "median_household_income_reliability",
    "median_home_value": "median_home_value_reliability",
    "renter_occupied_pct": "renter_occupied_reliability",
    "poverty_pct": "poverty_reliability",
    "white_nh_pct": "white_nh_reliability",
    "black_nh_pct": "black_nh_reliability",
    "hispanic_pct": "hispanic_reliability",
    "asian_nh_pct": "asian_nh_reliability",
}
STUDENT_SHARES = {"students_white_pct", "students_black_pct", "students_hispanic_pct", "students_asian_pct"}
NOMINAL = {"zillow_home_value"}  # its change is a percent change, not a difference


@dataclass(frozen=True)
class Pair:
    pair_id: str
    x: str
    y: str
    role: str  # finding or check


PAIRS = [
    Pair("P1", "zillow_home_value", "meps_poverty_pct_avg", "finding"),
    Pair("P2", "median_household_income", "meps_poverty_pct_avg", "finding"),
    Pair("P3", "renter_occupied_pct", "meps_poverty_pct_avg", "finding"),
    Pair("P4", "poverty_pct", "meps_poverty_pct_avg", "check"),
    Pair("P5", "tract_poverty_pct_avg", "meps_poverty_pct_avg", "check"),
    Pair("P6", "median_home_value", "zillow_home_value", "check"),
    Pair("P7", "white_nh_pct", "students_white_pct", "finding"),
    Pair("P8", "black_nh_pct", "students_black_pct", "finding"),
    Pair("P9", "hispanic_pct", "students_hispanic_pct", "finding"),
    Pair("P10", "asian_nh_pct", "students_asian_pct", "finding"),
]

SCOPES = {
    "Virginia": lambda row: row["state_fips"] == 51,
    "Maryland": lambda row: row["state_fips"] == 24,
    "District of Columbia": lambda row: row["state_fips"] == 11,
    "All three states": lambda row: True,
    "DMV region": lambda row: row["in_dmv_region"],
}

# The sensitivity check: these pairs, all three states, early and change, without ZIP areas whose boundary
# changed
BOUNDARY_PAIRS = {"P1", "P2", "P3", "P4", "P7", "P8", "P9", "P10"}
BOUNDARY_SCOPE = "All three states"
BOUNDARY_PERIODS = {EARLY, CHANGE}

REASONS = ["missing", "unreliable", "zillow_months", "school_students"]


def problem(row: dict, column: str) -> str | None:
    """Why a ZIP area's value cannot be used (one of REASONS), or None when it can (plan: "Which ZIP areas
    count")."""
    if row.get(column) is None:
        return "missing"
    if column in RELIABILITY and row.get(RELIABILITY[column]) not in OK_RELIABILITY:
        return "unreliable"
    if column == "zillow_home_value" and row.get("zillow_status") not in OK_ZILLOW:
        return "zillow_months"
    if column == "meps_poverty_pct_avg":
        students = row.get("students_per_year") or 0
        covered = row.get("meps_students_covered_pct") or 0
        if students < MIN_STUDENTS or covered < MIN_MEPS_COVERED_PCT:
            return "school_students"
    if column in STUDENT_SHARES and (row.get("students_per_year") or 0) < MIN_STUDENTS:
        return "school_students"
    return None


def change(column: str, early: float, late: float) -> float | None:
    """Late minus early; a percent change for nominal values (Zillow)."""
    if column in NOMINAL:
        return None if early == 0 else 100.0 * (late - early) / early
    return late - early


def points(
    rows: dict[tuple[str, str], dict],
    pair: Pair,
    scope: str,
    period: str,
    boundary_unchanged_only: bool = False,
) -> tuple[list[float], list[float], Counter]:
    """The (x, y) values of the ZIP areas that count, and how many were left out for each reason."""
    xs, ys, left_out = [], [], Counter()
    in_scope = SCOPES[scope]
    zctas = sorted({zcta for zcta, _ in rows})
    for zcta in zctas:
        early, late = rows.get((zcta, EARLY)), rows.get((zcta, LATE))
        base = late or early
        if not in_scope(base):
            continue
        if boundary_unchanged_only and base["boundary_changed"]:
            continue
        needed = [early, late] if period == CHANGE else [rows.get((zcta, period))]
        reason = None
        for row in needed:
            for column in (pair.x, pair.y):
                reason = reason or (problem(row, column) if row else "missing")
        if reason:
            left_out[reason] += 1
            continue
        if period == CHANGE:
            x = change(pair.x, early[pair.x], late[pair.x])
            y = change(pair.y, early[pair.y], late[pair.y])
            if x is None or y is None:
                left_out["missing"] += 1
                continue
        else:
            x, y = needed[0][pair.x], needed[0][pair.y]
        xs.append(float(x))
        ys.append(float(y))
    return xs, ys, left_out


def average_ranks(values: np.ndarray) -> np.ndarray:
    """Ranks from 1, ties sharing their average rank (as Spearman needs)."""
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    sorted_values = values[order]
    start = 0
    for end in range(1, len(values) + 1):
        if end == len(values) or sorted_values[end] != sorted_values[start]:
            ranks[order[start:end]] = (start + end + 1) / 2.0
            start = end
    return ranks


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman's rank correlation; NaN when either side has no spread."""
    rx, ry = average_ranks(np.asarray(x, dtype=float)), average_ranks(np.asarray(y, dtype=float))
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def bootstrap_interval(
    x: np.ndarray, y: np.ndarray, resamples: int = RESAMPLES, seed: int = SEED
) -> tuple[float, float]:
    """95% percentile interval of Spearman's rho over resamples of ZIP areas with replacement."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(resamples):
        index = rng.integers(0, len(x), len(x))
        values.append(spearman(x[index], y[index]))
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high)


def describe(rho: float, low: float, high: float) -> tuple[str, str]:
    """The plan's fixed words: (strength, direction)."""
    if low <= 0 <= high:
        return "no clear relationship", "none"
    size = abs(rho)
    if size < 0.1:
        strength = "little or no relationship"
    elif size < 0.3:
        strength = "weak"
    elif size < 0.5:
        strength = "moderate"
    else:
        strength = "strong"
    return strength, "positive" if rho > 0 else "negative"


def correlate(
    rows: dict, pair: Pair, scope: str, period: str, variant: str = "main", resamples: int = RESAMPLES
) -> dict:
    xs, ys, left_out = points(rows, pair, scope, period, variant == "boundary_unchanged")
    result = {
        "pair_id": pair.pair_id,
        "pair_role": pair.role,
        "x_column": pair.x,
        "y_column": pair.y,
        "scope": scope,
        "period": period,
        "variant": variant,
        "n": len(xs),
        **{f"left_out_{reason}": left_out.get(reason, 0) for reason in REASONS},
        "rho": None,
        "ci_low": None,
        "ci_high": None,
        "strength": "too few ZIP areas",
        "direction": None,
        "resamples": resamples,
        "seed": SEED,
    }
    if len(xs) < MIN_ZIP_AREAS:
        return result
    rho = spearman(np.array(xs), np.array(ys))
    low, high = bootstrap_interval(np.array(xs), np.array(ys), resamples)
    strength, direction = describe(rho, low, high)
    result.update(
        rho=round(rho, 3),
        ci_low=round(low, 3),
        ci_high=round(high, 3),
        strength=strength,
        direction=direction,
    )
    return result


def all_results(rows: dict, resamples: int = RESAMPLES) -> list[dict]:
    """Every result of the plan: 10 pairs x 5 scopes x 3 periods, then the boundary sensitivity check."""
    results = [correlate(rows, p, s, t, "main", resamples) for p in PAIRS for s in SCOPES for t in PERIODS]
    results += [
        correlate(rows, p, BOUNDARY_SCOPE, t, "boundary_unchanged", resamples)
        for p in PAIRS
        if p.pair_id in BOUNDARY_PAIRS
        for t in PERIODS
        if t in BOUNDARY_PERIODS
    ]
    return results


# ---------------------------------------------------------------- reading and writing

NUMBERS = sorted({c for p in PAIRS for c in (p.x, p.y)} | {"students_per_year", "meps_students_covered_pct"})
TEXTS = sorted(set(RELIABILITY.values()) | {"zillow_status"})


def read_query(prefix: str) -> str:
    columns = ["zcta", "period", "state_fips", "in_dmv_region", "boundary_changed", *NUMBERS, *TEXTS]
    return f"SELECT {', '.join(columns)} FROM {prefix}gold.area_profile"


def parse(raw: list[list]) -> dict[tuple[str, str], dict]:
    """Rows as the warehouse returns them (strings or None) into typed dicts keyed by (zcta, period)."""
    out = {}
    names = ["zcta", "period", "state_fips", "in_dmv_region", "boundary_changed", *NUMBERS, *TEXTS]
    for values in raw:
        row = dict(zip(names, values, strict=True))
        row["state_fips"] = int(row["state_fips"])
        for flag in ("in_dmv_region", "boundary_changed"):
            row[flag] = str(row[flag]).lower() == "true"
        for column in NUMBERS:
            row[column] = None if row[column] is None else float(row[column])
        out[(row["zcta"], row["period"])] = row
    return out


COLUMNS = [
    ("pair_id", "STRING", "Pair ID from docs/analysis_plan_v2.md, P1 to P10."),
    ("pair_role", "STRING", "finding, or check (a test of the data that should come out strong: P4 to P6)."),
    ("x_column", "STRING", "The neighborhood column of gold.area_profile."),
    ("y_column", "STRING", "The school column of gold.area_profile (for P6, the Zillow home value)."),
    ("scope", "STRING", "Virginia, Maryland, District of Columbia, All three states, or DMV region."),
    ("period", "STRING", "2015-2019, 2020-2024, or change (late minus early; Zillow as a percent change)."),
    ("variant", "STRING", "main, or boundary_unchanged (ZIP areas whose 2020 boundary changed left out)."),
    ("n", "INT", "ZIP areas in the result, each counted once."),
    ("left_out_missing", "INT", "ZIP areas in scope left out because a value is missing."),
    (
        "left_out_unreliable",
        "INT",
        "ZIP areas left out because an ACS value is unreliable or has no estimate.",
    ),
    ("left_out_zillow_months", "INT", "ZIP areas left out because Zillow had under 12 months in the period."),
    (
        "left_out_school_students",
        "INT",
        "ZIP areas left out because their schools have under 100 students a year or under 90% MEPS coverage.",
    ),
    ("rho", "DOUBLE", "Spearman rank correlation, -1 to 1. Empty when under 20 ZIP areas."),
    ("ci_low", "DOUBLE", "Lower end of the 95% bootstrap interval of rho."),
    ("ci_high", "DOUBLE", "Upper end of the 95% bootstrap interval of rho."),
    (
        "strength",
        "STRING",
        "The plan's words: little or no relationship (under 0.1), weak (0.1-0.3), moderate (0.3-0.5), strong "
        "(0.5 or more), no clear relationship (interval crosses 0), too few ZIP areas (under 20).",
    ),
    ("direction", "STRING", "positive, negative, or none when the interval crosses 0."),
    ("resamples", "INT", "Bootstrap resamples."),
    ("seed", "INT", "Random seed of the bootstrap."),
    ("computed_at", "TIMESTAMP", "When this table was computed (load time)."),
]
TABLE_COMMENT = (
    "Correlations between neighborhoods and their schools across ZIP areas in DC, Maryland and Virginia, as "
    "fixed in advance in docs/analysis_plan_v2.md (D-045). One row per pair, scope, period and variant. "
    "Description, not cause; ZIP areas are not attendance zones. Not for Genie to compute or rank anything."
)


def create_statement(table: str) -> str:
    columns = ",\n  ".join(
        f"{name} {kind} COMMENT {ops_log.sql_literal(text)}" for name, kind, text in COLUMNS
    )
    return f"CREATE OR REPLACE TABLE {table} (\n  {columns}\n)\nCOMMENT {ops_log.sql_literal(TABLE_COMMENT)}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compute gold.area_correlations (docs/analysis_plan_v2.md).")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None)
    parser.add_argument("--schema-prefix", type=run_sql.schema_prefix, default="")
    parser.add_argument("--resamples", type=int, default=RESAMPLES)
    parser.add_argument("--dry-run", action="store_true", help="compute and print, write nothing")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from databricks.sdk import WorkspaceClient  # imported here so tests need no SDK

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)
    rows = parse(run_sql.query_rows(client, warehouse_id, args.catalog, read_query(args.schema_prefix)))
    results = all_results(rows, args.resamples)
    computed_at = datetime.now(UTC).replace(tzinfo=None)
    for result in results:
        result["computed_at"] = computed_at
        rho = (
            ""
            if result["rho"] is None
            else f"{result['rho']:+.3f} [{result['ci_low']:+.3f}, {result['ci_high']:+.3f}]"
        )
        print(
            f"{result['pair_id']:4} {result['scope']:22} {result['period']:9} {result['variant']:18} "
            f"n={result['n']:5} {rho:26} {result['strength']}"
        )
    if args.dry_run:
        print(f"dry run: {len(results)} results, nothing written")
        return 0
    table = f"{args.schema_prefix}gold.area_correlations"
    run_sql.query_rows(client, warehouse_id, args.catalog, create_statement(table))
    names = [name for name, _, _ in COLUMNS]
    run_sql.query_rows(client, warehouse_id, args.catalog, ops_log.insert_statement(table, names, results))
    print(f"wrote {len(results)} rows to {table}")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
