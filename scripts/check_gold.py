"""Check the gold layer: documentation, keys, reconciliation and naming.

Checks:
  1. every column of every gold table has a comment
  2. primary keys are unique and informational constraints exist
  3. grade rows and race rows add up to the district total, every district and year
  4. each state's district totals are within a small share of its state total (agencies outside districts are
     small), with a limit per state
  5. one district name per district ID (the latest-name rule)

Usage:
    python scripts/check_gold.py
Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import sys

# gold table -> primary key columns
KEYS = {
    "gold.state_year_enrollment": ["state_fips", "school_year"],
    "gold.district_year_enrollment": ["leaid", "school_year"],
    "gold.school_year_profile": ["ncessch", "school_year"],
    "gold.district_year_grade": ["leaid", "school_year", "grade_code"],
    "gold.school_openings_closings": ["ncessch"],
    "gold.district_year_demographics": ["leaid", "school_year", "race_code"],
    "gold.district_year_grade_demographics": ["leaid", "school_year", "grade_code", "race_code"],
    "gold.district_year_measures": ["leaid", "school_year"],  # D-042
    "gold.school_year_measures": ["ncessch", "school_year"],  # D-042
    "gold.dmv_jurisdiction": ["county_fips"],  # D-044
    "gold.school_neighborhood_poverty": ["ncessch", "period"],  # D-044
    "gold.area_profile": ["zcta", "period"],  # D-044
}

# Districts leave out regional, specialized and state-operated agencies, so their total is a little below the
# state's. The share differs by state (D-041), so each state has its own limit; a gap above it means a join or
# filter went wrong. Observed 2015-2024 (D-041): Virginia at most 0.024%, Maryland 0.046% (the SEED School),
# DC 0.182% (youth-services, jail and other state-run programs); each limit is about twice that. A state not
# listed gets DEFAULT_GAP_PCT, the strictest.
DEFAULT_GAP_PCT = 0.05
MAX_DISTRICT_GAP_PCT = {
    51: 0.05,  # Virginia
    24: 0.10,  # Maryland
    11: 0.40,  # DC
}


def gap_limit(state_fips: int) -> float:
    return MAX_DISTRICT_GAP_PCT.get(int(state_fips), DEFAULT_GAP_PCT)


def percent_gap(state_total: int, district_total: int) -> float:
    """Share (in percent) of the state total that the district total leaves out."""
    if state_total == 0:
        return 0.0
    return 100.0 * (state_total - district_total) / state_total


def gap_problems(rows: list[tuple[int, int, int, int]]) -> list[str]:
    """rows are (state_fips, school_year, state_total, district_total). One message per state-year over its
    state's limit, or with districts above the state (a double count)."""
    problems = []
    for fips, year, state_total, district_total in rows:
        gap = percent_gap(state_total, district_total)
        if gap > gap_limit(fips) or gap < 0:
            problems.append(
                f"{fips} {year}: districts {district_total} vs state {state_total} "
                f"(gap {gap:.3f}%, limit {gap_limit(fips)}%)"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run the gold data-quality rules and print them, without recording (scripts/dq.py holds the rules)."""
    import run_dq

    return run_dq.main(["--layer", "gold", "--no-record", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
