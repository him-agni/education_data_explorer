"""Turn Genie's result rows into something to show: typed values, a chart choice, a short table. Pure."""

from __future__ import annotations

import math
import re

NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
YEAR_LABEL = re.compile(r"^\d{4}-\d{2}$")
YEAR_COLUMNS = ("school_year", "year", "school_year_label", "period")  # period: a Census 5-year span
ID_COLUMNS = ("leaid", "ncessch", "state_fips", "grade_code", "race_code", "rank", "rnk")
MAX_LINE_POINTS = 40
MAX_BARS = 25
# Columns that describe another column's quality (Census reliability, a suspect ratio, Zillow coverage, a
# changed boundary) or its margin of error: shown in the table, never charted (v2 Phase 8)
QUALITY_SUFFIXES = ("_reliability", "_suspect", "_status", "_flag", "_changed")
MARGIN_SUFFIXES = ("_moe", "_se")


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
    places = {i for i, name in enumerate(columns) if name.lower() in LATITUDE_COLUMNS + LONGITUDE_COLUMNS}
    quality = {i for i, name in enumerate(columns) if name.lower().endswith(QUALITY_SUFFIXES)}
    margins = {i for i, name in enumerate(columns) if name.lower().endswith(MARGIN_SUFFIXES)}
    # coordinates go on the map; quality flags and margins of error stay in the table
    zips = {i for i, name in enumerate(columns) if name.lower() in ZIP_COLUMNS}  # a ZIP code is a label
    measures = [i for i in numeric_columns(columns, rows) if i not in places | quality | margins | zips]
    if not measures:
        return None
    year = year_column(columns, rows)
    label = None  # a ranking within one year (Phase 7): its year column is a label, not an axis
    if year is not None and len({row[year] for row in rows}) < 2:
        year, label = None, year
    text_columns = [
        i
        for i, name in enumerate(columns)
        if i not in (year, label)
        and i not in measures
        and i not in places | quality | margins
        and name.lower() not in ID_COLUMNS
        and (i in zips or any(isinstance(row[i], str) for row in rows))
        and len({row[i] for row in rows}) > 1  # one value throughout (one ZIP code, district) is no category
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


# Map view (v2 Phase 6): answers with school coordinates, or with ZIP codes placed at their ZIP area's center
# (app/zip_points.json, from the Census Gazetteer). Points outside this box are bad coordinates, not schools.
LATITUDE_COLUMNS = ("latitude", "lat")
LONGITUDE_COLUMNS = ("longitude", "lon", "lng", "long")
ZIP_COLUMNS = ("zcta", "zip", "zip_code", "zipcode", "zcta5")
DMV_BOX = {"lat": (36.0, 40.5), "lon": (-84.0, -74.5)}  # Virginia, Maryland and DC with room to spare
MAX_MAP_POINTS = 2000


def _find(columns: list[str], names: tuple[str, ...]) -> int | None:
    lowered = [c.lower() for c in columns]
    return next((lowered.index(n) for n in names if n in lowered), None)


def _in_box(lat, lon) -> bool:
    return (
        isinstance(lat, (int, float))
        and isinstance(lon, (int, float))
        and DMV_BOX["lat"][0] <= lat <= DMV_BOX["lat"][1]
        and DMV_BOX["lon"][0] <= lon <= DMV_BOX["lon"][1]
    )


def zip_text(value) -> str:
    text = str(value).strip()
    if text.endswith(".0"):  # a ZIP code typed as a number
        text = text[:-2]
    return text.zfill(5) if text.isdigit() and len(text) <= 5 else ""


def map_points(columns: list[str], rows: list[list], zip_points: dict) -> tuple[list[dict], int]:
    """(points, rows that could not be placed) for a map, or ([], 0) when the answer has no place column.

    Each point is {"lat", "lon", "label"}. Coordinates come first; without them, a ZIP code column is placed
    at its ZIP area's center. The label is the first other text column (a school or county name), else the
    ZIP code.
    """
    rows = typed_rows(rows)
    lat_i, lon_i = _find(columns, LATITUDE_COLUMNS), _find(columns, LONGITUDE_COLUMNS)
    zip_i = None if lat_i is not None and lon_i is not None else _find(columns, ZIP_COLUMNS)
    if zip_i is None and (lat_i is None or lon_i is None):
        return [], 0
    used = {lat_i, lon_i, zip_i}
    label_i = next(
        (
            i
            for i in range(len(columns))
            if i not in used and any(isinstance(row[i], str) and row[i].strip() for row in rows)
        ),
        None,
    )
    points, missing = [], 0
    for row in rows[:MAX_MAP_POINTS]:
        if zip_i is None:
            lat, lon = row[lat_i], row[lon_i]
            fallback = ""
        else:
            code = zip_text(row[zip_i])
            lat, lon = zip_points.get(code, (None, None))
            fallback = code
        if not _in_box(lat, lon):
            missing += 1
            continue
        label = row[label_i] if label_i is not None and row[label_i] not in (None, "") else fallback
        points.append({"lat": float(lat), "lon": float(lon), "label": str(label)})
    return points, missing + max(0, len(rows) - MAX_MAP_POINTS)


def map_view(points: list[dict]) -> dict:
    """Center and zoom that fit the points: zoom 11 for one place, down to 6 for all three states."""
    lats, lons = [p["lat"] for p in points], [p["lon"] for p in points]
    span = max(max(lats) - min(lats), max(lons) - min(lons), 0.02)
    zoom = max(5.5, min(11.0, round(math.log2(360 / span) - 1.5, 1)))
    return {"latitude": (min(lats) + max(lats)) / 2, "longitude": (min(lons) + max(lons)) / 2, "zoom": zoom}


def has_coordinates(columns: list[str]) -> bool:
    return _find(columns, LATITUDE_COLUMNS) is not None and _find(columns, LONGITUDE_COLUMNS) is not None
