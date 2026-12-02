# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-02

## Where we are

Phases 0 to 8 are done and pushed (2026-12-02). Himani's browser check passed: answers, charts, the clarifying question, feedback, phone width and keyboard-only use. **Phase 9 (security, CI and deploy) is next.**

**The app:** `enrollment-explorer` on Databricks Apps, https://enrollment-explorer-7474650142010653.aws.databricksapps.com (workspace sign-in required). Free Edition stops apps 24 hours after they start; restart with `databricks bundle run explorer`.

**Headline result:** Genie answers **17 of 19 held-out test questions (89.5%)** and 28 of 32 dev questions (87.5%) correctly, at a median of about 15 s per question. It declined all 9 out-of-scope questions and asked which Richmond was meant 2 of 2 times. Dev accuracy rose from 65.6% (table comments only) to 87.5% over 5 logged changes. See [`eval/changelog.md`](eval/changelog.md).

- **Pipeline:** a Databricks job (`education-pipeline`, job ID 814522661223843; development mode adds a `[dev <user>]` prefix to the name in the UI). It is defined as an Asset Bundle in `databricks.yml` and `jobs/`. It builds bronze, silver and gold and checks each layer before building the next (47 rules). Failures email the owner. The last real run took 7.9 minutes and all rules passed.
- **Genie space:** "Virginia School Enrollment Explorer" (space ID 01f1ee767e0f1c87a39948f7cb5b0ab0). It is defined in `genie/` and deployed with `python scripts/genie_space.py deploy`, which finds the space by title, so the ID does not need to be stored. It holds the 6 gold tables, the instructions, 10 example SQL pairs and 4 sample questions. Smoke test 3 of 3: a correct lookup, a clarifying question for "Richmond", and a decline for an out-of-scope question.

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, plus `manifest.json` | 40 of 40 checksums |
| Bronze, silver, gold | 4, 6 (plus 10 dimension tables and the quarantine) and 6 tables | 4, 24 and 19 data-quality rules |
| Ops | `ops.run_log`, `ops.dq_results` | Written by every job run |
| Genie | One space over gold, final configuration deployed | `scripts/genie_space.py check --live` (10 of 10 examples run) |
| Evaluation | `eval/run_eval.py`, `ops.genie_eval_runs` (7 runs recorded) | Test 17 of 19, dev 28 of 32 |
| App | `app/` (Streamlit), `resources/explorer.app.yml`, `sql/governance/grants.sql`, `gold.dataset_info`, `ops.app_events` | 39 unit tests, 5 of 5 live headless tests |
| Benchmark | `eval/questions.csv`: 51 questions, 32 dev and 19 test | `eval/validate_questions.py --live` |
| CI | Not built (`.github/workflows/` is empty) | |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-026).

## Open items

Himani decided (2026-12-02) that these are handled together at the end of the build, not phase by phase. New items are still added here as they come up.

| # | Item | Who | Blocks |
|---|---|---|---|
| 1 | **Revised-file policy** (D-007, D-011). If Urban revises a year and the pull rewrites a file at the same path, `COPY INTO` skips it. A change in row count is caught by `check_bronze` (the job stops). A change in values with the same row count would leave bronze stale and nothing would notice. Decide on a fix before the first re-pull, for example writing revised files to a new name and teaching the manifest rule about replaced files. | Both | First re-pull |
| 2 | 2022 statewide total against VDOE is unconfirmed. 2023 and 2024 are within 0.35%. | Claude | One metrics claim |
| 3 | LinkedIn verification is pending. The app quota on this account (1 or 3) is unknown. | Himani | Phase 8 deploy |
| 4 | Leftovers from Phase 0: the workspace folder `genie-hello-app` and a scratch notebook. | Himani decides | Nothing |
| 5 | The original "source plan" (Nov 22, 2026) is not in the repo. The build plan points to it for app details and README order. | Himani, to add it to `docs/` | Phases 8 and 10 |
| 6 | The gold column comment on `school_openings_closings.changed_agency` says the move "is not an opening or a closing". That is true of the move itself, but the same wording in a Genie instruction made Genie drop a real later closing (D-025). Reword it. Gold was left alone during tuning so the baseline stayed comparable. | Claude | Nothing |
| 7 | Benchmark wording of g15 ("every year from 2019 to 2024") can be read two ways (D-025). If reworded, add a new held-out question; never re-run this test split as if unseen. | Himani decides | Nothing |

## Next: Phase 9, security, CI and deploy

1. ~~Browser check of the deployed app~~ Passed 2026-12-02. It found and fixed the missing SELECT that INSERT needs (D-026). Events from the deployed app now reach `ops.app_events`.
2. **Grants:** `sql/governance/grants.sql` already covers the app. Review it for the rest of the plan (who else needs what) and keep it the single source.
3. **CI on GitHub Actions:** `ruff`, `sqlfluff`, `pytest` and `gitleaks`. No Databricks tokens in GitHub, so the warehouse and live-app tests stay skipped in CI.
4. **Deploy from the laptop:** run the job, deploy the app, smoke-test three known questions, tag `v1.0.0` with release notes.
5. **Write `docs/runbook.md`, then a teardown-and-rebuild rehearsal from the README alone.**

## Facts to carry into later phases

- **Genie answers:** median about 15 s per question through the API, 90th percentile about 20 s. Genie matched names with ILIKE and showed `school_year_label`, as instructed.
- **Re-running the evaluation:** `python eval/run_eval.py --label <what changed> --sections tables,instructions,examples,samples` (dev only). The test split refuses to run without `--final` and has already been used once, so treat any later test run as seen.
- **Keeping the score honest (D-023):** never put a benchmark question or gold SQL into the space. `genie_space.py check` and a unit test enforce this. Tune on dev only and run test once.
- **App:** its service principal's application ID is in `databricks apps get enrollment-explorer` (`service_principal_client_id`). A new app identity needs `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<id>`. Run the live app test with `RUN_APP_TESTS=1 GENIE_SPACE_ID=... DATABRICKS_WAREHOUSE_ID=... pytest tests/integration/test_app_live.py`. Streamlit 1.50.0 is installed in the project's `.venv`.
- **Windows Git Bash:** set `MSYS_NO_PATHCONV=1` before `databricks api`, `databricks fs` and `databricks bundle run --params ...=/Volumes/...` (D-022).
- **CLI login:** signing in on the Databricks website does not renew the CLI. When the CLI says the refresh token is invalid, run `databricks auth login --profile dbc-bc1b7c53-b562` in a terminal.
- **Alert email:** lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). On a new machine, create that file before `databricks bundle deploy`, or the deploy fails for lack of the variable.
- **Commits:** authored by him-agni only, with no co-author trailers. Git commands run only with Himani's approval.

## How to resume

```bash
export DATABRICKS_CONFIG_PROFILE=dbc-bc1b7c53-b562 MSYS_NO_PATHCONV=1
databricks auth profiles                       # is the profile Valid: YES?
pytest                                         # expect 207 passed, 16 skipped
databricks bundle validate && databricks bundle deploy
databricks bundle run education_pipeline       # full rebuild and checks, about 8 minutes
python scripts/run_dq.py --layer gold --no-record   # rules for one layer, from a laptop
python eval/validate_questions.py --live
python scripts/genie_space.py check --live     # space definition, leak check, examples run
python scripts/genie_space.py deploy           # push genie/ to the space
databricks bundle run explorer                 # deploy the app code and (re)start the app
python eval/run_eval.py --label check --sections tables,instructions,examples,samples   # dev split, about 10 min
```

- Workspace: https://dbc-bc1b7c53-b562.cloud.databricks.com, catalog `workspace`
- Warehouse: "Serverless Starter Warehouse", ID `84023751bf89059c`
- Job parameters: `pull` (false), `states` (51), `years` (2015-2024), `datasets`, `catalog`, `raw_root`, `schema_prefix` (empty; `test_` runs everything into scratch schemas)
- Last run's results: `SELECT * FROM ops.dq_results WHERE run_id = (SELECT max_by(run_id, checked_at) FROM ops.dq_results)`
- Working style: one phase at a time with Himani's review between phases.

## Session log

| Date | What happened |
|---|---|
| 2026-11-23 | Plan approved. Phase 0 checks all passed. Schemas and Volume created. Codebook fetched. |
| 2026-11-25 | Phases 1-4: pull script, bronze, silver (with tests), race data, gold, 46-question benchmark draft. |
| 2026-11-30 | Owner reviewed the benchmark. g04 reworded, g18/g19 added, g13 got another phrasing (51 questions). |
| 2026-12-02 | Build plan status table and this handoff file. CLI re-login. g18/g19 verified live, which closes Phase 4. Phase 5 built, tested (rebuild identity 23 of 23, both corrupted-file tests, alert email), approved and pushed. Phase 6 built (Genie space as code, smoke test 3 of 3), approved and pushed. Phase 7: evaluation harness, baseline 65.6%, 5 logged tuning changes, scorer bug found and corrected, final dev 87.5% and test 89.5%. Approved and pushed. Phase 8: Streamlit app built, tested headlessly against live Genie (5 of 5), deployed as `enrollment-explorer` with least-privilege grants. Owner's browser check found the missing SELECT grant for INSERT, which was fixed and verified. Approved and pushed. |
