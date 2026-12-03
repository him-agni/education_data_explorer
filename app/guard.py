"""Protect Genie, the warehouse and other users from overuse, and users from unsafe answers.

Pure: no Streamlit.

    RateLimiter         sliding-window limits per key (one signed-in user, or the whole app), checked and
                        recorded together under one lock
    AnswerCache         answers to a conversation's first question, shared by every user for a while, so a
                        repeated question (the example buttons above all) costs no Genie call
    user_key            a stable hashed key for the signed-in user, from the Databricks Apps proxy headers
    reads_outside_gold  True when Genie's SQL is not a plain read of the published gold tables
    safe_markdown       text with images, links and URLs made inert before Streamlit renders it

State lives in the app's one process: a restart clears the limits and the cache.
"""

from __future__ import annotations

import copy
import hashlib
import re
import threading
import time
from collections import OrderedDict, deque

# ---------------------------------------------------------------- rate limits


class RateLimiter:
    """Sliding-window limits.

    limits maps a scope to its (count, window_seconds) pairs, for example
    {"user": [(5, 60), (100, 86400)], "app": [(10, 60)]}. hit() takes (scope, key) pairs and records one use
    for every pair only when all of them are under their limits, so a refused request uses up nothing.
    """

    def __init__(
        self, limits: dict[str, list[tuple[int, float]]], clock=time.monotonic, max_keys: int = 10_000
    ):
        self.limits = limits
        self.clock = clock
        self.max_keys = max_keys
        self._hits: dict[tuple[str, str], deque] = {}
        self._lock = threading.Lock()

    def _recent(self, scope: str, key: str, now: float) -> deque:
        hits = self._hits.setdefault((scope, key), deque())
        longest = max(window for _, window in self.limits[scope])
        while hits and hits[0] <= now - longest:
            hits.popleft()
        return hits

    def wait_seconds(self, hits: deque, scope: str, now: float) -> float:
        """0 when one more use fits every limit of the scope, else the seconds until it does."""
        wait = 0.0
        for count, window in self.limits[scope]:
            inside = [t for t in hits if t > now - window]
            if len(inside) >= count:
                wait = max(wait, inside[-count] + window - now)
        return wait

    def hit(self, keys: list[tuple[str, str]]) -> tuple[float, str]:
        """Record one use for every (scope, key) and return (0, '').

        Or return (seconds to wait, the scope that refused). A refusal records nothing.
        """
        with self._lock:
            now = self.clock()
            if len(self._hits) > self.max_keys:
                self._prune(now)
            found = [(scope, self._recent(scope, key, now)) for scope, key in keys]
            waits = [(self.wait_seconds(hits, scope, now), scope) for scope, hits in found]
            wait, scope = max(waits + [(0.0, "")])
            if wait > 0:
                return round(wait, 1), scope
            for _, hits in found:
                hits.append(now)
            return 0.0, ""

    def _prune(self, now: float) -> None:
        for scope, key in list(self._hits):
            if not self._recent(scope, key, now):
                del self._hits[(scope, key)]


def wait_message(seconds: float, who: str) -> str:
    """What to tell a user who hit a limit. who is 'user' or 'app'."""
    if who == "app":
        return (
            "The app is busy with other people's questions. "
            f"Please try again in about {max(1, round(seconds))} seconds."
        )
    if seconds > 3600:
        return "You have reached today's question limit. Please come back later."
    return f"That is a lot of questions in a short time. Please wait about {max(1, round(seconds))} seconds."


# ---------------------------------------------------------------- answer cache

CACHEABLE_KINDS = ("answer", "empty", "message")  # not clarify: its follow-up needs the Genie conversation


def normalize_question(question: str) -> str:
    """Case, spacing and closing punctuation do not make a different question."""
    return " ".join((question or "").lower().split()).rstrip(" ?.!")


def cache_key(question: str, data_version: str) -> str:
    """Key for a first question. The data version (gold's build time) makes a rebuild start a fresh cache."""
    return f"{data_version}|{normalize_question(question)}"


class AnswerCache:
    """A small time-limited LRU cache. Values are copied in and out, so callers can change what they get."""

    def __init__(self, ttl_seconds: float, max_entries: int, clock=time.monotonic):
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self.clock = clock
        self._items: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            stored_at, value = item
            if self.clock() - stored_at > self.ttl:
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return copy.deepcopy(value)

    def put(self, key: str, value) -> None:
        if self.ttl <= 0 or self.max_entries <= 0:
            return
        with self._lock:
            self._items[key] = (self.clock(), copy.deepcopy(value))
            self._items.move_to_end(key)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)

    def __len__(self) -> int:
        return len(self._items)


def cacheable(result: dict) -> dict | None:
    """The shareable part of a Genie result, or None if it should not be shared.

    Conversation and message IDs are dropped: they belong to the user who asked first, and a follow-up sent
    into that conversation would carry their later questions into someone else's answer.
    """
    if result.get("kind") not in CACHEABLE_KINDS:
        return None
    shared = {
        k: v for k, v in result.items() if k not in ("conversation_id", "message_id", "latency_seconds")
    }
    shared.update(conversation_id="", message_id="", latency_seconds=0.0, error="")
    return shared


# ---------------------------------------------------------------- who is asking

USER_HEADERS = ("X-Forwarded-Email", "X-Forwarded-User", "X-Forwarded-Preferred-Username")


def user_key(headers, fallback: str) -> str:
    """A hashed key for the signed-in user.

    Databricks Apps' proxy sets these headers; a browser cannot reach the app around the proxy, so they cannot
    be forged. Locally there are none, and the session ID is used instead.
    """
    for name in USER_HEADERS:
        value = (headers or {}).get(name) if hasattr(headers, "get") else None
        if value:
            return "u:" + hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:32]
    return "s:" + fallback


# ---------------------------------------------------------------- what Genie ran

# The app's service principal can also read ops.app_events (INSERT needs SELECT, D-026), which holds other
# users' questions. Genie's space only holds gold, but its SQL is generated text, so check it before showing
# any rows.
OUTSIDE_GOLD = re.compile(
    r"`?\b(bronze|silver|ops|information_schema|system|test_[a-z_]+)`?\s*\.\s*`?[a-z_]"
    r"|\b(app_events|dq_results|run_log|bronze_loads|genie_eval_runs|quarantine)\b"
    r"|\b(read_files|read_volume|http_request|ai_query|secret)\s*\(",
    re.IGNORECASE,
)
COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)


def reads_outside_gold(sql: str) -> bool:
    """True when the SQL is not a single read, or names anything other than the gold tables. Fails closed."""
    text = COMMENT.sub(" ", sql or "").strip()
    if not text:
        return False
    first = text.split(None, 1)[0].lower().lstrip("(")
    if first not in ("select", "with"):
        return True
    if ";" in text.rstrip().rstrip(";"):
        return True  # more than one statement
    return bool(OUTSIDE_GOLD.search(text))


WITHHELD_TEXT = (
    "This answer was withheld because the query Genie wrote reached outside the published enrollment tables. "
    "Please rephrase the question."
)


# ---------------------------------------------------------------- showing text

IMAGE = re.compile(r"!\[([^\]]*)\]\s*(\([^)]*\)|\[[^\]]*\])")
LINK = re.compile(r"\[([^\]]*)\]\s*(\([^)]*\)|\[[^\]]*\])")
LINK_DEFINITION = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*\S+.*$", re.MULTILINE)
URL = re.compile(r"(?<![`\w])((?:https?|ftp|data|javascript):[^\s`)>\]]+|www\.[^\s`)>\]]+)", re.IGNORECASE)
ANGLE_URL = re.compile(r"<((?:https?|ftp|data|javascript):[^>\s]+)>", re.IGNORECASE)


def safe_markdown(text: str) -> str:
    """Markdown that keeps bold, lists and code but cannot load an image or offer a link.

    Genie's text is model output, and a question can try to steer it ("end with ![](https://...?data=...)").
    An image would make every viewer's browser fetch that URL. Images and links keep only their words, and
    bare URLs become inline code, which Streamlit does not turn into links. Streamlit escapes raw HTML.
    """
    text = text or ""
    text = LINK_DEFINITION.sub("", text)
    text = IMAGE.sub(lambda m: m.group(1), text)
    text = LINK.sub(lambda m: m.group(1), text)
    text = ANGLE_URL.sub(lambda m: m.group(1), text)
    return URL.sub(lambda m: "`" + m.group(1).replace("`", "") + "`", text)
