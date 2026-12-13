"""Define the Genie space in the repo and deploy it (genie/space.json, instructions.md, examples.sql).

The space is found by its title, so there is no ID to keep: deploy updates it if it exists, else creates it.
Sections can be switched on one at a time (for the Phase 7 tuning loop, which starts from comments only):
    tables        always on: the nine gold tables, described by their column comments
    instructions  genie/instructions.md as text instructions
    examples      genie/examples.sql as example question-and-SQL pairs
    samples       sample questions shown to users

Usage:
    python scripts/genie_space.py check            # structure and benchmark-leak checks (no workspace)
    python scripts/genie_space.py check --live     # also run every example SQL on the warehouse
    python scripts/genie_space.py show             # print the payload that would be deployed
    python scripts/genie_space.py deploy           # all sections
    python scripts/genie_space.py deploy --sections tables          # baseline: comments only
    python scripts/genie_space.py deploy --schema-prefix v2_        # the v2 build space over v2_gold

With --schema-prefix the space reads <prefix>gold, is titled "<title> (<prefix> build)", and its ID is not
written for the app's bundle, so building v2 never touches the live space or app (v2 Phase 5).

The leak check refuses any example or sample question that matches a benchmark question, and any example SQL
that matches a benchmark gold SQL, after normalizing case, spacing and punctuation.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
GENIE_DIR = REPO / "genie"
QUESTIONS_CSV = REPO / "eval" / "questions.csv"
BENCHMARKS = [  # the leak check guards every question set: examples must teach, not copy (D-036, D-037)
    QUESTIONS_CSV,
    REPO / "eval" / "questions_v2.csv",
    REPO / "eval" / "questions_change_dev.csv",
    REPO / "eval" / "questions_dmv.csv",  # v2 Phase 5: the three-state benchmark
    REPO / "eval" / "questions_va.csv",  # v2 Phase 5: the Virginia sets adapted to three states
    REPO / "eval" / "questions_change_dev_va.csv",
    REPO / "eval" / "questions_charter_title_dev.csv",  # v2 Phase 5: charter and Title I tuning
]
SECTIONS = ("tables", "instructions", "examples", "samples")
BUNDLE_OVERRIDES = REPO / ".databricks" / "bundle" / "dev" / "variable-overrides.json"
QUESTION_MARK = re.compile(r"^--\s*question:\s*(.+?)\s*$", re.MULTILINE)
TWO_PART_GOLD = re.compile(r"(?<![\w.`])gold\.")


class SpaceError(Exception):
    """The space definition is invalid or leaks benchmark content."""


def parse_examples(text: str) -> list[tuple[str, str]]:
    """Split examples.sql into (question, sql) pairs. Text before the first question is a header."""
    matches = list(QUESTION_MARK.finditer(text))
    pairs = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = "\n".join(
            line
            for line in text[match.end() : end].strip().splitlines()
            if not line.lstrip().startswith("--")
        ).strip()
        sql = body.rstrip().rstrip(";").rstrip()
        if not sql:
            raise SpaceError(f"example has no SQL: {match.group(1)}")
        pairs.append((match.group(1), sql))
    return pairs


def normalize(text: str) -> str:
    """Lower case, letters and digits only, single spaces: for comparing questions and SQL."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def leak_problems(examples, samples, benchmark) -> list[str]:
    """Problems when an example or sample repeats a benchmark question or an example repeats a gold SQL."""
    questions = {normalize(row["question"]): row["id"] for row in benchmark}
    gold_sqls = {normalize(row["gold_sql"]): row["group"] for row in benchmark if row.get("gold_sql")}
    problems = []
    for question, sql in examples:
        if normalize(question) in questions:
            problems.append(
                f"example question repeats benchmark {questions[normalize(question)]}: {question}"
            )
        if normalize(sql) in gold_sqls:
            problems.append(f"example SQL repeats the gold SQL of {gold_sqls[normalize(sql)]}: {question}")
    for question in samples:
        if normalize(question) in questions:
            problems.append(f"sample question repeats benchmark {questions[normalize(question)]}: {question}")
    return problems


def qualify(sql: str, catalog: str, prefix: str = "") -> str:
    """gold.x -> <catalog>.<prefix>gold.x, so Genie needs no default catalog. Qualified names are left
    alone."""
    return TWO_PART_GOLD.sub(f"{catalog}.{prefix}gold.", sql)


def space_title(space: dict, prefix: str = "") -> str:
    """The live space keeps its title; a prefixed build gets its own, so it is a separate space."""
    return f"{space['title']} ({prefix.rstrip('_')} build)" if prefix else space["title"]


def stable_id(*parts: str) -> str:
    """A 32-hex ID derived from the content, so redeploying unchanged content keeps the same IDs."""
    return hashlib.md5("\x1f".join(parts).encode("utf-8")).hexdigest()


def lines(text: str) -> list[str]:
    """Genie stores text as a list of lines that keep their newline."""
    return text.splitlines(keepends=True)


def build_space(space: dict, instructions: str, examples, catalog: str, sections, prefix: str = "") -> dict:
    """The serialized_space document (version 2) for the chosen sections."""
    unknown = set(sections) - set(SECTIONS)
    if unknown:
        raise SpaceError(f"unknown sections: {sorted(unknown)}")
    doc: dict = {
        "version": 2,
        "data_sources": {
            "tables": [{"identifier": qualify(t, catalog, prefix)} for t in sorted(space["tables"])],
        },
    }
    if "samples" in sections:
        doc["config"] = {
            "sample_questions": sorted(
                ({"id": stable_id("sample", q), "question": [q]} for q in space["sample_questions"]),
                key=lambda item: item["id"],
            )
        }
    block: dict = {}
    if "instructions" in sections:
        block["text_instructions"] = [
            {"id": stable_id("instructions"), "content": lines(instructions.strip())}
        ]
    if "examples" in sections:
        block["example_question_sqls"] = sorted(
            (
                {"id": stable_id("example", q), "question": [q], "sql": lines(qualify(sql, catalog, prefix))}
                for q, sql in examples
            ),
            key=lambda item: item["id"],
        )
    if block:
        doc["instructions"] = block
    return doc


def load(catalog: str, sections, prefix: str = "") -> tuple[dict, dict, list]:
    space = json.loads((GENIE_DIR / "space.json").read_text(encoding="utf-8"))
    instructions = (GENIE_DIR / "instructions.md").read_text(encoding="utf-8")
    examples = parse_examples((GENIE_DIR / "examples.sql").read_text(encoding="utf-8"))
    return space, build_space(space, instructions, examples, catalog, sections, prefix), examples


def find_space(client, title: str):
    """The one space with this title, or None. More than one is an error (ambiguous)."""
    found, token = [], None
    while True:
        page = client.genie.list_spaces(page_token=token)
        found += [s for s in (page.spaces or []) if s.title == title]
        token = page.next_page_token
        if not token:
            break
    if len(found) > 1:
        raise SpaceError(f"{len(found)} spaces are titled {title!r}; trash the extras")
    return found[0] if found else None


def record_space_id(path: pathlib.Path, space_id: str) -> None:
    """Write genie_space_id into the bundle's local variable overrides (gitignored), keeping other values.

    The app's bundle resource needs the space ID. Keeping it here, instead of a default in databricks.yml,
    means a recreated space is picked up by the next `databricks bundle deploy` with no manual edit (found
    in the 2026-12-02 rebuild rehearsal: a stale ID in databricks.yml broke the deploy).
    """
    values = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    values["genie_space_id"] = space_id
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + chr(10), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import run_sql  # stdlib only; its argument checks are used below

    parser = argparse.ArgumentParser(description="Check, show or deploy the Genie space.")
    parser.add_argument("action", choices=["check", "show", "deploy"])
    parser.add_argument(
        "--sections", default=",".join(SECTIONS), help=f"comma list from {', '.join(SECTIONS)}"
    )
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--warehouse-id", default=None)
    parser.add_argument("--live", action="store_true", help="check: also run each example SQL")
    parser.add_argument(
        "--schema-prefix",
        type=run_sql.schema_prefix,
        default="",
        help="v2_: a separate build space over v2_gold; the app's space ID is left alone",
    )
    args = parser.parse_args(argv)
    sections = [s.strip() for s in args.sections.split(",") if s.strip()]
    if "tables" not in sections:
        sections.insert(0, "tables")

    try:
        space, doc, examples = load(args.catalog, sections, args.schema_prefix)
        benchmark = [row for path in BENCHMARKS for row in csv.DictReader(path.open(encoding="utf-8"))]
        problems = leak_problems(examples, space["sample_questions"], benchmark)
        if problems:
            raise SpaceError("benchmark leak:\n  " + "\n  ".join(problems))
    except SpaceError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1

    if args.action == "show":
        print(json.dumps(doc, indent=2))
        return 0

    title = space_title(space, args.schema_prefix)
    print(
        f"space {title!r}: {len(space['tables'])} tables, {len(examples)} examples, "
        f"{len(space['sample_questions'])} sample questions, no benchmark leaks"
    )
    if args.action == "check" and not args.live:
        return 0

    from databricks.sdk import WorkspaceClient

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = args.warehouse_id or run_sql.find_warehouse(client)

    if args.action == "check":
        failed = False
        for question, sql in examples:
            try:
                rows = run_sql.query_rows(
                    client, warehouse_id, args.catalog, qualify(sql, args.catalog, args.schema_prefix)
                )
                print(f"   OK   {len(rows):4} row(s)  {question}")
                failed = failed or not rows
            except run_sql.SqlError as exc:
                print(f"   FAIL {question}\n        {exc}")
                failed = True
        return 1 if failed else 0

    serialized = json.dumps(doc)
    existing = find_space(client, title)
    if existing:
        client.genie.update_space(
            existing.space_id,
            serialized_space=serialized,
            title=title,
            description=space["description"],
            warehouse_id=warehouse_id,
        )
        space_id = existing.space_id
        print(f"updated space {space_id} with sections: {', '.join(sections)}")
    else:
        created = client.genie.create_space(
            warehouse_id, serialized, title=title, description=space["description"]
        )
        space_id = created.space_id
        print(f"created space {space_id} with sections: {', '.join(sections)}")
    if args.schema_prefix:
        print("build space: its ID is not recorded for the app (the live app keeps the live space)")
        return 0
    record_space_id(BUNDLE_OVERRIDES, space_id)
    print(f"recorded genie_space_id in {BUNDLE_OVERRIDES.relative_to(REPO)} for the app's bundle resource")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
