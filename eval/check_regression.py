"""Compare a Genie evaluation run with eval/baseline.json, and fail on a regression (D-038).

A run fails the check when
    - fewer questions passed than the set's floor, or
    - any must-pass question failed for a reason other than Genie's own platform error, or
    - Genie's platform errors hit more than MAX_PLATFORM_ERRORS questions (the run says nothing reliable).
Platform errors (failure tag "error") are reported apart: a flaky service is not a worse space.

Usage:
    python eval/run_eval.py --label weekly --sections tables,instructions,examples,samples
    python eval/check_regression.py --set dev                   # checks the newest run of that set
    python eval/check_regression.py --set dev --run eval/runs/eval-20261203T202937Z.json
    python eval/check_regression.py --set dmv_dev               # v2 sets carry "schema_prefix": "v2_"
Exit code 0 when the run holds the baseline, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

EVAL_DIR = pathlib.Path(__file__).resolve().parent
BASELINE = EVAL_DIR / "baseline.json"
RUNS_DIR = EVAL_DIR / "runs"
MAX_PLATFORM_ERRORS = 2
# the gold schema of the space a run asked: workspace.gold.x (v1) or workspace.v2_gold.x (the v2 build space)
GOLD_SCHEMA = re.compile(r"\.([a-z0-9_]*)gold\.")


def check(baseline_set: dict, records: list[dict]) -> list[str]:
    """Problems with a run against one baseline set (empty when it holds). Pure: unit-tested."""
    problems = []
    if len(records) != baseline_set["size"]:
        return [f"the run asked {len(records)} questions; the set has {baseline_set['size']}"]
    passed = sum(r["outcome"] == "pass" for r in records)
    errors = [r["question_id"] for r in records if r.get("failure_tag") == "error"]
    if passed < baseline_set["floor"]:
        problems.append(
            f"accuracy {passed} of {baseline_set['size']} is below the floor of {baseline_set['floor']} "
            f"(baseline {baseline_set['baseline_passed']})"
        )
    broken = [
        r["question_id"]
        for r in records
        if r["question_id"] in baseline_set["must_pass"]
        and r["outcome"] != "pass"
        and r.get("failure_tag") != "error"
    ]
    if broken:
        problems.append(f"must-pass questions failed: {', '.join(sorted(broken))}")
    if len(errors) > MAX_PLATFORM_ERRORS:
        problems.append(
            f"Genie platform errors on {len(errors)} questions ({', '.join(errors)}): rerun later"
        )
    return problems


def run_prefix(data) -> str:
    """The schema prefix of the space a stored run asked ("" for v1, "v2_" for the v2 build space)."""
    space = data.get("serialized_space") if isinstance(data, dict) else None
    found = GOLD_SCHEMA.search(str(space or ""))
    return found.group(1) if found else ""


def matches(baseline_set: dict, records: list[dict], prefix: str = "") -> bool:
    """True when a stored run asked exactly this set's questions, of the set's space (questions_va.csv reuses
    the v1 question IDs, so the IDs alone do not tell a v1 run from a v2 one)."""
    import csv

    if prefix != baseline_set.get("schema_prefix", ""):
        return False

    path = EVAL_DIR.parent / baseline_set["questions"]
    ids = {
        r["id"] for r in csv.DictReader(path.open(encoding="utf-8")) if r["split"] == baseline_set["split"]
    }
    return {r["question_id"] for r in records} == ids


def load_run(path: pathlib.Path) -> tuple[list[dict], str]:
    """(records, schema prefix) of a stored run: artifacts (D-035) or older record lists."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return (data["records"] if isinstance(data, dict) else data), run_prefix(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a Genie evaluation run against the baseline.")
    parser.add_argument("--set", required=True, help="a set in eval/baseline.json, for example dev")
    parser.add_argument("--run", type=pathlib.Path, default=None, help="default: the newest run of that set")
    args = parser.parse_args(argv)
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    if args.set not in baseline["sets"]:
        print(f"unknown set {args.set!r}; choose from {', '.join(baseline['sets'])}", file=sys.stderr)
        return 2
    chosen = baseline["sets"][args.set]
    run = args.run
    if run is None:
        candidates = [
            p for p in sorted(RUNS_DIR.glob("eval-*.json"), reverse=True) if matches(chosen, *load_run(p))
        ]
        if not candidates:
            print(f"no stored run of set {args.set!r} in {RUNS_DIR}", file=sys.stderr)
            return 2
        run = candidates[0]
    records = load_run(run)[0]
    problems = check(chosen, records)
    passed = sum(r["outcome"] == "pass" for r in records)
    print(
        f"{run.name}: {passed} of {len(records)} passed; "
        f"floor {chosen['floor']}, baseline {chosen['baseline_passed']}"
    )
    for problem in problems:
        print(f"  REGRESSION {problem}")
    print("result:", "holds the baseline" if not problems else "REGRESSION")
    return 1 if problems else 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
