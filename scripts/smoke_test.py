"""Smoke test after a deploy: is everything up and answering correctly?

    1. app        Databricks reports the app RUNNING; it answers a signed-in request (200) and redirects an
                  unsigned one to login (302)
    2. genie      three known questions, parsed with the app's own client (app/genie_client.py): a number
                  (Fairfax 2019-20 = 188,887), a clarifying question (Richmond), a decline (class size)
    3. pipeline   the latest job run passed every data-quality rule, and gold.dataset_info has its row
    4. grants     the app's identity holds exactly the grants in sql/governance/grants.sql

Usage:
    python scripts/smoke_test.py --app enrollment-explorer
Exit code 0 when every check passes, 1 otherwise. Genie is asked as the person running the script; the app's
own identity is covered by check 4 and by a browser check.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "app"))

KNOWN_QUESTIONS = [  # (question, expected kind, text that must appear in the rows or reply)
    ("How many students did Fairfax County have in the 2019-20 school year?", "answer", "188887"),
    ("How many students are in Richmond?", "clarify", "Richmond County"),
    ("What is the average class size in Virginia high schools?", "message", ""),
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # report the 302 itself instead of following it


def http_status(url: str, token: str | None) -> int:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def check_reply(result, expected_kind: str, must_contain: str) -> str:
    """'' when the Genie result is as expected, else what is wrong. Pure (unit-tested)."""
    if result.kind != expected_kind:
        return f"expected {expected_kind}, got {result.kind} {result.error}".strip()
    haystack = result.text + " " + " ".join(str(v) for row in result.rows for v in row)
    if must_contain and must_contain not in haystack.replace(",", ""):
        return f"{must_contain!r} not in the reply"
    return ""


def main(argv: list[str] | None = None) -> int:
    from databricks.sdk import WorkspaceClient

    sys.path.insert(0, str(REPO / "scripts"))
    from genie_client import GenieClient

    import check_grants
    import genie_space
    import run_sql

    parser = argparse.ArgumentParser(description="Smoke test after a deploy.")
    parser.add_argument("--app", default="enrollment-explorer")
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    args = parser.parse_args(argv)
    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse_id = run_sql.find_warehouse(client)
    failures: list[str] = []

    def report(name: str, problem: str, detail: str = "") -> None:
        note = problem or detail
        print(f"   {'FAIL' if problem else 'OK  '} {name}" + (f": {note}" if note else ""))
        if problem:
            failures.append(name)

    print("1. app")
    app = client.apps.get(args.app)
    state = app.app_status.state.value if app.app_status and app.app_status.state else "UNKNOWN"
    report(
        "app status",
        "" if state == "RUNNING" else f"{state} (restart: databricks bundle run explorer)",
        state,
    )
    if state == "RUNNING":
        token = client.config.authenticate().get("Authorization", "").removeprefix("Bearer ")
        signed, unsigned = http_status(app.url, token), http_status(app.url, None)
        report("signed-in request", "" if signed == 200 else f"HTTP {signed}", f"HTTP {signed}")
        report(
            "unsigned request goes to login",
            "" if unsigned in (302, 401) else f"HTTP {unsigned}",
            f"HTTP {unsigned}",
        )

    print("2. genie")
    title = json.loads((REPO / "genie" / "space.json").read_text(encoding="utf-8"))["title"]
    space = genie_space.find_space(client, title)
    genie = GenieClient(client, space.space_id)
    for question, kind, must_contain in KNOWN_QUESTIONS:
        result = genie.ask(question)
        report(
            question,
            check_reply(result, kind, must_contain),
            f"{result.kind}, {result.latency_seconds:.0f} s",
        )

    print("3. pipeline")
    rows = run_sql.query_rows(
        client,
        warehouse_id,
        args.catalog,
        "SELECT run_id, COUNT(*), COUNT_IF(status = 'fail') FROM ops.dq_results "
        "WHERE run_id = (SELECT max_by(run_id, checked_at) FROM ops.dq_results "
        "WHERE run_id NOT LIKE 'manual-%' AND layer <> 'monitor') GROUP BY run_id",
    )
    run_id, rules, failed = rows[0] if rows else ("none", 0, 0)
    report(
        f"latest job run {run_id}",
        "" if rows and int(failed) == 0 else f"{failed} of {rules} rules failed",
        f"{rules} rules, 0 failed",
    )
    info = run_sql.query_rows(client, warehouse_id, args.catalog, "SELECT COUNT(*) FROM gold.dataset_info")
    report("gold.dataset_info", "" if info and int(info[0][0]) == 1 else "missing or not one row")

    print("4. grants")
    principal = app.service_principal_client_id
    actual = set()
    for kind, name in (
        [("CATALOG", args.catalog)]
        + [("SCHEMA", f"{args.catalog}.{s}") for s in check_grants.SCHEMAS]
        + [("TABLE", f"{args.catalog}.ops.app_events"), ("VOLUME", f"{args.catalog}.ops.app_event_files")]
    ):
        actual |= check_grants.parse_show_grants(
            run_sql.query_rows(
                client, warehouse_id, args.catalog, f"SHOW GRANTS `{principal}` ON {kind} {name}"
            ),
            principal,
        )
    missing, extra = check_grants.compare(check_grants.expected_grants(args.catalog), actual)
    report(
        "app grants",
        "" if not missing and not extra else f"missing {missing}, extra {extra}",
        "match (full table-by-table check: scripts/check_grants.py)",
    )

    print("result:", "PASS" if not failures else f"FAIL ({len(failures)}: {', '.join(failures)})")
    return 1 if failures else 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
