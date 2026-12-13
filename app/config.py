"""Settings and fixed text for the app. Pure: no Streamlit, no workspace."""

from __future__ import annotations

import os
import re

APP_TITLE = "DMV School Explorer"
# Demo mode (batch C): the app runs offline on answers recorded from Genie (app/demo.py), no Databricks.
DEMO_MODE = os.environ.get("DEMO_MODE", "") == "1"
CATALOG = os.environ.get("CATALOG", "workspace")
# The schema the app reads and lets Genie read: gold, or v2_gold to run the new app on the v2 build before the
# switch-over (v2 Phase 6). Only these two: anything else would open the allow-list to other schemas.
GOLD_SCHEMA = os.environ.get("GOLD_SCHEMA", "gold")
if GOLD_SCHEMA not in ("gold", "v2_gold"):
    raise ValueError(f"GOLD_SCHEMA must be gold or v2_gold, not {GOLD_SCHEMA!r}")
GENIE_SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
# Event files go here (events.py); the ops-maintenance job loads them into ops.app_events.
EVENTS_VOLUME = os.environ.get("EVENTS_VOLUME", f"/Volumes/{CATALOG}/ops/app_event_files")
# Events are sealed with this public key; only the pipeline holds the private key (D-035). Public, so in git.
_KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "event_public_key.pem")
EVENT_PUBLIC_KEY = open(_KEY_FILE, "rb").read() if os.path.exists(_KEY_FILE) else b""
MAX_QUESTIONS_PER_SESSION = int(os.environ.get("MAX_QUESTIONS_PER_SESSION", "20"))
MAX_QUESTION_CHARS = 400
GENIE_TIMEOUT_SECONDS = 120
TABLE_PREVIEW_ROWS = 25

# Limits that hold across sessions (a page reload starts a new session, so the session limit alone is not
# one).
# Users are told apart by the sign-in headers the Databricks Apps proxy adds (guard.user_key).
SUBMISSIONS_PER_USER_PER_MINUTE = int(
    os.environ.get("SUBMISSIONS_PER_USER_PER_MINUTE", "15")
)  # incl. blocked
GENIE_PER_USER_PER_MINUTE = int(os.environ.get("GENIE_PER_USER_PER_MINUTE", "5"))
GENIE_PER_USER_PER_DAY = int(os.environ.get("GENIE_PER_USER_PER_DAY", "100"))
GENIE_APP_PER_MINUTE = int(os.environ.get("GENIE_APP_PER_MINUTE", "10"))  # all users together
MAX_CONCURRENT_GENIE = int(os.environ.get("MAX_CONCURRENT_GENIE", "4"))  # Genie calls in flight at once
ANSWER_CACHE_SECONDS = int(os.environ.get("ANSWER_CACHE_SECONDS", "3600"))  # 0 switches the cache off
ANSWER_CACHE_ENTRIES = int(os.environ.get("ANSWER_CACHE_ENTRIES", "500"))
# The tables Genie may read, and so the only ones whose rows the app shows (guard.query_problem, D-034).
# Same list as genie/space.json (a unit test keeps them in step).
GENIE_TABLES = [
    "gold.state_year_enrollment",
    "gold.district_year_enrollment",
    "gold.district_year_grade",
    "gold.district_year_demographics",
    "gold.district_year_grade_demographics",
    "gold.school_year_profile",
    "gold.school_openings_closings",
    "gold.district_year_measures",  # D-042
    "gold.school_year_measures",  # D-042
    "gold.dmv_jurisdiction",  # D-044, v2 Phase 5
    "gold.school_neighborhood_poverty",  # D-044, v2 Phase 5
    "gold.area_profile",  # D-044, v2 Phase 5
]
ALLOWED_TABLES = {f"{CATALOG}.{GOLD_SCHEMA}.{name.split('.', 1)[1]}".lower() for name in GENIE_TABLES}
# Rows held per answer in the session; the table shows 25, charts at most a few hundred.
MAX_ROWS_KEPT = 1000
GENIE_CONVERSATION_DAYS = int(
    os.environ.get("GENIE_CONVERSATION_DAYS", "90")
)  # same as the event log (D-035)
# MLflow experiment for one trace per question (app/tracing.py, D-038). Empty switches tracing off.
TRACE_EXPERIMENT = os.environ.get("TRACE_EXPERIMENT", "")
HOUSEKEEPING_EVERY_SECONDS = 12 * 3600  # how often the app expires its old Genie conversations (D-035)

SUBMISSION_LIMITS = {"user": [(SUBMISSIONS_PER_USER_PER_MINUTE, 60)]}
GENIE_LIMITS = {
    "user": [(GENIE_PER_USER_PER_MINUTE, 60), (GENIE_PER_USER_PER_DAY, 86_400)],
    "app": [(GENIE_APP_PER_MINUTE, 60)],
}

# Same as the sample questions in genie/space.json (a unit test keeps them in step).
EXAMPLE_QUESTIONS = [
    "How many students did Howard County Public Schools in Maryland have in each school year?",
    "What share of Prince William County students were Hispanic in each school year?",
    "How many public charter schools operated in DC in each school year?",
    "What was the median household income in ZIP code 20814 in each period?",
    "What was the poverty rate in the neighborhood around Annandale High School?",
]

# The page a new visitor sees (v2 Phase 8): what the app is, how it works, and questions grouped by topic.
# EXAMPLE_QUESTIONS above stay equal to the Genie space's sample questions; the groups add the recorded demo
# questions and two that show the app asking back and declining. Demo mode shows only recorded ones.
TAGLINE = "Plain-English answers about public schools and neighborhoods in Virginia, Maryland and DC."
SIDEBAR_ABOUT = (
    "Ask a question the way you would ask a person. An AI (Databricks Genie) turns it into a database "
    "query over tables built from public data, and shows you the answer with the query it ran, so you can "
    "check it."
)
CAN_ANSWER = [
    "Students by state, district, school, grade and race, 2015-16 to 2024-25",
    "Schools opening and closing, charter schools, Title I (to 2021-22)",
    "Teachers, students per teacher, and two poverty estimates",
    "Income, rent, home values and poverty for every ZIP code, in 2015-2019 and 2020-2024",
]
CANNOT_ANSWER = (
    "It doesn't rate or rank places, and it has no test scores, spending, safety or class-size data."
)
HOW_IT_WORKS = [
    ("1. Public data", "Federal school data, the Census Bureau, Zillow and HRSA: about 4 million rows."),
    ("2. Checked tables", "162 quality checks run before anything is published."),
    ("3. AI writes SQL", "Databricks Genie turns your question into a query on those tables."),
    ("4. You can check", "The answer, a chart or map, the table, the SQL and its sources."),
]
WELCOME = (
    "Hi! Ask me about public schools in Virginia, Maryland and DC, or about the neighborhoods around them. "
    "Pick a question to see how it works, or type your own below."
)
EXAMPLE_GROUPS = [  # one tab each on the start page; demo mode shows the recorded ones (v2 Phase 8)
    (
        "Schools and students",
        [
            "How many students did Howard County Public Schools in Maryland have in each school year?",
            "Compare total enrollment in Virginia, Maryland and DC in 2024-25.",
            "Which five Maryland school districts had the most students in 2024-25?",
            "How did Prince George's County Public Schools enrollment change from 2015-16 to 2024-25?",
            "What share of Montgomery County Public Schools students in Maryland were Asian "
            "in each school year?",
            "What share of Prince William County students were Hispanic in each school year?",
            "How many kindergarten students did DC have in each school year?",
            "How many public charter schools operated in DC in each school year?",
            "How many schools opened and closed in Maryland in each school year?",
            "List the high schools in Arlington in 2023-24.",
        ],
    ),
    (
        "Teachers and poverty",
        [
            "What was the student-teacher ratio in Fairfax County Public Schools in each school year?",
            "Which five Virginia school districts had the highest child poverty in 2024-25?",
            "What was the estimated student poverty at each Arlington high school in 2022-23?",
        ],
    ),
    (
        "Neighborhoods",
        [
            "What was the median household income in ZIP code 20814 in each period?",
            "Show the median household income of each DC ZIP code in 2020-2024.",
            "Compare the median home value from the Census and Zillow in ZIP code 22201 in each period.",
            "What was the median gross rent in ZIP code 20001 in each period?",
            "What was the poverty rate in the neighborhood around Annandale High School?",
            "How many ZIP areas are in the DMV region in each state?",
        ],
    ),
    (
        "Handled with care",
        [
            "How many students are in Montgomery County?",
            "How many students are in Richmond?",
            "How many students are in Prince George's County?",
            "Which DMV neighborhood is the best place to buy a house?",
            "Which ZIP codes in Maryland have the highest share of Black residents?",
            "Do higher home prices cause lower school poverty?",
        ],
    ),
]
ABOUT_DATA = """
- **Schools:** NCES Common Core of Data, with MEPS school poverty and SAIPE child poverty, via the Urban \
Institute. School years 2015-16 to 2024-25. Totals leave out adult education.
- **Neighborhoods:** Census Bureau American Community Survey 5-year estimates for 2015-2019 and 2020-2024, \
by ZIP code area, with margins of error. Dollars are in 2024 terms. Zillow home values are not adjusted.
- **A ZIP code is not a school zone.** The schools of a ZIP code are the schools located there, not the \
schools its children attend.
- **The data describes places; it does not rate them.** The app declines "best" or "safest" questions and \
rankings by race.
- **AI can be wrong.** Every answer shows its SQL and sources so you can check it.
"""
MORE_QUESTIONS = "More questions"


def examples_by_topic(available: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """Example questions grouped by topic. With `available` (demo mode: the recorded questions), only those,
    in the groups' order, and any others under "More questions". Empty groups are left out."""
    if available is None:
        return [(topic, list(questions)) for topic, questions in EXAMPLE_GROUPS]
    grouped = [(topic, [q for q in questions if q in available]) for topic, questions in EXAMPLE_GROUPS]
    placed = {q for _, questions in grouped for q in questions}
    grouped.append((MORE_QUESTIONS, [q for q in available if q not in placed]))
    return [(topic, questions) for topic, questions in grouped if questions]


# The State/DMV picker (v2 Phase 6). The scope is added to the question sent to Genie, so its instructions
# apply it, and is part of the answer-cache key. "All three states" adds nothing: a question that names a
# state or ZIP code is asked exactly as the benchmark asks it.
ALL_STATES = "All three states"
SCOPES = (ALL_STATES, "Virginia", "Maryland", "District of Columbia", "DMV region")
SCOPE_NOTES = {
    "Virginia": "Virginia only.",
    "Maryland": "Maryland only.",
    "District of Columbia": "the District of Columbia (DC) only.",
    "DMV region": (
        "the DMV region only: its 23 counties and cities (dmv_jurisdiction, their districts by "
        "district_leaids) and the ZIP areas with in_dmv_region."
    ),
}


def scoped_question(question: str, scope: str) -> str:
    """The text sent to Genie: the question, plus the picked scope unless it is all three states."""
    note = SCOPE_NOTES.get(scope)
    return f"{question}\n\n(Scope picked in the app: {note})" if note else question


INTRO = (
    "Ask about public schools in Virginia, Maryland and DC from 2015-16 to 2024-25: enrollment by state, "
    "district, school, grade and race or ethnicity, school openings and closings, students per teacher and "
    "poverty estimates; and about neighborhoods in 2015-2019 and 2020-2024: income, rent, home values and "
    "poverty by ZIP code, and the DMV region. Answers come from Databricks Genie, with the SQL it ran. "
    "The data describes places; it does not rate them."
)

FOOTER = (
    "Data: NCES Common Core of Data (CCD), MEPS and SAIPE, via the Urban Institute Education Data Portal, "
    "licensed ODC-By 1.0. Neighborhoods: U.S. Census Bureau, ACS 5-year estimates and geography files. "
    "Home values: Zillow Home Value Index (ZHVI), Zillow Research. ZIP-to-ZCTA crosswalk: HRSA GeoCare "
    "Navigator (formerly UDS Mapper). This product uses the Census Bureau Data API but is not endorsed or "
    "certified by the Census Bureau. This is an independent project, not produced or endorsed by the Urban "
    "Institute, NCES, the Census Bureau, Zillow, HRSA or any state education agency. Answers are generated "
    "by AI and can be wrong: check the SQL."
)

PRIVACY_NOTE = (
    "Please don't include names, contact details or other personal information. Questions are sent to "
    "Databricks Genie and kept for 90 days, both in the app's log and in Genie's conversation history. Email "
    "addresses, phone numbers, ID numbers and street addresses are removed first, but not names."
)
DEMO_PRIVACY_NOTE = (  # demo mode: no Genie call, no log, no trace, no feedback sent
    "This demo answers only from recorded answers. What you type is not sent to Genie or saved by the app."
)

# Scope guard: topics the data does not cover. Matching any of these answers at once, without a 15-second
# round trip to Genie. Genie's own instructions decline the same topics, so this is a fast first line only.
# Teachers and students per teacher are covered since v2 (D-042); class size is not, and is pointed to
# students per teacher (CLASS_SIZE_HINT).
OUT_OF_SCOPE = [
    (r"\b(sol|test scores?|exam|assessment|proficien\w*|naep)\b", "test scores"),
    (r"\b(graduation|graduates?|dropouts?)\b", "graduation rates"),  # "graduating seniors" is grade 12
    (r"\b(salar\w*|wages?|(?<!teaching )staff)\b", "salaries or staff other than teachers"),
    (r"\b(class sizes?|students per class|kids per class)\b", "class sizes"),
    (r"\b(spend\w*|budgets?|per[- ]pupil|funding|cost)\b", "spending or funding"),
    (r"\b(attendance|absent\w*|chronic absence)\b", "attendance"),
    (r"\b(english (language )?learners?|ell|esl|special education|iep|disabilit\w*)\b", "student programs"),
    (r"\b(forecast\w*|predict\w*|projection\w*|will .* be in 20[3-9]\d)\b", "forecasts"),
    # v2 Phase 6: the data describes places but does not rate them (Genie declines the same, D-047)
    (r"\b(crimes?|criminal|safe|safest|safety|unsafe|dangerous|violen\w*)\b", "crime or safety"),
    (r"\b(ratings?|rated|greatschools|niche|good schools?|best schools?|worst schools?)\b", "school ratings"),
]

CLASS_SIZE_HINT = (
    " It has students per teacher for each school district instead: all students divided by all teachers, so "
    'classes are usually larger. Try "students per teacher in Fairfax County".'
)


def scope_check(question: str) -> tuple[str, str] | None:
    """None when the question may go to Genie, else (outcome, message) to show instead."""
    text = (question or "").strip()
    if not text:
        return "empty", "Type a question about public schools or neighborhoods in Virginia, Maryland or DC."
    if len(text) > MAX_QUESTION_CHARS:
        return "too_long", f"Please keep questions under {MAX_QUESTION_CHARS} characters."
    lowered = text.lower()
    for pattern, topic in OUT_OF_SCOPE:
        if re.search(pattern, lowered):
            hint = CLASS_SIZE_HINT if topic == "class sizes" else ""
            return (
                "out_of_scope",
                f"This data does not include {topic}.{hint} It covers enrollment by state, district, "
                "school, grade and race or ethnicity, school openings and closings, teachers and students "
                "per teacher by district, and poverty estimates, for 2015-16 to 2024-25, and neighborhood "
                "income, rent, home values and poverty by ZIP code for 2015-2019 and 2020-2024.",
            )
    return None
