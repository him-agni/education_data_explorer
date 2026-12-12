"""Prove the silver layer: bronze rows = silver rows + quarantined rows, no duplicate keys, IDs well-formed.

Usage:
    python scripts/check_silver.py
Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import sys

# bronze table -> (silver tables that hold its good rows, quarantine source_table value)
BALANCES = {
    "bronze.ccd_directory": (["silver.school_year"], "bronze.ccd_directory"),
    "bronze.ccd_district_directory": (["silver.district_year"], "bronze.ccd_district_directory"),
    "bronze.ccd_enrollment": (["silver.enrollment", "silver.enrollment_total"], "bronze.ccd_enrollment"),
    "bronze.ccd_enrollment_race": (
        ["silver.enrollment_race", "silver.enrollment_race_total"],
        "bronze.ccd_enrollment_race",
    ),
    "bronze.meps": (["silver.school_meps"], "bronze.meps"),  # D-042
    "bronze.saipe": (["silver.district_saipe"], "bronze.saipe"),  # D-042
    # D-043: the neighborhood layer
    "bronze.nhgis_census_2010": (["silver.school_tract_2010"], "bronze.nhgis_census_2010"),
    "bronze.nhgis_census_2020": (["silver.school_tract_2020"], "bronze.nhgis_census_2020"),
    "bronze.census_school_tracts_2024": (["silver.school_tract_2024"], "bronze.census_school_tracts_2024"),
    "bronze.acs_zcta": (["silver.acs_zcta"], "bronze.acs_zcta"),
    "bronze.acs_tract": (["silver.acs_tract"], "bronze.acs_tract"),
    "bronze.census_blocks_2010": (["silver.census_block_2010"], "bronze.census_blocks_2010"),
    "bronze.census_blocks_2020": (["silver.census_block_2020"], "bronze.census_blocks_2020"),
    "bronze.census_zcta_block_2020": (["silver.census_block_zcta_2020"], "bronze.census_zcta_block_2020"),
    "bronze.census_block_rel": (["silver.census_block_rel"], "bronze.census_block_rel"),
    "bronze.census_zcta_state_2010": (["silver.zcta_state_2010"], "bronze.census_zcta_state_2010"),
    "bronze.census_zcta_state_2020": (["silver.zcta_state_2020"], "bronze.census_zcta_state_2020"),
    "bronze.hrsa_zip_zcta": (["silver.zip_zcta"], "bronze.hrsa_zip_zcta"),
    "bronze.zillow_zhvi": (["silver.zillow_zip"], "bronze.zillow_zhvi"),
}

# silver tables built from other silver tables, not from one bronze table: keys but no balance (D-043)
DERIVED = ["silver.zcta_crosswalk_2010_2020", "silver.zcta_2020_geography"]

# silver table -> key columns that must be unique
KEYS = {
    "silver.school_year": ["ncessch", "year"],
    "silver.district_year": ["leaid", "year"],
    "silver.enrollment": ["ncessch", "year", "grade_code"],
    "silver.enrollment_total": ["ncessch", "year"],
    "silver.enrollment_race": ["ncessch", "year", "grade_code", "race_code"],
    "silver.enrollment_race_total": ["ncessch", "year", "grade_code"],
    "silver.school_meps": ["ncessch", "year"],
    "silver.district_saipe": ["leaid", "year"],
    # D-043
    "silver.school_tract_2010": ["ncessch", "year"],
    "silver.school_tract_2020": ["ncessch", "year"],
    "silver.school_tract_2024": ["ncessch", "year"],
    "silver.acs_zcta": ["zcta", "period"],
    "silver.acs_tract": ["tract_geoid", "period"],
    "silver.census_block_2010": ["block_geoid"],
    "silver.census_block_2020": ["block_geoid"],
    "silver.census_block_zcta_2020": ["block_geoid"],
    "silver.census_block_rel": ["block_2010", "block_2020"],
    "silver.zcta_state_2010": ["zcta", "state_fips"],
    "silver.zcta_state_2020": ["zcta", "state_fips"],
    "silver.zcta_crosswalk_2010_2020": ["zcta_2010", "zcta_2020"],
    "silver.zcta_2020_geography": ["zcta"],
    "silver.zip_zcta": ["zip"],
    "silver.zillow_zip": ["zip"],
}

# (silver table, id column, required length)
ID_LENGTHS = [
    ("silver.school_year", "ncessch", 12),
    ("silver.school_year", "leaid", 7),
    ("silver.district_year", "leaid", 7),
    ("silver.enrollment", "ncessch", 12),
    ("silver.enrollment", "leaid", 7),
    ("silver.enrollment_total", "ncessch", 12),
    ("silver.enrollment_total", "leaid", 7),
    ("silver.enrollment_race", "ncessch", 12),
    ("silver.enrollment_race", "leaid", 7),
    ("silver.enrollment_race_total", "ncessch", 12),
    ("silver.enrollment_race_total", "leaid", 7),
    ("silver.school_meps", "ncessch", 12),
    ("silver.school_meps", "leaid", 7),
    ("silver.district_saipe", "leaid", 7),
    # D-043
    ("silver.school_tract_2010", "ncessch", 12),
    ("silver.school_tract_2010", "tract_geoid", 11),
    ("silver.school_tract_2020", "ncessch", 12),
    ("silver.school_tract_2020", "tract_geoid", 11),
    ("silver.school_tract_2024", "ncessch", 12),
    ("silver.acs_zcta", "zcta", 5),
    ("silver.acs_tract", "tract_geoid", 11),
    ("silver.census_block_2010", "block_geoid", 15),
    ("silver.census_block_2020", "block_geoid", 15),
    ("silver.census_block_zcta_2020", "block_geoid", 15),
    ("silver.census_block_rel", "block_2010", 15),
    ("silver.census_block_rel", "block_2020", 15),
    ("silver.zcta_crosswalk_2010_2020", "zcta_2010", 5),
    ("silver.zcta_crosswalk_2010_2020", "zcta_2020", 5),
    ("silver.zcta_2020_geography", "zcta", 5),
    ("silver.zip_zcta", "zip", 5),
    ("silver.zillow_zip", "zip", 5),
]


def balance_problem(bronze_rows: int, silver_rows: int, quarantine_rows: int) -> str | None:
    """None when bronze = silver + quarantine, otherwise a message with the gap."""
    accounted = silver_rows + quarantine_rows
    if bronze_rows == accounted:
        return None
    return (
        f"bronze {bronze_rows} != silver {silver_rows} + quarantine {quarantine_rows} "
        f"(= {accounted}); {bronze_rows - accounted:+d} rows unaccounted for"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the silver data-quality rules and print them, without recording (scripts/dq.py holds the rules)."""
    import run_dq

    return run_dq.main(["--layer", "silver", "--no-record", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
