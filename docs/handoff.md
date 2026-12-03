# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-02

## Where we are

Phases 0 to 9 are done and pushed (2026-12-02). The open items are cleared (D-029, D-030). Phase 10's README and evaluation report are written, and its portfolio pieces are skipped for now. **The project is tagged `v1.0.0`** ([release notes](release_notes.md)). Done: the grant drift check, the CI workflow, the smoke test (PASS) and [`runbook.md`](runbook.md). The rebuild rehearsal is also done (D-028: rebuilt in 12 minutes, tables identical). CI is green on GitHub. **A security review followed (D-031):** rate limits, a shared answer cache, a gold-only check on Genie's SQL, safe rendering, stricter script inputs and CI hardening. It is tested locally and live, but **not yet committed or deployed**. Next: Himani reviews it, then commit, push and `databricks bundle run explorer`. The remaining weaknesses are open items 8 to 15.

**The app:** `enrollment-explorer` on Databricks Apps, https://enrollment-explorer-7474650142010653.aws.databricksapps.com (workspace sign-in required). Free Edition stops apps 24 hours after they start; restart with `databricks bundle run explorer`.

**Headline result:** Genie answers **17 of 19 held-out test questions (89.5%)** and 28 of 32 dev questions (87.5%) correctly, at a median of about 15 s per question. It declined all 9 out-of-scope questions and asked which Richmond was meant 2 of 2 times. Dev accuracy rose from 65.6% (table comments only) to 87.5% over 5 logged changes. See [`eval/changelog.md`](eval/changelog.md).

- **Pipeline:** a Databricks job (`education-pipeline`, job ID 138682994399812 since the 2026-12-02 rebuild rehearsal; development mode adds a `[dev <user>]` prefix to the name in the UI). It is defined as an Asset Bundle in `databricks.yml` and `jobs/`. It builds bronze, silver and gold and checks each layer before building the next (48 rules since D-029). Failures email the owner. The last real run took 7.9 minutes and all rules passed.
- **Genie space:** "Virginia School Enrollment Explorer" (space ID 01f1ee909b9416fc83ca071f50150ae4 since the rebuild rehearsal). It is defined in `genie/` and deployed with `python scripts/genie_space.py deploy`. That finds the space by title, and writes its ID into the gitignored `.databricks/bundle/dev/variable-overrides.json` for the app's bundle resource. On a new machine, run it before the first `databricks bundle deploy`. It holds the 6 gold tables, the instructions, 10 example SQL pairs and 4 sample questions. Smoke test 3 of 3: a correct lookup, a clarifying question for "Richmond", and a decline for an out-of-scope question.

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, plus `manifest.json` | 40 of 40 checksums |
| Bronze, silver, gold | 4, 6 (plus 10 dimension tables and the quarantine) and 6 tables | 4, 24 and 19 data-quality rules |
| Ops | `ops.run_log`, `ops.dq_results` | Written by every job run |
| Genie | One space over gold, final configuration deployed | `scripts/genie_space.py check --live` (10 of 10 examples run) |
| Evaluation | `eval/run_eval.py`, `ops.genie_eval_runs` (7 runs recorded) | Test 17 of 19, dev 28 of 32 |
| App | `app/` (Streamlit; `guard.py` holds the limits, cache and SQL check), `resources/explorer.app.yml`, `sql/governance/grants.sql`, `gold.dataset_info`, `ops.app_events` | 39 + 38 (guard) unit tests, 5 of 5 live headless tests |
| Benchmark | `eval/questions.csv`: 51 questions, 32 dev and 19 test | `eval/validate_questions.py --live` |
| CI | `.github/workflows/ci.yml` (ruff, sqlfluff, pytest, pip-audit, gitleaks; actions pinned to SHAs), `.github/dependabot.yml` | Green on GitHub before D-031; pip-audit has not run yet |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-031).

## Restarting the app (do this first if the app link shows "stopped")

Free Edition stops every app **24 hours after it starts**. The app, its code and its grants are kept; only the compute stops. To start it again, from the repo folder:

```bash
export DATABRICKS_CONFIG_PROFILE=dbc-bc1b7c53-b562 MSYS_NO_PATHCONV=1
databricks bundle run explorer        # redeploys the code in app/ and starts the app (about 1-2 minutes)
databricks apps get enrollment-explorer   # compute_status ACTIVE and app_status RUNNING means it is up
```

If the CLI says the refresh token is invalid, first run `databricks auth login --profile dbc-bc1b7c53-b562`. Starting the app from the Databricks UI (Compute, Apps, enrollment-explorer, Start) also works.

## Open items

Himani chose to clear the open-item batch after tagging v1.0.0. All 7 were closed on 2026-12-02 (D-029, D-030). New items are added here as they come up.

| # | Item | Resolution |
|---|---|---|
| 1 | Revised source files with an unchanged row count went unnoticed | **Fixed** (D-029). The load ledger `ops.bronze_loads` reloads a revised file automatically, and the new rule `bronze.checksums_match_manifest` fails if bronze and the manifest ever disagree. Tested end to end in scratch schemas. On the real tables, the 40 existing files were recorded once. |
| 2 | 2022 statewide total not confirmed against VDOE | **Done.** Checked against VDOE's own school-level Fall Membership files: Urban is 0.24% below. Also extended to 2019-2023 (0.08% to 0.59%). See the data dictionary. |
| 3 | LinkedIn verification; app quota unknown | **Quota closed:** the project uses one app. Verification is Himani's own account step. |
| 4 | Phase 0 leftovers in the workspace | **Deleted:** the `genie-hello-app` folder and the scratch notebook. Copies and results are in the repo. |
| 5 | Source plan document not in the repo | **Closed:** not needed. Phase 10 picks its own README order for Himani to review. |
| 6 | Misleading gold comment on `changed_agency` | **Reworded,** together with `closed_school_year`, and live in gold. |
| 7 | Benchmark g15 can be read two ways | **Kept as is and documented** (D-025). Test accuracy stays 17 of 19. |

From the security review (D-031). These need a decision or work outside the code fixed so far:

| # | Weakness | Suggested fix |
|---|---|---|
| 8 | Questions in `ops.app_events` are kept forever. People can type personal details into a question. | Choose a retention period (for example 90 days) and add a `DELETE ... WHERE created_at < ...` step to the job. |
| 9 | The pipeline runs as Himani's own account, with all of its rights. | A service principal with grants only on bronze, silver, gold, ops and the Volume, set as the job's `run_as`. |
| 10 | No backup of the tables that cannot be rebuilt (`ops.*`: run log, rule results, app events, evaluation runs, load ledger). Delta history covers about 7 days. The raw files exist only in the Volume, though they can be pulled again. | A weekly `DEEP CLONE` of `ops` into a backup schema, plus a dated copy of the raw folder and manifest. |
| 11 | Error monitoring covers the job only (the failure email). App errors, Genie failures and the app stopping go to logs nobody watches. | A scheduled SQL alert on the share of `error` and `timeout` outcomes in `ops.app_events`, and a daily scheduled `smoke_test.py`. |
| 12 | Python 3.10 is past end of life (October 2026), in CI and in the local `.venv` (3.10.2). | Move CI and the local environment to Python 3.12 and rerun the suite. |
| 13 | The app's identity can read `ops.app_events` (INSERT needs SELECT). The SQL check stops Genie showing it, but the grant remains. | Accept, or write events to their own schema or a Volume file. |
| 14 | Every event is written synchronously: about 1.5 s per question and one warehouse statement per event. | Write events on a background thread, or in batches. |
| 15 | The workspace URL, app URL and the job, space and warehouse IDs are in public docs. They are not secrets (sign-in is required), but they help an attacker map the workspace. | Keep them, or move them to the gitignored overrides file and use placeholders in the docs. |

Also found while clearing item 4: the workspace folder `education-data-explorer/scripts` held older copies of four repo scripts, uploaded by hand for the Phase 1 pull. The bundle had replaced them, so they were **deleted** with Himani's approval (2026-12-02).

## Next

Phase 10's README ([`README.md`](../README.md)) and [`evaluation_report.md`](evaluation_report.md) are done. Himani asked to **skip the portfolio pieces for now** (demo video shot list, LinkedIn or Substack draft, resume bullets, one-page case study). Pick them up when asked. The evaluation report and metrics hold every number they would need.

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
pytest                                         # expect 292 passed, 16 skipped
databricks bundle validate && databricks bundle deploy
databricks bundle run education_pipeline       # full rebuild and checks, about 8 minutes
python scripts/run_dq.py --layer gold --no-record   # rules for one layer, from a laptop
python eval/validate_questions.py --live
python scripts/genie_space.py check --live     # space definition, leak check, examples run
python scripts/genie_space.py deploy           # push genie/ to the space
python scripts/smoke_test.py                   # after any deploy: app, Genie, pipeline, grants
python scripts/check_grants.py                 # app grants exactly as in grants.sql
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
| 2026-12-02 (later) | Phase 9: grant drift check, CI (green on GitHub), smoke test, runbook, rebuild rehearsal (12 min, tables identical; fixed the hard-coded Genie space ID). Tagged `v1.0.0`. |
| 2026-12-02 (later) | Open-item batch cleared (D-029, D-030): revised-file ledger with automatic reload (48 rules), VDOE check for 2019-2023, gold comments reworded, Phase 0 leftovers deleted. Smoke test PASS. |
| 2026-12-02 (later) | Phase 10: README and evaluation report written. Portfolio pieces skipped for now. Leftover workspace scripts folder deleted. |
| 2026-12-02 (later) | Security review (D-031): cross-session rate limits, a shared answer cache, a gold-only check on Genie's SQL, safe markdown, no tracebacks in the browser, strict script inputs, a same-host rule for pull links, and CI pinned to SHAs with pip-audit and Dependabot. 292 unit tests, 5 of 5 live app tests, live check of the cache, limits and withholding. Not committed or deployed yet. Open items 8-15 added. |
