"""Ask Genie one question and turn its reply into one plain result the app can show.

Kinds of result:
    answer   Genie ran SQL and it returned rows
    empty    Genie ran SQL and it returned no rows
    clarify  Genie asked a question back (for example "Richmond City or Richmond County?")
    message  Genie replied with text only (usually: the data does not cover that)
    error    Genie failed twice (it is retried once) or the call raised
    timeout  no reply within the time limit (not retried: it would double the wait)

parse_message is pure: it takes the Genie message and a function that fetches a query result, so tests can
feed it fake replies.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import timedelta

ASKING_PHRASES = ("please specify", "please clarify", "could you clarify", "can you clarify", "which one")


@dataclass
class GenieResult:
    kind: str
    text: str = ""
    sql: str = ""
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    conversation_id: str = ""
    message_id: str = ""
    latency_seconds: float = 0.0
    error: str = ""
    truncated: bool = False  # Genie's result was cut short, so the table is not the whole answer


def asks_back(text: str) -> bool:
    lowered = (text or "").lower()
    return "?" in lowered or any(phrase in lowered for phrase in ASKING_PHRASES)


def _status(message) -> str:
    status = getattr(message, "status", None)
    return getattr(status, "value", status) or ""


def parse_message(message, fetch_result) -> GenieResult:
    """GenieResult from a finished Genie message. fetch_result(attachment_id) -> (columns, rows)."""
    result = GenieResult(
        kind="message",
        conversation_id=getattr(message, "conversation_id", "") or "",
        message_id=getattr(message, "message_id", "") or "",
    )
    status = _status(message)
    if status != "COMPLETED":
        error = getattr(message, "error", None)
        result.kind = "error"
        result.error = f"Genie status {status or 'unknown'}" + (
            f": {getattr(error, 'error', error)}" if error else ""
        )
        return result

    texts = []
    for attachment in getattr(message, "attachments", None) or []:
        text = getattr(attachment, "text", None)
        if text is not None and getattr(text, "content", None):
            texts.append(text.content.strip())
        query = getattr(attachment, "query", None)
        if query is not None and getattr(query, "query", None) and not result.sql:
            result.sql = query.query
            if getattr(query, "description", None):
                texts.append(query.description.strip())
            fetched = fetch_result(attachment.attachment_id)
            result.columns, result.rows = fetched[0], fetched[1]
            result.truncated = bool(fetched[2]) if len(fetched) > 2 else False
        suggested = getattr(attachment, "suggested_questions", None)
        if suggested is not None and getattr(suggested, "questions", None):
            result.suggestions = [q for q in suggested.questions if q][:3]
    result.text = "\n\n".join(dict.fromkeys(t for t in texts if t))  # drop repeats, keep order

    if result.sql:
        result.kind = "answer" if result.rows else "empty"
    elif asks_back(result.text):
        result.kind = "clarify"
    return result


class GenieClient:
    """Thin wrapper over the SDK: one retry on failure, a time limit, and parsed results."""

    def __init__(self, workspace_client, space_id: str, timeout_seconds: int = 120, sleep=time.sleep):
        self.client = workspace_client
        self.space_id = space_id
        self.timeout = timedelta(seconds=timeout_seconds)
        self.sleep = sleep

    def _fetch(self, conversation_id: str, message_id: str):
        def fetch(attachment_id: str):
            response = self.client.genie.get_message_attachment_query_result(
                self.space_id, conversation_id, message_id, attachment_id
            )
            statement = response.statement_response
            if not statement:
                return [], []
            columns = []
            if statement.manifest and statement.manifest.schema and statement.manifest.schema.columns:
                columns = [c.name for c in statement.manifest.schema.columns]
            rows = (statement.result.data_array if statement.result else None) or []
            manifest = statement.manifest
            chunks = getattr(manifest, "total_chunk_count", None) or 1
            truncated = (
                bool(getattr(manifest, "truncated", False)) or chunks > 1
            )  # only the first chunk is here
            return columns, rows, truncated

        return fetch

    def _ask_once(self, question: str, conversation_id: str | None) -> GenieResult:
        if conversation_id:
            message = self.client.genie.create_message_and_wait(
                self.space_id, conversation_id, question, timeout=self.timeout
            )
        else:
            message = self.client.genie.start_conversation_and_wait(
                self.space_id, question, timeout=self.timeout
            )
        return parse_message(message, self._fetch(message.conversation_id, message.message_id))

    def ask(self, question: str, conversation_id: str | None = None) -> GenieResult:
        """Ask in a new conversation, or as a follow-up when conversation_id is given."""
        started = time.time()
        result = GenieResult(kind="error")
        for attempt in range(2):
            try:
                result = self._ask_once(question, conversation_id)
            except TimeoutError:
                result = GenieResult(kind="timeout", error="Genie did not reply in time")
                break
            except Exception as exc:  # noqa: BLE001 - shown to the user as a failed answer, then retried
                result = GenieResult(kind="error", error=f"{type(exc).__name__}: {exc}")
            if result.kind != "error":
                break
            if attempt == 0:
                self.sleep(2)
        result.latency_seconds = round(time.time() - started, 1)
        return result

    def send_feedback(self, conversation_id: str, message_id: str, positive: bool) -> None:
        """Pass the thumbs rating on to Genie too, so it shows in the space's own monitoring."""
        from databricks.sdk.service.dashboards import GenieFeedbackRating

        rating = GenieFeedbackRating.POSITIVE if positive else GenieFeedbackRating.NEGATIVE
        self.client.genie.send_message_feedback(self.space_id, conversation_id, message_id, rating)


# ---------------------------------------------------------------- expiring old conversations (D-035)


def conversations_to_expire(conversations, now_ms: int, days: int) -> list[str]:
    """IDs of conversations created more than `days` ago. Pure: conversations carry created_timestamp (ms)."""
    cutoff = now_ms - days * 86_400_000
    return [
        c.conversation_id
        for c in conversations
        if getattr(c, "created_timestamp", None) and int(c.created_timestamp) < cutoff
    ]


def expire_conversations(client, space_id: str, days: int, now=time.time) -> tuple[int, int]:
    """Delete this identity's Genie conversations older than `days`. Returns (checked, deleted).

    The app's conversations hold what people asked, so they follow the event log's retention. Genie lists only
    the caller's own conversations here, so this never touches anyone else's.
    """
    checked, old, token = 0, [], None
    while True:
        page = client.genie.list_conversations(space_id, page_size=100, page_token=token)
        conversations = page.conversations or []
        checked += len(conversations)
        old += conversations_to_expire(conversations, int(now() * 1000), days)
        token = page.next_page_token
        if not token or not conversations:
            break
    for conversation_id in old:
        client.genie.delete_conversation(space_id, conversation_id)
    return checked, len(old)
