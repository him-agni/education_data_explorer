"""The sources behind an answer, named under it (v2 Phase 8). Pure: unit-tested in tests/test_citations.py.

The tables a query reads come from guard.tables_read. A table can hold columns from several sources
(area_profile has Census, Zillow and school columns), so a source is named only when the SQL mentions one
of its columns; a table whose columns are not recognised (SELECT *) names all its sources.
"""

from __future__ import annotations

import guard

SOURCES = {
    "ccd": "NCES Common Core of Data, via the Urban Institute Education Data Portal",
    "meps": "Model Estimates of Poverty in Schools (MEPS), Urban Institute",
    "saipe": "Census Bureau Small Area Income and Poverty Estimates (SAIPE), via the Urban Institute",
    "acs": "U.S. Census Bureau, American Community Survey 5-year estimates",
    "zillow": "Zillow Home Value Index (ZHVI), Zillow Research",
    "geography": "U.S. Census Bureau geography files",
}
ORDER = list(SOURCES)

ACS_WORDS = (
    "median_household_income", "median_gross_rent", "median_home_value", "poverty_pct", "renter", "owner",
    "_nh_pct", "hispanic_pct", "population", "households",
)  # fmt: skip
SCHOOL_WORDS = ("students_", "schools", "school_name", "total_enrollment")

# table -> [(source, words in the SQL that show its columns are used; None = always)]
_ENROLLMENT = [("ccd", None)]
TABLE_SOURCES: dict[str, list[tuple[str, tuple[str, ...] | None]]] = {
    "state_year_enrollment": _ENROLLMENT,
    "district_year_enrollment": _ENROLLMENT,
    "school_year_profile": _ENROLLMENT,
    "district_year_grade": _ENROLLMENT,
    "school_openings_closings": _ENROLLMENT,
    "district_year_demographics": _ENROLLMENT,
    "district_year_grade_demographics": _ENROLLMENT,
    "district_year_measures": [("ccd", ("teacher",)), ("saipe", ("saipe",))],
    "school_year_measures": [("meps", ("meps",)), ("ccd", ("lunch", "direct_cert"))],
    "school_neighborhood_poverty": [("acs", ("tract_poverty",))],
    "area_profile": [
        ("acs", ACS_WORDS),
        ("zillow", ("zillow",)),
        ("ccd", SCHOOL_WORDS),
        ("meps", ("meps",)),
    ],
    "dmv_jurisdiction": [("geography", None)],
    "dataset_info": [],
}


def sources_for(sql: str | None) -> list[str]:
    """The sources an answer's SQL draws on, in a fixed order, each once."""
    tables, _ = guard.tables_read(sql or "")
    text = (sql or "").lower()
    keys: set[str] = set()
    for table in tables:
        entries = TABLE_SOURCES.get(table.split(".")[-1], [])
        matched = {key for key, words in entries if words is None or any(w in text for w in words)}
        keys |= matched or {key for key, _ in entries}
    return [SOURCES[key] for key in ORDER if key in keys]


def census_note(sources: list[str]) -> str | None:
    """How to read Census figures, when the answer uses them."""
    if SOURCES["acs"] not in sources:
        return None
    return (
        "Census figures are 5-year survey estimates for a whole period (2015-2019 or 2020-2024). "
        "A ± value is the margin of error, at 90% confidence."
    )


FLAGGED = ("use_with_caution", "unreliable")


def reliability_note(columns: list[str], rows: list[list]) -> str | None:
    """A note when the answer shows Census values flagged use with caution or unreliable, else None."""
    flags = [i for i, name in enumerate(columns) if name.lower().endswith("_reliability")]
    if not flags:
        return None
    values = [row[i] for row in rows for i in flags if row[i] not in (None, "")]
    flagged = [v for v in values if v in FLAGGED]
    if not flagged:
        return None
    kinds = " or ".join(k.replace("_", " ") for k in FLAGGED if k in flagged)
    verb = "is" if len(flagged) == 1 else "are"
    return (
        f"{len(flagged)} of the Census estimates shown {verb} flagged {kinds}: "
        "the margin of error is wide, so compare with care."
    )
