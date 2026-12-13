"""Protect Genie, the warehouse and other users from overuse, and users from unsafe answers.

Pure: no Streamlit.

    RateLimiter         sliding-window limits per key (one signed-in user, or the whole app), checked and
                        recorded together under one lock
    AnswerCache         answers to a conversation's first question, shared by every user for a while, so a
                        repeated question (the example buttons above all) costs no Genie call
    user_key            a stable hashed key for the signed-in user, from the Databricks Apps proxy headers
    query_problem       why Genie's SQL may not be shown: not a single read, or a table outside the allow-list
    plain_text          Genie's text for st.text (no Markdown or HTML is ever rendered)
    escape_markdown     a button label that renders as literal characters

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


def cache_key(question: str, data_version: str, scope: str = "") -> str:
    """Key for a first question. The data version (gold's build time) makes a rebuild start a fresh cache;
    the picked scope (v2 Phase 6) keeps "Maryland" and "Virginia" answers to the same words apart."""
    return f"{data_version}|{scope}|{normalize_question(question)}"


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

# What this check is, and is not (D-034). The security boundary is the app identity's Unity Catalog grants:
# Genie runs the query before the app sees it, so this check cannot stop a query from running. It decides what
# the app shows: rows appear only when every table the query reads is one of the published Genie tables (an
# allow-list), or a name the query itself defines with WITH. Anything else is withheld: other catalogs and
# schemas, table functions such as read_files(...) and range(...), and file paths such as csv.`/Volumes/...`.
COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
STRING = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"")
TOKEN = re.compile(r"`[^`]*`|[A-Za-z_][\w$]*|\d+(?:\.\d+)?|\S")
FROM_INSIDE = {
    "extract",
    "trim",
    "substring",
    "substr",
    "overlay",
    "position",
}  # FROM inside these is not a table
AFTER_TABLE = {  # words that end a table reference instead of being its alias
    "where", "group", "order", "join", "left", "right", "inner", "full", "outer", "cross", "on", "using",
    "limit", "union", "except", "intersect", "minus", "having", "window", "qualify", "lateral", "pivot",
    "unpivot", "natural", "semi", "anti", "select", "with", "tablesample", "cluster", "distribute", "sort",
}  # fmt: skip
DENIED_FUNCTIONS = re.compile(
    r"\b(read_files|read_volume|http_request|ai_query|secret|try_secret)\s*\(", re.I
)
CTE_NAME = re.compile(
    r"(?:\bWITH\s+(?:RECURSIVE\s+)?|,)\s*`?([A-Za-z_]\w*)`?\s*(?:\([^()]*\))?\s+AS\s*\(", re.I
)


def _identifier_tokens(text: str) -> list[str]:
    """Tokens, with dotted names (catalog.schema.table, csv.`/path`) joined into one token."""
    raw = TOKEN.findall(text)
    out: list[str] = []
    i = 0
    while i < len(raw):
        token = raw[i]
        while (
            i + 2 < len(raw) and raw[i + 1] == "." and _is_name(raw[i + 2]) and _is_name(token.split(".")[-1])
        ):
            token = f"{token}.{raw[i + 2]}"
            i += 2
        out.append(token)
        i += 1
    return out


def _is_name(token: str) -> bool:
    return token.startswith("`") or token[:1].isalpha() or token[:1] == "_"


def _normalize(name: str) -> str:
    return ".".join(part.strip("`").strip().lower() for part in name.split("."))


def tables_read(sql: str) -> tuple[set[str], list[str]]:
    """(tables the query reads, problems found). Pure: unit-tested, and run over all SQL Genie has written."""
    text = STRING.sub("''", COMMENT.sub(" ", sql or ""))
    problems = []
    if DENIED_FUNCTIONS.search(text):
        problems.append("calls a file, network or secret function")
    if re.search(r"`\s*/|://", text):
        problems.append("names a file path")
    tokens = _identifier_tokens(text)
    openers: list[str] = []  # the token before each open parenthesis
    tables: set[str] = set()
    i = 0
    while i < len(tokens):
        token, lower = tokens[i], tokens[i].lower()
        if token == "(":
            openers.append(tokens[i - 1].lower() if i else "")
        elif token == ")" and openers:
            openers.pop()
        elif lower in ("from", "join") and not (openers and openers[-1] in FROM_INSIDE):
            in_from_list = lower == "from"
            while i + 1 < len(tokens):
                name = tokens[i + 1]
                if name == "(" or name.lower() == "values":
                    break  # a subquery or inline VALUES: read on as usual
                if not _is_name(name):
                    problems.append(f"unexpected {name!r} after {lower.upper()}")
                    break
                if i + 2 < len(tokens) and tokens[i + 2] == "(":
                    problems.append(f"reads from the function {name}(...)")
                tables.add(_normalize(name))
                i += 1
                if i + 1 < len(tokens) and tokens[i + 1].lower() == "as":  # alias
                    i += 2
                elif (
                    i + 1 < len(tokens)
                    and _is_name(tokens[i + 1])
                    and tokens[i + 1].lower() not in AFTER_TABLE
                ):
                    i += 1
                if not (in_from_list and i + 1 < len(tokens) and tokens[i + 1] == ","):
                    break
                i += 1  # a comma-separated FROM list: read the next table too
        i += 1
    return tables, problems


def query_problem(sql: str, allowed: set[str]) -> str:
    """'' when Genie's SQL may be shown, else the reason to withhold it. allowed holds lowercase
    catalog.schema.table names; schema.table is accepted for them too (the session catalog). Fails closed."""
    text = COMMENT.sub(" ", sql or "").strip()
    if not text:
        return ""
    first = text.split(None, 1)[0].lower().lstrip("(")
    if first not in ("select", "with"):
        return f"not a read query (starts with {first.upper()})"
    if ";" in STRING.sub("''", text).rstrip().rstrip(";"):
        return "more than one statement"
    tables, problems = tables_read(text)
    if problems:
        return problems[0]
    short = {name.split(".", 1)[1] for name in allowed if name.count(".") == 2}
    ctes = {name.lower() for name in CTE_NAME.findall(STRING.sub("''", text))}
    outside = sorted(t for t in tables if t not in allowed and t not in short and t not in ctes)
    return f"reads {', '.join(outside)}, which is not a published table" if outside else ""


def reads_outside_gold(sql: str, allowed: set[str]) -> bool:
    """True when the rows of this SQL must not be shown (see query_problem)."""
    return bool(query_problem(sql, allowed))


WITHHELD_TEXT = (
    "This answer was withheld because the query Genie wrote reached outside the published enrollment tables. "
    "Please rephrase the question."
)


# ---------------------------------------------------------------- showing text

# Genie's text and the user's question are model output and user input. They are shown with st.text, which
# parses no Markdown or HTML, so no image, link or URL in them can ever be rendered or fetched (D-034; this
# replaced a regex sanitiser that an outside review got past with nested brackets). Only bold markers are
# dropped first, so Genie's **17.22%** reads as 17.22%. Button labels always parse Markdown (images included),
# so suggestion labels are escaped character by character instead.
EMPHASIS = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", re.DOTALL)
MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~:$&])")


def plain_text(text: str) -> str:
    """Text for st.text: bold markers dropped, nothing else changed."""
    return EMPHASIS.sub(r"\2", text or "")


def escape_markdown(text: str) -> str:
    """Every Markdown-special character backslash-escaped, so a label renders as the literal characters."""
    return MARKDOWN_SPECIAL.sub(r"\\\1", text or "")
