# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-02

## Where we are

Phases 0 to 5 are built. **Phase 5 (data quality and orchestration) is waiting for Himani's review and is not committed yet.** After that review comes Phases 6-7 (the Genie space and its evaluation).

The pipeline is now a Databricks job (`education-pipeline`, job ID 814522661223843; development mode adds a `[dev <user>]` prefix to the name in the UI). It is defined in the repo as an Asset Bundle. It builds bronze, silver and gold from the raw files in the Volume, and checks each layer before building the next. The last real run (2026-12-02) took 7.9 minutes, and all 47 rules passed.

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, plus `manifest.json` (identical to `manifests/urban_manifest.json`) | 40 of 40 files match their checksums |
| Bronze | 4 all-string tables, loaded with `COPY INTO` | 4 bronze rules |
| Silver | 6 data tables, 10 dimension tables and `silver.quarantine` | 24 silver rules, `tests/integration/` |
| Gold | 6 tables, 83 of 83 columns commented, informational keys | 19 gold rules |
| Ops | `ops.run_log` (one row per step per run), `ops.dq_results` (one row per rule per run) | Written by every job run |
| Benchmark | `eval/questions.csv`: 51 questions, all 18 gold SQL queries verified live | `eval/validate_questions.py --live` |
| App, CI, grants | Not built (`app/`, `sql/governance/` and `.github/workflows/` are empty) | |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-022; Phase 5 is D-020 to D-022).

## What Phase 5 added (for review)

- `scripts/dq.py` holds the 47 rules and their limits. `scripts/run_dq.py` runs them and writes `ops.dq_results`. A rule fails (stops the job) or warns (recorded only). A check that cannot run counts as a fail. The old `check_*.py` scripts still work and now print the same rules.
- `scripts/run_step.py` builds one layer and writes `ops.run_log`. `scripts/ops_log.py` writes the rows. `sql/ops/010_ops_tables.sql` defines both ops tables.
- `scripts/compare_tables.py` proves two builds are identical (row count plus a row hash).
- `databricks.yml` and `jobs/education_pipeline.job.yml` define the bundle and the job.
- `run_sql.py` gained `--schema-prefix`, so the real SQL can run against scratch schemas. The bronze SQL now reads `${raw_root}` instead of a fixed Volume path.
- Tests: rebuilding from the raw files gives identical tables (23 of 23). In corrupted-file test A, a file cut short was caught at bronze. In test B, bad values with the right row count were caught at silver. The failure email arrived. The scratch schemas used for the tests were dropped afterwards.
- Traps found and handled, recorded in D-022:
  - A skipped `pull` silently skipped the whole job, and the run still reported success.
  - Serverless retries failed tasks by default, and `max_retries: 0` does not stop it.
  - In a SQL value, `'It''s'` reads as `Its`.
  - Git Bash rewrites `/Volumes/...` paths in CLI arguments.

## Open items

| # | Item | Who | Blocks |
|---|---|---|---|
| 1 | ~~Review Phase 5, then commit and push.~~ Approved and pushed 2026-12-02. Himani decided that all other open items are handled together at the end of the build, not phase by phase. | | |
| 2 | **Revised-file policy** (D-007, D-011), still open. If Urban revises a year and the pull rewrites a file at the same path, `COPY INTO` skips it. A change in row count is caught by `check_bronze` (the job stops). A change in values with the same row count would leave bronze stale and nothing would notice. Decide on a fix before the first re-pull, for example writing revised files to a new name and teaching the manifest rule about replaced files. It does not affect the current data. | Both | First re-pull |
| 3 | 2022 statewide total against VDOE is unconfirmed. 2023 and 2024 are within 0.35%. | Claude | One metrics claim |
| 4 | LinkedIn verification is pending. The app quota on this account (1 or 3) is unknown. | Himani | Phase 8 deploy |
| 5 | Leftovers from Phase 0: the workspace folder `genie-hello-app` and a scratch notebook. | Himani decides | Nothing |
| 6 | The original "source plan" (Nov 22, 2026) is not in the repo. The build plan points to it for app details and README order. | Himani, to add it to `docs/` | Phases 8 and 10 |

Closed on 2026-12-02: CLI re-login, the g18/g19 live run, the push of older commits, the rebuild-identity proof including the race tables, and the alert email (now proven to arrive).

## Next: Phases 6-7, the Genie space and its evaluation

1. **Genie space over the gold tables only.** Instructions must say that `school_year` 2019 means 2019-20 and that Title I data ends in 2021. They must also say that large one-year changes can come from mergers or reporting changes, and that the causes are not established (D-015). Richmond City and Richmond County need a clarifying question (g17). Add synonyms (division, district, LEA), about 10 example SQL patterns and some sample questions. Phase 0 created a Genie space in the UI. Check whether the CLI or API can create one, so the space can be defined from the repo.
2. **`eval/run_eval.py`.** Ask each benchmark question through the Genie API and compare Genie's result with the gold SQL result. The comparison is a pure, unit-tested function. Write each run to `ops.genie_eval_runs` with latency.
3. **Tuning loop on the dev split only.** First a baseline with comments only. Then change one thing at a time, rerun, and log each change in `docs/eval/changelog.md`, tagging every failure. Stop when dev accuracy plateaus. Then run the test split once and report it.

## Facts to carry into later phases

- **App (Phase 8):** the app's service principal needs SELECT on gold. Set the Genie resource permission to "Can run", not the UI default "Can edit". The first question took about 27 s in Phase 0 (cold start).
- **Windows Git Bash:** set `MSYS_NO_PATHCONV=1` before `databricks api`, `databricks fs` and `databricks bundle run --params ...=/Volumes/...` (D-022).
- **CLI login:** signing in on the Databricks website does not renew the CLI. When the CLI says the refresh token is invalid, run `databricks auth login --profile dbc-bc1b7c53-b562` in a terminal.
- **Alert email:** lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). On a new machine, create that file before `databricks bundle deploy`, or the deploy fails for lack of the variable.

## How to resume

```bash
export DATABRICKS_CONFIG_PROFILE=dbc-bc1b7c53-b562 MSYS_NO_PATHCONV=1
databricks auth profiles                       # is the profile Valid: YES?
pytest                                         # expect 122 passed, 11 skipped
databricks bundle validate && databricks bundle deploy
databricks bundle run education_pipeline       # full rebuild and checks, about 8 minutes
python scripts/run_dq.py --layer gold --no-record   # rules for one layer, from a laptop
python eval/validate_questions.py --live
```

- Workspace: https://dbc-bc1b7c53-b562.cloud.databricks.com, catalog `workspace`
- Warehouse: "Serverless Starter Warehouse", ID `84023751bf89059c`
- Job parameters: `pull` (false), `states` (51), `years` (2015-2024), `datasets`, `catalog`, `raw_root`, `schema_prefix` (empty; `test_` runs everything into scratch schemas)
- Last run's results: `SELECT * FROM ops.dq_results WHERE run_id = (SELECT max_by(run_id, checked_at) FROM ops.dq_results)`
- Working style: one phase at a time with Himani's review between phases. Git commands run only with approval.

## Session log

| Date | What happened |
|---|---|
| 2026-11-23 | Plan approved. Phase 0 checks all passed. Schemas and Volume created. Codebook fetched. |
| 2026-11-25 | Phases 1-4: pull script, bronze, silver (with tests), race data, gold, 46-question benchmark draft. |
| 2026-11-30 | Owner reviewed the benchmark. g04 reworded, g18/g19 added, g13 got another phrasing (51 questions). |
| 2026-12-02 | Build plan status table and this handoff file. CLI re-login. g18/g19 verified live, which closes Phase 4. Phase 5 built: 47 rules, ops tables, bundle job with failure email. Rebuild identity proved (23 of 23 tables). Both corrupted-file tests passed. Real run passed in 7.9 min. Waiting for review. |
