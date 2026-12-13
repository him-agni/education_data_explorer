"""Ask the benchmark questions through the Genie API, score each answer and record it in ops.genie_eval_runs.

Scoring (pure functions, unit-tested in tests/test_run_eval.py; the reasons are in D-024):
  answer          Genie's result rows must match the gold SQL's rows: same number of rows, and the required
                  columns (eval/required_columns.json, default: all gold columns) found in Genie's result with
                  the same values. Row order, column names and extra columns do not matter. Numbers are
                  compared after rounding to 1 decimal (half up, as SQL ROUND does); a school-year label such
                  as 2019-20 equals 2019.
  ask to clarify  pass when Genie asks a question back and returns no numbers.
  decline         pass when Genie runs no SQL, or its SQL returns no rows.

Usage:
    python eval/run_eval.py --label baseline-comments-only --sections tables
    python eval/run_eval.py --label add-instructions --sections tables,instructions --only g04,g13
    python eval/run_eval.py --split test --final --label final      # held-out split, once, at the end
    python eval/run_eval.py --schema-prefix v2_ --questions eval/questions_dmv.csv --label ... --sections ...
With --schema-prefix the run asks the build space (genie_space.py deploy --schema-prefix), runs gold SQL on
<prefix>gold and records in <prefix>ops.
The --sections value only records what is deployed; deploy it first with scripts/genie_space.py.
"""

from __future__ import annotations

import argparse
import collections
import csv
import decimal
import hashlib
import io
import itertools
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from datetime import UTC, datetime

EVAL_DIR = pathlib.Path(__file__).resolve().parent
REPO = EVAL_DIR.parent
sys.path.insert(0, str(REPO / "scripts"))

QUESTIONS_CSV = EVAL_DIR / "questions.csv"
REQUIRED_JSON = EVAL_DIR / "required_columns.json"
RUNS_DIR = EVAL_DIR / "runs"
TABLE_SQL = REPO / "sql" / "ops" / "020_genie_eval_runs.sql"
SPACE_JSON = REPO / "genie" / "space.json"
MIN_SECONDS_BETWEEN_QUESTIONS = 13.0  # stay under Genie's API rate limit (about 5 questions a minute)
MAX_COMBINATIONS = 5000
YEAR_LABEL = re.compile(r"^(\d{4})-\d{2}$")
NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


# ---------------------------------------------------------------- value matching


def normalize_value(value):
    """Comparable form of one result cell (results arrive as strings or None)."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    label = YEAR_LABEL.match(text)
    if label:
        return float(label.group(1))
    if NUMBER.match(text.replace(",", "")):
        # half up from the exact text, as SQL ROUND does: Python round() on a float makes 1.65 into 1.6
        # while Genie's ROUND(x, 1) shows 1.7 (v2 Phase 5)
        exact = decimal.Decimal(text.replace(",", ""))
        try:
            exact = exact.quantize(decimal.Decimal("0.1"), rounding=decimal.ROUND_HALF_UP)
        except decimal.InvalidOperation:  # too many digits to quantize: already a whole number
            pass
        return float(exact) + 0.0  # + 0.0 turns -0.0 into 0.0
    return text.lower()


def _column(rows, index):
    return [row[index] for row in rows]


def _sort_key(value):
    return (value is None, isinstance(value, str), value if value is not None else 0)


TOP_N = re.compile(r"ORDER\s+BY[^()]*\bLIMIT\s+(\d+)\s*;?\s*$", re.IGNORECASE)


def is_ranked(gold_sql: str) -> bool:
    """True when the gold query ends in ORDER BY ... LIMIT n with n >= 2: a top-n list, where order counts."""
    match = TOP_N.search(" ".join((gold_sql or "").split()))
    return bool(match) and int(match.group(1)) >= 2


def match_rows(gold_rows, gold_columns, genie_rows, required_sets, ordered=False) -> tuple[bool, str, str]:
    """(passed, failure_tag, detail) for an answerable question.

    ordered: the rows must also come in the gold order (top-n rankings). Otherwise row order does not matter.
    """
    if len(gold_rows) != len(genie_rows):
        return False, "row_count", f"Genie returned {len(genie_rows)} rows, expected {len(gold_rows)}"
    gold = [[normalize_value(v) for v in row] for row in gold_rows]
    genie = [[normalize_value(v) for v in row] for row in genie_rows]
    width = len(genie[0]) if genie else 0
    genie_columns = {c: sorted(_column(genie, c), key=_sort_key) for c in range(width)}

    reasons = []
    for required in required_sets:
        missing = [name for name in required if name not in gold_columns]
        if missing:
            raise ValueError(f"required columns not in the gold result: {missing}")
        indexes = [gold_columns.index(name) for name in required]
        candidates = []
        for index in indexes:
            wanted = sorted(_column(gold, index), key=_sort_key)
            candidates.append([c for c, values in genie_columns.items() if values == wanted])
        unmatched = [gold_columns[i] for i, c in zip(indexes, candidates, strict=True) if not c]
        if unmatched:
            reasons.append(f"no Genie column matches {', '.join(unmatched)}")
            continue
        expected = collections.Counter(tuple(row[i] for i in indexes) for row in gold)
        expected_order = [tuple(row[i] for i in indexes) for row in gold]
        wrong_order = False
        for combo in itertools.islice(itertools.product(*candidates), MAX_COMBINATIONS):
            got = [tuple(row[c] for c in combo) for row in genie]
            if collections.Counter(got) == expected:
                if ordered and got != expected_order:
                    wrong_order = True
                    continue
                return True, "", f"matched columns {', '.join(required)}" + (" in order" if ordered else "")
        if wrong_order:
            return False, "order", f"columns {', '.join(required)} hold the right values in the wrong order"
        reasons.append(f"columns {', '.join(required)} match one by one but not row by row")
    if not gold_rows:
        return True, "", "both results are empty"
    return False, "values", "; ".join(reasons)


def required_for(question_id: str, group: str, gold_columns: list[str], required: dict) -> list[list[str]]:
    return required.get(question_id) or required.get(group) or [list(gold_columns)]


# ---------------------------------------------------------------- behavior scoring


def has_numbers(rows) -> bool:
    return any(isinstance(normalize_value(v), float) for row in rows for v in row)


YEAR_IN_TEXT = re.compile(r"\b(?:19|20)\d{2}(?:-\d{2})?\b")  # 2024 or 2015-16
NUMBER_IN_TEXT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def stated_numbers(text: str, question: str = "") -> list[str]:
    """Numbers a reply states in words, other than years, school-year labels and numbers of the question.

    A decline or a clarifying question should state none: "The average class size is 25 students." is an
    invented answer, not a decline (found by an outside review, 2026-12-03). Repeating a number the user
    gave, such as the ZIP code in "What will home values in ZIP code 22201 be in 2030?", claims nothing
    (v2 Phase 5).
    """
    asked = set(NUMBER_IN_TEXT.findall(question or ""))
    return [n for n in NUMBER_IN_TEXT.findall(YEAR_IN_TEXT.sub(" ", text or "")) if n not in asked]


ASKING_PHRASES = ("please specify", "please clarify", "could you clarify", "can you clarify", "which one")


def asks_back(text: str) -> bool:
    """True when the reply asks the user something: a question mark, or a request such as "please specify"."""
    lowered = (text or "").lower()
    return "?" in lowered or any(phrase in lowered for phrase in ASKING_PHRASES)


def score(
    expected: str,
    reply: dict,
    gold_rows=None,
    gold_columns=None,
    required_sets=None,
    ordered=False,
    question="",
):
    """(outcome, failure_tag, detail). reply holds status, sql, text and rows from Genie; question is what was
    asked (numbers it contains are not claims)."""
    if reply.get("error") or reply.get("status") not in (None, "COMPLETED"):
        return "fail", "error", reply.get("error") or f"Genie status {reply.get('status')}"
    rows = reply.get("rows") or []
    sql = reply.get("sql")
    claimed = stated_numbers(reply.get("text"), question)
    if expected == "decline":
        if sql and rows:
            return "fail", "answered_instead_of_declining", f"returned {len(rows)} rows instead of declining"
        if claimed:
            return (
                "fail",
                "answered_instead_of_declining",
                f"stated numbers instead of declining: {claimed[:3]}",
            )
        return "pass", "", "declined (no SQL or no rows, and no numbers stated)"
    if expected == "ask to clarify":
        if asks_back(reply.get("text")) and not has_numbers(rows) and not claimed:
            return "pass", "", "asked a clarifying question"
        if not reply.get("text") and not rows:
            return "fail", "did_not_clarify", "empty reply: no question back, no text and no rows"
        return (
            "fail",
            "did_not_clarify",
            "answered (rows or stated numbers) instead of only asking which one was meant",
        )
    if not sql:
        if asks_back(reply.get("text")):
            return "fail", "asked_clarification", "asked a question back instead of answering"
        return "fail", "no_sql", "no query was run"
    passed, tag, detail = match_rows(gold_rows, gold_columns, rows, required_sets, ordered)
    return ("pass" if passed else "fail"), tag, detail


# ---------------------------------------------------------------- Genie and warehouse


def ask_genie(client, space_id: str, question: str) -> dict:
    """Send one question in a new conversation. Returns status, sql, text, rows, latency, conversation_id."""
    started = time.time()
    reply = {"status": None, "sql": None, "text": None, "rows": [], "conversation_id": None, "error": None}
    try:
        message = client.genie.start_conversation_and_wait(space_id, question)
        reply["conversation_id"] = message.conversation_id
        reply["status"] = message.status.value if message.status else None
        texts = []
        for attachment in message.attachments or []:
            if attachment.text and attachment.text.content:
                texts.append(attachment.text.content.strip())
            if attachment.query and attachment.query.query and reply["sql"] is None:
                reply["sql"] = attachment.query.query
                result = client.genie.get_message_attachment_query_result(
                    space_id, message.conversation_id, message.message_id, attachment.attachment_id
                )
                statement = result.statement_response
                if statement and statement.result and statement.result.data_array:
                    reply["rows"] = statement.result.data_array
        reply["text"] = "\n".join(texts) or None
    except Exception as exc:  # noqa: BLE001 - one failed question must not stop the run
        reply["error"] = f"{type(exc).__name__}: {exc}"
    reply["latency"] = round(time.time() - started, 1)
    return reply


def gold_result(client, warehouse_id: str, catalog: str, sql: str) -> tuple[list[str], list[list]]:
    import run_sql

    response = run_sql.run_statement(client, warehouse_id, catalog, sql)
    columns = [c.name for c in response.manifest.schema.columns]
    return columns, run_sql.all_rows(client, response)


def git_commit() -> str:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "genie"], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()
        return commit + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


# ---------------------------------------------------------------- main


def build_artifact(run_id, label, commit, space, serialized_space, space_sha, records, full_replies):
    """(artifact bytes, sha256): the whole run, complete and canonical (D-035).

    The table keeps at most 20 rows per answer; the artifact keeps everything, plus the deployed space, so any
    reported number can be re-derived and re-scored later without asking Genie again.
    """
    document = {
        "eval_run_id": run_id,
        "run_label": label,
        "git_commit": commit,
        "space_id": space.space_id,
        "space_sha256": space_sha,
        "serialized_space": serialized_space,
        "records": records,
        "replies": full_replies,
    }
    data = json.dumps(document, sort_keys=True, indent=1, default=str).encode("utf-8")
    return data, hashlib.sha256(data).hexdigest()


def select_rows(rows: list[dict], split: str, only: str | None) -> list[dict]:
    chosen = [r for r in rows if split == "all" or r["split"] == split]
    if only:
        wanted = {item.strip() for item in only.split(",") if item.strip()}
        chosen = [r for r in chosen if r["group"] in wanted or r["id"] in wanted]
    return chosen


def rescore_behavior(records: list[dict]) -> list[tuple[str, str, str]]:
    """Re-score the clarify and decline rows of a stored run (they need only Genie's text and rows).

    Answer rows are left alone: their stored rows are cut at 20, too few to re-score fairly.
    Returns (question_id, old outcome, new outcome) for every row whose outcome changed; records are updated.
    """
    changed = []
    for record in records:
        if record["expected"] not in ("decline", "ask to clarify"):
            continue
        reply = {
            "status": None if record["genie_status"] == "ERROR" else record["genie_status"],
            "error": record["detail"] if record["genie_status"] == "ERROR" else None,
            "sql": record["genie_sql"],
            "text": record["genie_text"],
            "rows": json.loads(record["genie_rows"] or "[]"),
        }
        outcome, tag, detail = score(record["expected"], reply, question=record.get("question", ""))
        if outcome != record["outcome"]:
            changed.append((record["question_id"], record["outcome"], outcome))
            record.update(outcome=outcome, failure_tag=tag or None, detail=detail + " (re-scored)")
    return changed


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    import genie_space
    import ops_log
    import run_sql

    parser = argparse.ArgumentParser(description="Run the Genie benchmark.")
    parser.add_argument("--label", required=True, help="what this run tests, e.g. baseline-comments-only")
    parser.add_argument("--sections", required=True, help="sections currently deployed (recorded only)")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    parser.add_argument("--final", action="store_true", help="required for the held-out test split")
    parser.add_argument("--only", default=None, help="comma list of groups or question IDs")
    parser.add_argument(
        "--questions",
        type=pathlib.Path,
        default=QUESTIONS_CSV,
        help="benchmark file (questions_v2.csv: batch C)",
    )
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--no-record", action="store_true", help="do not write ops.genie_eval_runs")
    parser.add_argument(
        "--schema-prefix",
        type=run_sql.schema_prefix,
        default="",
        help="v2_: ask the v2 build space, gold SQL on v2_gold, record in v2_ops",
    )
    args = parser.parse_args(argv)
    if args.split in ("test", "all") and not args.final:
        print("The test split is held out. Run it once, at the end, with --final.", file=sys.stderr)
        return 1

    rows = select_rows(list(csv.DictReader(args.questions.open(encoding="utf-8"))), args.split, args.only)
    required = {k: v for k, v in json.loads(REQUIRED_JSON.read_text(encoding="utf-8")).items() if k[0] != "_"}
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)
    prefix = args.schema_prefix
    title = genie_space.space_title(json.loads(SPACE_JSON.read_text(encoding="utf-8")), prefix)
    space = genie_space.find_space(client, title)
    if space is None:
        print(f"no Genie space titled {title!r}; deploy it first", file=sys.stderr)
        return 1

    eval_run_id = "eval-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    commit = git_commit()
    serialized_space = (
        client.genie.get_space(space.space_id, include_serialized_space=True).serialized_space or ""
    )
    space_sha = hashlib.sha256(serialized_space.encode("utf-8")).hexdigest()  # the space exactly as deployed
    full_replies = {}
    print(f"{eval_run_id}: {len(rows)} questions, split {args.split}, label {args.label!r}, commit {commit}")
    gold_cache: dict[str, tuple] = {}
    records, last_start = [], 0.0
    for row in rows:
        gold_columns = gold_rows = required_sets = None
        if row["expected"] == "answer":
            if row["gold_sql"] not in gold_cache:
                gold_cache[row["gold_sql"]] = gold_result(
                    client, warehouse_id, args.catalog, run_sql.redirect(row["gold_sql"], prefix)
                )
            gold_columns, gold_rows = gold_cache[row["gold_sql"]]
            required_sets = required_for(row["id"], row["group"], gold_columns, required)

        wait = MIN_SECONDS_BETWEEN_QUESTIONS - (time.time() - last_start)
        if wait > 0:
            time.sleep(wait)
        last_start = time.time()
        asked_at = datetime.now(UTC).replace(tzinfo=None)
        reply = ask_genie(client, space.space_id, row["question"])
        full_replies[row["id"]] = {"reply": reply, "gold_columns": gold_columns, "gold_rows": gold_rows}
        ordered = row["expected"] == "answer" and is_ranked(row["gold_sql"])
        outcome, tag, detail = score(
            row["expected"], reply, gold_rows, gold_columns, required_sets, ordered, question=row["question"]
        )
        print(
            f"  {outcome.upper():4} {row['id']} {row['group']:4} {reply['latency']:5.1f}s "
            f"{tag:22} {detail[:60]}"
        )
        records.append(
            {
                "eval_run_id": eval_run_id,
                "run_label": args.label,
                "git_commit": commit,
                "sections": args.sections,
                "split": row["split"],
                "question_id": row["id"],
                "question_group": row["group"],
                "category": row["category"],
                "expected": row["expected"],
                "question": row["question"],
                "outcome": outcome,
                "failure_tag": tag or None,
                "detail": detail,
                "latency_seconds": reply["latency"],
                "genie_status": reply["status"] or ("ERROR" if reply["error"] else None),
                "genie_sql": reply["sql"],
                "genie_text": reply["text"],
                "genie_rows": json.dumps(reply["rows"][:20]),
                "conversation_id": reply["conversation_id"],
                "asked_at": asked_at,
            }
        )

    passed = sum(r["outcome"] == "pass" for r in records)
    latencies = sorted(r["latency_seconds"] for r in records)
    median = latencies[len(latencies) // 2] if latencies else 0.0
    print(
        f"result: {passed} of {len(records)} passed ({100.0 * passed / max(len(records), 1):.1f}%), "
        f"median latency {median:.1f}s"
    )
    tags = collections.Counter(r["failure_tag"] for r in records if r["failure_tag"])
    if tags:
        print("failures by type: " + ", ".join(f"{t} {n}" for t, n in tags.most_common()))

    artifact, artifact_sha = build_artifact(
        eval_run_id, args.label, commit, space, serialized_space, space_sha, records, full_replies
    )
    artifact_path = f"/Volumes/{args.catalog}/{prefix}ops/eval_artifacts/{eval_run_id}.json"
    for record in records:
        record.update(artifact_path=artifact_path, artifact_sha256=artifact_sha, space_sha256=space_sha)
    RUNS_DIR.mkdir(exist_ok=True)
    out = RUNS_DIR / f"{eval_run_id}.json"
    out.write_bytes(artifact)
    print(f"details: {out} (sha256 {artifact_sha[:12]})")
    if not args.no_record:
        client.files.upload(artifact_path, io.BytesIO(artifact), overwrite=False)
        print(f"artifact: {artifact_path}")
    if not args.no_record and records:
        for statement in run_sql.split_statements(TABLE_SQL.read_text(encoding="utf-8")):
            run_sql.run_statement(client, warehouse_id, args.catalog, run_sql.redirect(statement, prefix))
        columns = list(records[0])
        run_sql.run_statement(
            client,
            warehouse_id,
            args.catalog,
            ops_log.insert_statement(f"{prefix}ops.genie_eval_runs", columns, records, limit=None),
        )
        print(f"recorded {len(records)} rows in {prefix}ops.genie_eval_runs")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
