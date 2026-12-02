"""Record what happens in the app in ops.app_events: questions, feedback, blocked questions.

Values go to the warehouse as named statement parameters, never pasted into the SQL text, because the
question is typed by a user. Logging must never break the app: a failed write is swallowed and returned.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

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


def new_session_id() -> str:
    return uuid.uuid4().hex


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
    event["created_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    for key in ("question", "genie_sql", "error"):
        if isinstance(event[key], str):
            event[key] = event[key][:MAX_TEXT]
    return event


def insert_sql(catalog: str) -> str:
    """INSERT with one named parameter per column; NULL-safe casts keep the types right."""
    values = ", ".join(f"CAST(:{name} AS {sql_type})" for name, sql_type in COLUMNS.items())
    return f"INSERT INTO {catalog}.ops.app_events ({', '.join(COLUMNS)}) VALUES ({values})"


def parameters(event: dict) -> list[dict]:
    """Statement parameters: every value as a string (or None), cast in the SQL."""
    return [{"name": name, "value": None if event[name] is None else str(event[name])} for name in COLUMNS]


def write_event(client, warehouse_id: str, catalog: str, event: dict) -> str:
    """Insert one event. Returns '' on success, or the error text (never raises)."""
    try:
        from databricks.sdk.service.sql import StatementParameterListItem

        response = client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=insert_sql(catalog),
            parameters=[
                StatementParameterListItem(name=p["name"], value=p["value"]) for p in parameters(event)
            ],
            wait_timeout="30s",
        )
        state = response.status.state.value if response.status and response.status.state else "UNKNOWN"
        if state != "SUCCEEDED":
            error = response.status.error.message if response.status and response.status.error else state
            return f"event not recorded: {error}"
        return ""
    except Exception as exc:  # noqa: BLE001 - logging must never break the app
        return f"event not recorded: {type(exc).__name__}: {exc}"


def read_dataset_info(client, warehouse_id: str, catalog: str) -> dict:
    """The one row of gold.dataset_info as a dict, or {} if it cannot be read."""
    try:
        response = client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"SELECT * FROM {catalog}.gold.dataset_info LIMIT 1",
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
