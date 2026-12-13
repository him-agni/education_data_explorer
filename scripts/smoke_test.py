"""Smoke test after a deploy: is everything up and answering correctly?

    1. app        Databricks reports the app RUNNING; it answers a signed-in request (200) and redirects an
                  unsigned one to login (302)
    2. genie      three known questions, parsed with the app's own client (app/genie_client.py): a number
                  (Fairfax 2019-20 = 188,887), a clarifying question (Richmond), a decline (class size)
    3. pipeline   the latest job run is complete: bronze, silver, gold and publish all succeeded, and every
                  layer recorded its full rule count with none failed (D-035); gold.dataset_info has its row.
                  The full counts come from the job's own defaults (jobs/education_pipeline.job.yml: states,
                  years, sources) and the pull manifests in the raw volume, as the job's checks build them
    3b. daily job ops-maintenance ran its tasks and monitor rules within the last 26 hours (a heartbeat)
    4. grants     the app's identity holds exactly the grants in sql/governance/grants.sql

Usage:
    python scripts/smoke_test.py --app dmv-school-explorer
Exit code 0 when every check passes, 1 otherwise. Genie is asked as the person running the script, not as the
app's identity (there is no way to sign in as it from a laptop); the app's identity is covered by check 4, by
the daily monitor's failed-answer rule, and by a browser check.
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


PIPELINE_STEPS = ("bronze", "silver", "gold", "publish")
MAINTENANCE_STEPS = ("ops_events", "ops_retention", "ops_backup", "ops_source", "monitor")
HEARTBEAT_HOURS = 26  # the job runs daily; a little slack for a slow run


def pipeline_problems(
    steps: dict[str, str], rules: dict[str, tuple[int, int]], expected: dict[str, int]
) -> str:
    """'' when a pipeline run is complete, else what is missing. Pure (unit-tested).

    steps: step -> status for one run. rules: layer -> (recorded, failed). expected: layer -> rule count.
    """
    problems = [f"{s} {steps.get(s, 'missing')}" for s in PIPELINE_STEPS if steps.get(s) != "succeeded"]
    for layer, count in expected.items():
        recorded, failed = rules.get(layer, (0, 0))
        if recorded != count or failed:
            problems.append(f"{layer} rules {recorded - failed} of {count} passed")
    return "; ".join(problems)


def heartbeat_problems(hours_since: dict[str, float | None], limit: float = HEARTBEAT_HOURS) -> str:
    """'' when every daily task succeeded within `limit` hours, else which did not. Pure (unit-tested)."""
    late = [
        f"{step} {'never' if hours_since.get(step) is None else f'{hours_since[step]:.0f} h ago'}"
        for step in MAINTENANCE_STEPS
        if hours_since.get(step) is None or hours_since[step] > limit
    ]
    return "; ".join(late)


JOB_FILE = REPO / "jobs" / "education_pipeline.job.yml"


def job_defaults(job_yaml: str, catalog: str) -> dict[str, str]:
    """The pipeline job's parameter defaults, with ${var.catalog} filled in. Pure (unit-tested)."""
    import yaml

    job = yaml.safe_load(job_yaml)["resources"]["jobs"]["education_pipeline"]
    return {p["name"]: str(p["default"]).replace("${var.catalog}", catalog) for p in job["parameters"]}


def volume_manifests(client, raw_root: str, sources: list[str]) -> dict:
    """The combined pull manifest the job's bronze check reads: each source's manifest.json in the volume,
    copied into a temporary folder with the same layout."""
    import tempfile

    import check_bronze

    with tempfile.TemporaryDirectory() as folder:
        local_urban = pathlib.Path(folder, "urban")
        for source in sources:
            remote = check_bronze.source_root(raw_root, source) + "/manifest.json"
            local = pathlib.Path(folder, source, "manifest.json")
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(client.files.download(remote).contents.read())
        return check_bronze.load_manifests(str(local_urban / "manifest.json"), sources)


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
    import check_grants
    import genie_space
    import run_sql
    from genie_client import GenieClient

    parser = argparse.ArgumentParser(description="Smoke test after a deploy.")
    parser.add_argument("--app", default="dmv-school-explorer")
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
        "" if state == "RUNNING" else f"{state} (restart: databricks bundle run dmv_explorer)",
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
    import check_bronze
    import dq
    import pull_urban

    def q(sql: str) -> list[list]:
        return run_sql.query_rows(client, warehouse_id, args.catalog, sql)

    latest = q(
        "SELECT max_by(run_id, started_at) FROM ops.run_log "
        "WHERE step = 'bronze' AND run_id NOT LIKE 'manual-%'"
    )
    run_id = latest[0][0] if latest and latest[0][0] else "none"
    steps = {
        s: st
        for s, st in q(
            f"SELECT step, max_by(status, started_at) FROM ops.run_log "
            f"WHERE run_id = '{run_id}' GROUP BY step"
        )
    }
    rules = {
        layer: (int(n), int(f))
        for layer, n, f in q(
            f"SELECT layer, COUNT(*), COUNT_IF(status = 'fail') FROM ops.dq_results "
            f"WHERE run_id = '{run_id}' GROUP BY layer"
        )
    }
    job = job_defaults(JOB_FILE.read_text(encoding="utf-8"), args.catalog)
    sources = check_bronze.parse_sources(job["sources"])
    manifest = volume_manifests(client, job["raw_root"], sources)
    expected = {
        "bronze": len(dq.build_rules("bronze", manifest=manifest)),
        "silver": len(dq.build_rules("silver")),
        "gold": len(
            dq.build_rules(
                "gold",
                years=pull_urban.parse_years(job["years"]),
                states=pull_urban.parse_states(job["states"]),
            )
        ),
    }
    report(
        f"latest job run {run_id}",
        pipeline_problems(steps, rules, expected),
        "complete: "
        + ", ".join(f"{layer} {count} of {count}" for layer, count in expected.items())
        + ", published",
    )
    hours = {
        step: (float(h) if h is not None else None)
        for step, h in q(
            "SELECT step, (unix_timestamp() - unix_timestamp(MAX(ended_at))) / 3600 FROM ops.run_log "
            "WHERE step LIKE 'ops_%' AND status = 'succeeded' GROUP BY step"
        )
    }
    monitor = q("SELECT (unix_timestamp() - unix_timestamp(MAX(checked_at))) / 3600 FROM ops.dq_results "
                "WHERE layer = 'monitor'")  # fmt: skip
    hours["monitor"] = float(monitor[0][0]) if monitor and monitor[0][0] is not None else None
    report("daily job heartbeat", heartbeat_problems(hours), f"every task within {HEARTBEAT_HOURS} h")
    info = run_sql.query_rows(client, warehouse_id, args.catalog, "SELECT COUNT(*) FROM gold.dataset_info")
    report("gold.dataset_info", "" if info and int(info[0][0]) == 1 else "missing or not one row")

    print("4. grants")
    principal = app.service_principal_client_id
    actual, checked = check_grants.collect_grants(q, args.catalog, principal)
    missing, extra = check_grants.compare(check_grants.expected_grants(args.catalog), actual)
    report(
        "app grants",
        "" if not missing and not extra else f"missing {missing}, extra {extra}",
        f"match on {checked} objects (catalog, project schemas, every table, the volumes)",
    )

    print("result:", "PASS" if not failures else f"FAIL ({len(failures)}: {', '.join(failures)})")
    return 1 if failures else 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)
