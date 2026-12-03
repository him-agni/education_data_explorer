"""Check the gold layer: documentation, keys, reconciliation and naming.

Checks:
  1. every column of every gold table has a comment
  2. primary keys are unique and informational constraints exist
  3. grade rows and race rows add up to the division total, every division and year
  4. the division totals are within a small share of the state total (agencies outside divisions are small)
  5. one division name per division ID (the latest-name rule)

Usage:
    python scripts/check_gold.py
Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import sys

# gold table -> primary key columns
KEYS = {
    "gold.state_year_enrollment": ["state_fips", "school_year"],
    "gold.division_year_enrollment": ["leaid", "school_year"],
    "gold.school_year_profile": ["ncessch", "school_year"],
    "gold.division_year_grade": ["leaid", "school_year", "grade_code"],
    "gold.school_openings_closings": ["ncessch"],
    "gold.division_year_demographics": ["leaid", "school_year", "race_code"],
    "gold.division_year_grade_demographics": ["leaid", "school_year", "grade_code", "race_code"],
}

# Divisions leave out regional, specialized and state-operated agencies. In Virginia 2015-2024 that is at most
# 0.024% of students, so a gap above this threshold means a join or filter went wrong.
MAX_DIVISION_GAP_PCT = 0.05


def percent_gap(state_total: int, division_total: int) -> float:
    """Share (in percent) of the state total that the division total leaves out."""
    if state_total == 0:
        return 0.0
    return 100.0 * (state_total - division_total) / state_total


def gap_problems(rows: list[tuple[int, int, int]], limit: float = MAX_DIVISION_GAP_PCT) -> list[str]:
    """rows are (school_year, state_total, division_total). Returns one message per year over the limit."""
    problems = []
    for year, state_total, division_total in rows:
        gap = percent_gap(state_total, division_total)
        if gap > limit or gap < 0:
            problems.append(f"{year}: divisions {division_total} vs state {state_total} (gap {gap:.3f}%)")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run the gold data-quality rules and print them, without recording (scripts/dq.py holds the rules)."""
    import run_dq

    return run_dq.main(["--layer", "gold", "--no-record", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
