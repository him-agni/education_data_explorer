"""Record what happens in the app: questions, feedback, blocked questions.

Each event is one small sealed file in a Volume (EVENTS_VOLUME/<YYYY-MM-DD>/<event_id>.enc): JSON encrypted
with a public key, so only the pipeline can open it (sealed.py, D-035). The app has no
access to the ops.app_events table. Unity Catalog needs READ VOLUME to write a file, so the app can read the
files still waiting in the volume: at most about two days, because the daily ops-maintenance job loads them
into ops.app_events and removes them (D-032). Genie SQL that reads files is withheld by guard.py.

Email addresses and phone numbers are removed from the question before it is stored: people sometimes type
them, and the log is kept for 90 days. Logging must never break the app: a failed write is returned, not
raised.
"""

from __future__ import annotations

import io
import json
import re
import uuid
from datetime import UTC, datetime

COLUMNS = {  # column -> SQL type, in table order
    "event_id": "STRING",
    "session_id": "STRING",
    "event_type": "STRING",
    "created_at": "TIMESTAMP",
    "question": "STRING",
    "outcome": "STRING",
    "latency_seconds": "DOUBLE",
    "row_count": "INT",
    "genie_sql": "STRING",
    "rating": "STRING",
    "conversation_id": "STRING",
    "message_id": "STRING",
    "error": "STRING",
}
MAX_TEXT = 4000
STREET_WORDS = (
    "street|st|avenue|ave|road|rd|drive|dr|lane|ln|court|ct|boulevard|blvd|way|place|pl|circle|cir|parkway|pkwy|"
    "highway|hwy|terrace|ter|trail|trl"
)
# (pattern, replacement), applied in order. Hygiene, not anonymisation: names and free-form details are not
# caught (D-034), which is why the app asks people not to type them.
REDACTIONS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[id number]"),
    (re.compile(r"(?<![\w-])(?:\+?1[ .-]?)?(?:\(\d{3}\)\s?|\d{3}[ .-])\d{3}[ .-]\d{4}\b"), "[phone]"),
    (re.compile(r"(?<![\w+])\+\d[\d .()-]{6,18}\d\b"), "[phone]"),  # international, +44 20 7946 0958
    (re.compile(r"(?<![\w-])[2-9]\d{2}[2-9]\d{6}(?![\w-])"), "[phone]"),  # US, 10 digits with no separators
    (re.compile(r"(?<![\w-])\d{9}(?![\w-])"), "[id number]"),  # SSN-shaped, 9 digits (school IDs have 12)
    (
        re.compile(rf"\b\d{{1,6}}\s+(?:[A-Za-z0-9.'-]+\s+){{1,4}}(?:{STREET_WORDS})\b\.?", re.IGNORECASE),
        "[street address]",
    ),
]


def new_session_id() -> str:
    return uuid.uuid4().hex


def redact(text):
    """Text with email addresses, phone numbers and SSN-shaped numbers replaced. Non-text comes back as is."""
    if not isinstance(text, str):
        return text
    for pattern, replacement in REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def build_event(session_id: str, event_type: str, **fields) -> dict:
    """A complete event row. Unknown fields are refused, missing ones are None."""
    unknown = set(fields) - set(COLUMNS)
    if unknown:
        raise ValueError(f"unknown event fields: {sorted(unknown)}")
    event = dict.fromkeys(COLUMNS)
    event.update(fields)
    event["event_id"] = uuid.uuid4().hex
    event["session_id"] = session_id
    event["event_type"] = event_type
    event["created_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    for key in ("question", "genie_sql", "error"):
        if isinstance(event[key], str):
            event[key] = redact(event[key])[:MAX_TEXT]
    return event


def event_path(volume: str, event: dict) -> str:
    """Where one event's file goes: a folder per UTC day. Sealed files end in .enc (D-035)."""
    return f"{volume.rstrip('/')}/{event['created_at'][:10]}/{event['event_id']}.enc"


def event_json(event: dict) -> bytes:
    return (json.dumps({name: event[name] for name in COLUMNS}, sort_keys=True) + chr(10)).encode("utf-8")


def write_event(client, volume: str, event: dict, public_key_pem: bytes) -> str:
    """Write one sealed event file. Returns '' on success, or the error text (never raises).

    Without the public key nothing is written: an unsealed file would be readable by the app itself (D-035).
    """
    if not public_key_pem:
        return "event not recorded: no public key (app/event_public_key.pem)"
    try:
        import sealed

        blob = sealed.seal(event_json(event), public_key_pem)
        client.files.upload(event_path(volume, event), io.BytesIO(blob), overwrite=False)
        return ""
    except Exception as exc:  # noqa: BLE001 - logging must never break the app
        return f"event not recorded: {type(exc).__name__}: {exc}"


def read_dataset_info(client, warehouse_id: str, catalog: str, schema: str = "gold") -> dict:
    """The one row of <schema>.dataset_info as a dict, or {} if it cannot be read."""
    try:
        response = client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"SELECT * FROM {catalog}.{schema}.dataset_info LIMIT 1",
            wait_timeout="30s",
        )
        columns = [c.name for c in response.manifest.schema.columns]
        rows = response.result.data_array if response.result else None
        return dict(zip(columns, rows[0], strict=True)) if rows else {}
    except Exception:  # noqa: BLE001 - the page still works without the "data as of" line
        return {}


def data_as_of(info: dict) -> str:
    """One line for the page: coverage and freshness, or '' when unknown."""
    if not info:
        return ""
    parts = []
    if info.get("first_school_year_label") and info.get("latest_school_year_label"):
        parts.append(f"School years {info['first_school_year_label']} to {info['latest_school_year_label']}")
    if info.get("source_pulled_on"):
        parts.append(f"data as of {info['source_pulled_on']} (pulled from the Urban Institute)")
    return ", ".join(parts)
