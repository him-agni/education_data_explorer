"""Turn Genie's result rows into something to show: typed values, a chart choice, a short table. Pure."""

from __future__ import annotations

import re

NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
YEAR_LABEL = re.compile(r"^\d{4}-\d{2}$")
YEAR_COLUMNS = ("school_year", "year", "school_year_label")
ID_COLUMNS = ("leaid", "ncessch", "state_fips", "grade_code", "race_code", "rank", "rnk")
MAX_LINE_POINTS = 40
MAX_BARS = 25


def to_number(value):
    """A float for numeric strings, else the value unchanged."""
    if isinstance(value, str) and NUMBER.match(value.strip()):
        number = float(value)
        return (
            int(number) if number.is_integer() and "." not in value and "e" not in value.lower() else number
        )
    return value


def typed_rows(rows: list[list]) -> list[list]:
    return [[to_number(v) for v in row] for row in rows]


def numeric_columns(columns: list[str], rows: list[list]) -> list[int]:
    """Indexes of columns whose non-empty values are all numbers (IDs and year columns excluded)."""
    found = []
    for i, name in enumerate(columns):
        if name.lower() in ID_COLUMNS or name.lower() in YEAR_COLUMNS:
            continue
        values = [row[i] for row in rows if row[i] is not None]
        if values and all(isinstance(v, (int, float)) for v in values):
            found.append(i)
    return found


def year_column(columns: list[str], rows: list[list]) -> int | None:
    """Index of a column holding school years (2019 or 2019-20), if there is one."""
    for i, name in enumerate(columns):
        if name.lower() in YEAR_COLUMNS:
            return i
    for i, _ in enumerate(columns):
        values = [row[i] for row in rows if row[i] is not None]
        if values and all(isinstance(v, str) and YEAR_LABEL.match(v) for v in values):
            return i
    return None


ANSWER_WORDS = ("change", "pct", "percent", "share", "rate", "growth", "gain", "loss", "difference")


def answer_measure(columns: list[str], measures: list[int]) -> int:
    """The measure a bar chart should show: the one the answer is about, not just the first number.

    A ranking such as "gained the most" returns start, end and change columns; plotting the start value would
    mislead (found in the demo screenshots, batch C). Prefer a change, percent, share or rate column, else the
    last numeric column, which is usually the computed answer.
    """
    for index in measures:
        if any(word in columns[index].lower() for word in ANSWER_WORDS):
            return index
    return measures[-1]


def choose_chart(columns: list[str], rows: list[list]) -> dict | None:
    """A chart spec or None.

    line  a year column, one or more measures, and at most one category column (for example a division)
    bar   one text category and the measure the answer is about, few enough rows to read; drawn
          horizontally in the result's own order (a ranking stays ranked)
    None  a single value, too many rows, or nothing to plot
    """
    if len(rows) < 2:
        return None
    measures = numeric_columns(columns, rows)
    if not measures:
        return None
    year = year_column(columns, rows)
    text_columns = [
        i
        for i, name in enumerate(columns)
        if i != year
        and i not in measures
        and name.lower() not in ID_COLUMNS
        and any(isinstance(row[i], str) for row in rows)
    ]
    if year is not None and len(rows) <= MAX_LINE_POINTS * max(1, len(text_columns)):
        if len(text_columns) == 0:
            return {"type": "line", "x": columns[year], "y": [columns[i] for i in measures], "color": None}
        if len(text_columns) == 1 and len({row[text_columns[0]] for row in rows}) <= 8:
            return {
                "type": "line",
                "x": columns[year],
                "y": [columns[measures[0]]],
                "color": columns[text_columns[0]],
            }
    if year is None and len(text_columns) == 1 and len(rows) <= MAX_BARS:
        measure = columns[answer_measure(columns, measures)]
        return {"type": "bar", "x": columns[text_columns[0]], "y": [measure], "color": None}
    return None


def preview(rows: list[list], limit: int, total: int | None = None) -> tuple[list[list], str]:
    """The first rows to show, and a note when there are more. total is the row count before any cap."""
    total = max(total or 0, len(rows))
    if total <= limit:
        return rows, ""
    return rows[:limit], f"Showing the first {limit} of {total} rows."


def friendly_column(name: str) -> str:
    """school_year_label -> School year label (for table headers)."""
    text = name.replace("_", " ").strip()
    return text[:1].upper() + text[1:]
