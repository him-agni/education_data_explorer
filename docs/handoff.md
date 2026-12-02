# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-02

## Where we are

Phases 0 to 4 are done. The data is pulled for Virginia, 2015 to 2024. It is loaded through bronze, silver and gold on Databricks and reconciles at every layer. You reviewed the 51-question benchmark on 2026-11-30, and all 18 gold SQL queries were verified live on 2026-12-02. **Phase 5 (data quality and orchestration) is next and has not started.**

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, `manifests/urban_manifest.json` | 40 of 40 files match the manifest |
| Bronze | 4 all-string tables, loaded with `COPY INTO` | `scripts/check_bronze.py` |
| Silver | 6 data tables, dimension tables and one `silver.quarantine` | `scripts/check_silver.py`, `tests/integration/` |
| Gold | 6 tables, 83 of 83 columns commented, informational keys | `scripts/check_gold.py` |
| Benchmark | `eval/questions.csv`: 51 questions, 28 groups, 32 dev and 19 test | `eval/validate_questions.py` |
| App, job, CI, grants | Not built (`app/`, `jobs/`, `sql/governance/` and `.github/workflows/` are empty) | |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-019).

## Loose ends from earlier phases

Some of these are small, but each one blocks something or is a claim we haven't proved yet.

| # | Item | Who | Blocks |
|---|---|---|---|
| 1 | ~~CLI login expired.~~ Fixed 2026-12-02. Note: signing in on the website does not renew the CLI. When it lapses, run `databricks auth login --profile dbc-bc1b7c53-b562` in a terminal. | Himani | All warehouse work |
| 2 | ~~Live run of the g18/g19 gold SQL.~~ Done 2026-12-02. All 18 queries OK. | | |
| 3 | Local `main` is 2 commits ahead of `origin/main`, plus uncommitted doc updates. Commit and push when ready. | Himani approves | Backup on GitHub |
| 4 | The rebuild-identity fingerprint was taken before the race tables existed. Re-fingerprint all silver and gold tables. | Claude | Definition of done, item 1 |
| 5 | Policy for a revised file at the same path. `COPY INTO` skips it (D-007, D-011). The current answer is to detect the change by checksum and load the revision from a new path. Settle this in Phase 5. | Both | Phase 5 job design |
| 6 | 2022 statewide total against VDOE is unconfirmed. 2023 and 2024 are within 0.35%. | Claude | One metrics claim |
| 7 | LinkedIn verification is pending. The app quota on this account (1 or 3) is unknown. | Himani | Phase 8 deploy |
| 8 | Leftovers from Phase 0: the workspace folder `genie-hello-app` and a scratch notebook. | Himani decides | Nothing |
| 9 | The original "source plan" (dated Nov 22, 2026) is not in the repo. The build plan points to it for the data-quality rules, app details and README order. | Himani, to add it to `docs/` | Phases 5, 8 and 10 |

## Next: Phase 5, data quality and orchestration

Goal: a parameterized Databricks job that rebuilds everything from raw files, records every check, and stops on a real failure.

1. **Data-quality rules into `ops.dq_results`.** Turn the existing checks into SQL assertions that write one row per rule per run: rule, layer, table, observed value, threshold, pass/warn/fail, run ID. The checks live in `check_bronze.py`, `check_silver.py`, `check_gold.py` and `sql/ops/manual_checks.sql`. Set thresholds from the real data and record the reasons in the decision log. Per D-015, a large year-over-year swing gives a warning, not a failure.
2. **`ops.run_log`.** One row per step: step, start and end time, rows in, rows quarantined, rows out, status.
3. **Lakeflow job in `jobs/`.** Steps in order: pull (optional) → bronze → silver → gold → data-quality checks → comments. Parameters: `states` and `years`. Serverless tasks need an `environments` block (D-009). Decide whether to use a Databricks Asset Bundle or plain job JSON. The plan says bundles, but they were never tested on Free Edition.
4. **Failure alert.** Needs an email address from Himani.
5. **Corrupted-file test.** Feed in a deliberately broken file. Confirm that the right rule fails and the job stops. Then do a clean rebuild and confirm the tables are identical (this also covers loose end #4).

**Needed from Himani before or during Phase 5:** the alert email, and the source plan's data-quality rule list if you have it. Without the list, I'll propose rules from the checks that already exist.

## Facts to carry into later phases

- **Genie (Phase 6):** the gold tables only. The instructions must say that `school_year` 2019 means 2019-20 and that Title I data ends in 2021. They must also say that large single-year changes can come from mergers or reporting changes, and that the causes are not established (D-015). Richmond City and Richmond County need a clarifying question (g17).
- **App (Phase 8):** the app's service principal needs SELECT on gold. Set the Genie resource permission to "Can run", not the UI default "Can edit". The first question took about 27 s in Phase 0 (cold start).
- **Windows Git Bash:** set `MSYS_NO_PATHCONV=1` before `databricks api` calls and before any argument that starts with `/`.

## How to resume

```bash
databricks auth profiles                       # is dbc-bc1b7c53-b562 Valid: YES?
pytest                                         # expect 80 passed, 11 skipped
python scripts/check_bronze.py --manifest manifests/urban_manifest.json
python scripts/check_silver.py
python scripts/check_gold.py
python eval/validate_questions.py --live
```

- Workspace: https://dbc-bc1b7c53-b562.cloud.databricks.com, catalog `workspace`
- Warehouse: "Serverless Starter Warehouse", ID `84023751bf89059c`
- Run repo SQL: `python scripts/run_sql.py sql/<layer>/*.sql --catalog workspace`
- Working style: one phase at a time with your review between phases. Git commands run only with your approval.

## Session log

| Date | What happened |
|---|---|
| 2026-11-23 | Plan approved. Phase 0 checks all passed. Schemas and Volume created. Codebook fetched. |
| 2026-11-25 | Phases 1-4: pull script, bronze, silver (with tests), race data, gold, 46-question benchmark draft. |
| 2026-11-30 | Owner reviewed the benchmark. g04 reworded, g18/g19 added, g13 got another phrasing (51 questions). |
| 2026-12-02 | Build plan updated with a status table and inline updates. This handoff file created. CLI re-login. g18/g19 gold SQL verified live, which closes Phase 4. |
