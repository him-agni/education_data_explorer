# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-11

## v2 in progress: DMV School Explorer

v1 (Virginia) is finished and tagged `v1.0.0`; everything below this section describes it. **v2 was approved on 2026-12-11** and its plan is [`build_plan_v2.md`](build_plan_v2.md): VA, MD and DC schools 2015-16 to 2024-25, school measures (students per teacher, MEPS and SAIPE poverty), a neighborhood layer (ACS and Zillow) for every ZIP in the three states over two periods (2015-2019 and 2020-2024), findings, a three-state Genie benchmark, and the app renamed with a state/DMV picker and a map.

- **Current phase:** Phase 4 (correlations), see "Now: Phase 4" at the end of this item. **Phase 3** (neighborhood layer, branch `v2/phase-3-neighborhoods`, merged into main 2026-12-12 as `56ef2ef`): steps 1 (raw) and 2 (bronze) committed and pushed 2026-12-11 (`6f3c56b`), step 3 (silver) 2026-12-12 (`7241fb8`). **Step 4, gold, is done (2026-12-12, D-044):** `gold.dmv_jurisdiction` (23 rows), `gold.school_neighborhood_poverty` (7,830: one per school and period, tract poverty with margin and reliability), `gold.area_profile` (2,874: 1,437 ZIP areas x 2 periods, 2015-2019 converted to 2020 ZIP areas). Gold rules 47 of 47 pass on `v2_gold_next` (run `v2-p3-gold-1`), published to `v2_gold`. **Approved by Himani 2026-12-12:** the reliability flags (dollars by coefficient of variation 15%/30%, percents by margin of error 5/10 points), the converted-median conditions (80% of residents, 50 households) and the school-to-ZIP matching. Everything about steps 1-3 is in D-043: one raw folder per source with its own manifest, `--sources` on `run_step.py` and `run_dq.py` (default `urban`), the block-based 2010-to-2020 ZIP-area weights (`silver.zcta_crosswalk_2010_2020`), state and county by most residents (`silver.zcta_2020_geography`), ACS cleaning and 2024 dollars (`silver.acs_zcta`, `silver.acs_tract`, `silver.cpi_u_rs`), Zillow period averages with the 12-of-60-months rule (`silver.zillow_zip`), the HRSA crosswalk (`silver.zip_zcta`) and the school tracts (`silver.school_tract_2010/2020/2024`, the last from `scripts/pull_geocode.py`). Runs: bronze `v2-p3-bronze-3` (19 tables with the geocoded schools; 20 of 20 bronze rules pass), silver `v2-p3-silver-1` (4,086,872 rows in, 3 quarantined), silver rules 95 of 95 pass (`v2-p3-silver-1b`). Rebuild: bronze with `python scripts/run_step.py --step bronze --schema-prefix v2_ --raw-root /Volumes/workspace/v2_bronze/raw/urban --manifest raw/v2/urban/manifest.json --sources urban,census,hrsa,zillow`, silver with `--step silver` and the same arguments, then `python scripts/run_dq.py --layer silver --schema-prefix v2_`. Census columns with spaces (`acs_zcta`, `census_zcta_state_*` in bronze) need backticks. Known gaps: a new Zillow download under the same file name with new month columns would be a "revised" file, and the reload does not add columns; register a new download under a dated file name instead. `run_step.pulled_on()` is no longer called (a test still uses it). The silver SQL for the new sources runs whenever silver runs, so silver needs all four sources loaded (true for v2; the live v1 job is not redeployed before Phase 6). Gold rebuild: `run_step.py --step gold` with the same arguments plus `--states 51,24,11 --years 2015-2024`, then `run_dq.py --layer gold --gold-schema gold_next --states 51,24,11 --schema-prefix v2_`, then `--step publish`. Phase 3 approved and merged into main 2026-12-12. **Now: Phase 4** on branch `v2/phase-4-correlations`: `docs/analysis_plan_v2.md` (10 pairs, 5 scopes, 3 periods, inclusion rules, method) drafted 2026-12-12 and revised with Himani's answers (race linked to schools only; DC kept); **approved 2026-12-12**. `analysis/area_correlations.py` (15 unit tests; numpy only) wrote `v2_gold.area_correlations`: 166 rows (150 main + 16 boundary checks), reproducible (a dry run gave identical numbers), 3 minutes. Run: `python analysis/area_correlations.py --schema-prefix v2_` (`--dry-run` prints only). The table is outside the gold_next/publish flow and outside `check_gold.KEYS`, so the gold rules and publish leave it alone. Committed and pushed 2026-12-12. matplotlib 3.11.2 added as a dev dependency (Himani, 2026-12-12; numpy 2.5.5 now pinned too); the venv is made with uv, so install with `uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt` (the venv has no pip, and a bare `pip` reaches the global Python 3.10). `analysis/area_plots.py` (11 unit tests) reads `gold.area_profile` and `gold.area_correlations` and writes 24 figures to `docs/images/findings/` (one scatter per pair and two interval charts, each in light and dark; dataviz reference palette, state shown by color and marker shape) and the table of every result into `docs/findings.md` between the RESULTS markers. Run: `python analysis/area_plots.py --schema-prefix v2_` after `area_correlations.py`. `docs/findings.md` written 2026-12-12. **Phase 4 approved by Himani and merged into main 2026-12-12 (D-046).** Points for her: the change rows are weak even for the check pairs (P4/P5 change 0.13-0.21), which the findings say limits every change result; P6's change compares a real-dollar change with a percent change (as the plan fixed), so it is weak by construction; the DMV region's P1 change is +0.17 against −0.11 for the three states. D-045: `area_profile` gained students' race shares and MEPS coverage over MEPS years only; gold 47 of 47 pass. Phase 2 is done and approved (2026-12-11, D-042), merged into main. Phase 1: D-041. Phase 0: D-040.
- **v2 lives in `v2_` schemas** (`v2_bronze`, `v2_silver`, `v2_gold_next`, `v2_gold`, `v2_ops`; raw files in `v2_bronze.raw`, local copy in `raw/v2/urban`). Do **not** run `databricks bundle deploy` from a v2 branch: that would change the live v1 job and app. Rebuild v2 from the laptop:
  ```bash
  export DATABRICKS_CONFIG_PROFILE=<profile> MSYS_NO_PATHCONV=1
  A="--schema-prefix v2_ --raw-root /Volumes/workspace/v2_bronze/raw/urban --manifest raw/v2/urban/manifest.json --states 51,24,11 --years 2015-2024 --run-id v2-<id>"
  python scripts/run_step.py --step silver $A && python scripts/run_dq.py --layer silver --schema-prefix v2_
  python scripts/run_step.py --step gold $A && python scripts/run_dq.py --layer gold --gold-schema gold_next --states 51,24,11 --schema-prefix v2_
  python scripts/run_step.py --step publish $A
  ```
- **Now: Phase 5** on branch `v2/phase-5-genie` (Phase 4 merged into main 2026-12-12 as `465f2b6`, D-046). Built 2026-12-12, D-047, **not committed; waiting for Himani's review**:
  - **v2 tooling:** `--schema-prefix v2_` on `scripts/genie_space.py`, `eval/run_eval.py`, `eval/validate_questions.py` and `eval/rescore_runs.py`. The build space "Virginia School Enrollment Explorer (v2 build)" (deployed, reads `workspace.v2_gold`) is separate from the live space; its ID is not written to the bundle overrides. Runs go to `v2_ops.genie_eval_runs` and the volume `v2_ops.eval_artifacts` (created by `sql/governance/v2_schemas.sql`).
  - **Benchmarks (approved by Himani before any was asked):** `eval/questions_dmv.csv` (96 questions, 48 groups, 42 test) and the Virginia sets adapted to three states, `eval/questions_va.csv` and `eval/questions_change_dev_va.csv` (same IDs as v1; the v1 files are unchanged).
  - **Space:** 12 tables (+ `dmv_jurisdiction`, `school_neighborhood_poverty`, `area_profile`; `area_correlations` left out), instructions with neighborhood rules and a "Questions to decline" section, 22 examples. The app allow-list, `grants.sql` and `check_grants.py` list the three tables (repo only). Sample questions unchanged (the app shows them; they change with the Phase 6 rename).
  - **Results:** dev 48 → 52 → 54, 53 of 54; Virginia dev 29 of 32 (twice); Virginia change 10, 11 of 12. **Test, asked once: three-state 38 of 42 (90.5%), Virginia 16 of 19.** Both test splits are now used: tune on dev only. Log: `docs/eval/changelog.md` (v2 section).
  - **Scorer changes:** half-up rounding; numbers from the question are not claims in a decline (365 stored v2 answers re-scored, 1 changed); empty replies labeled. v1's stored runs cannot be re-scored against live gold (the repo's gold SQL uses the v2 table names; live v1 gold still has `division_*`).
  - **Floors:** three v2 sets in `eval/baseline.json` (`schema_prefix` v2_): `dmv_dev` 50, `va_dev` 27, `va_change_dev` 9. `python eval/check_regression.py --set dmv_dev`.
  - Spark SQL joins `'a''b'` into `ab`, so an apostrophe in a SQL literal needs double quotes ("Prince George's County Public Schools").
  - **Charter and Title I tuning (D-048, after the commit `627d7ab`, not committed):** new dev-only set `eval/questions_charter_title_dev.csv` (14); charter rule added (8 of 8 charter questions in four runs, from 2 of 8); Title I counts after 2021-22 now decline. Final space: tuning set 13 of 14, three-state dev 54, Virginia dev 28, change 11. Floors: `charter_title_dev` 12.
  - **Known misses:** q411 (Title I ranking for 2022-23 answered with 2021-22; two wordings tried), d22 used the latest year once, d37 counted schools by postal ZIP, and v1's layout failures (q006, q009, q011, q020, change questions as two rows). Genie sometimes sends an empty reply (only suggested questions) or a FAILED status.
- **Waiting for the Phase 6 switch-over (D-042, D-043):** the job now pulls `nhgis_2010,nhgis_2020` by default and has a `sources` parameter (default `urban`; v2 sets `urban,census,hrsa,zillow`, and the Census, geocoder and HRSA pulls need tasks: `pull_geocode.py` reads the Urban raw files, so it runs after the Urban pull); `ops_maintenance` backs up all 19 bronze tables (23 tables in all). From D-044 and D-047: the three neighborhood gold tables are in `grants.sql`, the Genie space and the app allow-list in the repo only, and `gold.dataset_info.source` still credits only the Urban Institute (Census, HRSA and Zillow credits are needed before the app shows neighborhood data). Also from D-042: the Genie space and app allow-list list the two new measure tables, `grants.sql` grants them, the job's default datasets include `meps,saipe`, and `ops_maintenance` backs up `bronze.meps` and `bronze.saipe`. None of this is applied to the live v1 workspace yet: the live gold has no measure tables. Also at the switch-over: README, runbook and the handoff's v1 sections still say 7 gold tables.
- **Live silver tests** (`tests/integration`) create the MEPS and SAIPE test tables from column lists, so they run against either bronze.
- **Census key: done (2026-12-11).** Stored as the Databricks secret `education-data-explorer/census-api-key` (the `education-pipeline` principal already has READ on the scope). Tested from the laptop: ACS 5-year 2015-2019 and 2020-2024 both answer for DC. Not saved on the laptop; read it from the secret. No secrets page exists in the Databricks UI; add or rotate secrets with `databricks secrets put-secret` (on PowerShell, `Read-Host -AsSecureString` keeps the key off screen).
- **Zillow: approved 2026-12-11** (D-040). Downloaded by hand in a browser, never by script; Claude asks for the file in Phase 3.
- **Open for Phase 3:** how to convert 2010 ZIP areas to 2020 ones (population weights), and 2020 population for the "most residents" rule. Options in `feasibility_v2.md`.
- **The app was restarted on 2026-12-11** for the map-tile check (it stops again after 24 hours on Free Edition).
- **Working style for v2:** one branch per phase, merged after Himani's review.

## Where we are

Phases 0 to 9 are done and pushed (2026-12-02). The open items are cleared (D-029, D-030). Phase 10's README and evaluation report are written, and its portfolio pieces are skipped for now. **The project is tagged `v1.0.0`** ([release notes](release_notes.md)). Done: the grant drift check, the CI workflow, the smoke test (PASS) and [`runbook.md`](runbook.md). The rebuild rehearsal is also done (D-028: rebuilt in 12 minutes, tables identical). CI is green on GitHub. **A security review followed (D-031):** rate limits, a shared answer cache, a gold-only check on Genie's SQL, safe rendering, stricter script inputs and CI hardening. It is pushed (`ca2fd58`) and deployed. **The follow-up (D-032) closed open items 8 to 15:** 90-day retention with redaction, both jobs running as the service principal `education-pipeline`, weekly backups into `ops_backup`, a daily `ops-maintenance` job with monitoring rules, Python 3.12, an event volume for the app (no table access), and identifiers out of git.

**The app:** `enrollment-explorer` on Databricks Apps; its URL is in `databricks apps get enrollment-explorer` (field `url`; workspace sign-in required). Free Edition stops apps 24 hours after they start; restart with `databricks bundle run explorer`.

**Headline result:** Genie answers **17 of 19 held-out test questions (89.5%)** and 28 of 32 dev questions (87.5%) correctly, at a median of about 15 s per question. It declined all 9 out-of-scope questions and asked which Richmond was meant 2 of 2 times. Dev accuracy rose from 65.6% (table comments only) to 87.5% over 5 logged changes. See [`eval/changelog.md`](eval/changelog.md).

- **Pipeline:** a Databricks job (`education-pipeline`; its ID is in `databricks bundle summary`; development mode adds a `[dev <user>]` prefix to the name in the UI), run as the service principal `education-pipeline` (D-032). It is defined as an Asset Bundle in `databricks.yml` and `jobs/`. It builds bronze, silver and gold and checks each layer before building the next (53 rules since D-033). Failures email the owner. The last real run took 7.9 minutes and all rules passed.
- **Genie space:** "Virginia School Enrollment Explorer" (its ID is `genie_space_id` in the gitignored overrides file). It is defined in `genie/` and deployed with `python scripts/genie_space.py deploy`. That finds the space by title, and writes its ID into the gitignored `.databricks/bundle/dev/variable-overrides.json` for the app's bundle resource. On a new machine, run it before the first `databricks bundle deploy`. It holds the 7 gold tables (race by grade added in D-033), the instructions, 11 example SQL pairs and 4 sample questions. Smoke test 3 of 3: a correct lookup, a clarifying question for "Richmond", and a decline for an out-of-scope question.

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, plus `manifest.json` | 40 of 40 checksums |
| Bronze, silver, gold | 4, 6 (plus 10 dimension tables and the quarantine) and 7 tables; 1,271,837 raw rows since race by grade (D-033) | 5, 25 and 23 data-quality rules |
| Ops | `ops.run_log`, `ops.dq_results`, `ops.bronze_loads`, `ops.app_events` (loaded daily from the volume `ops.app_event_files`, 90-day retention), snapshots in `ops_backup` | Written by every job run; the daily `ops-maintenance` job runs 7 `monitor` rules |
| Genie | One space over gold, final configuration deployed | `scripts/genie_space.py check --live` (10 of 10 examples run) |
| Evaluation | `eval/run_eval.py`, `ops.genie_eval_runs` (7 runs recorded) | Test 17 of 19, dev 28 of 32 |
| App | `app/` (Streamlit; `guard.py` holds the limits, cache and SQL check), `resources/explorer.app.yml`, `sql/governance/grants.sql`, `gold.dataset_info`, `ops.app_events` | 39 + 38 (guard) unit tests, 5 of 5 live headless tests |
| Benchmark | `eval/questions.csv`: 51 questions, 32 dev and 19 test | `eval/validate_questions.py --live` |
| CI | `.github/workflows/ci.yml` (Python 3.12; ruff, sqlfluff, pytest, pip-audit, gitleaks; actions pinned to SHAs), `.github/dependabot.yml` | See the latest commit's checks on GitHub |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-039).

## Restarting the app (do this first if the app link shows "stopped")

Free Edition stops every app **24 hours after it starts**. The app, its code and its grants are kept; only the compute stops. To start it again, from the repo folder:

```bash
export DATABRICKS_CONFIG_PROFILE=<profile> MSYS_NO_PATHCONV=1
databricks bundle run explorer        # redeploys the code in app/ and starts the app (about 1-2 minutes)
databricks apps get enrollment-explorer   # compute_status ACTIVE and app_status RUNNING means it is up
```

If the CLI says the refresh token is invalid, first run `databricks auth login --profile <profile>`. Starting the app from the Databricks UI (Compute, Apps, enrollment-explorer, Start) also works.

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

From the security review (D-031), all closed in D-032 on 2026-12-02:

| # | Weakness | Resolution |
|---|---|---|
| 8 | Questions kept forever; people can type personal details | **90-day retention** (Himani's choice on the builder's suggestion), daily delete and VACUUM, emails and phone numbers redacted before storing, app events not backed up. Rule `monitor.app_events_past_retention`. |
| 9 | The pipeline ran as Himani's own account | **Both jobs run as the service principal `education-pipeline`**, which owns the five project schemas and nothing else. Himani keeps full rights on them. |
| 10 | No backups of what cannot be rebuilt | **Weekly dated DEEP CLONE snapshots** of the ops tables and bronze in `ops_backup`, 5 kept. Restore steps and an offsite raw copy are in the runbook. Rule `monitor.days_since_backup`. |
| 11 | Monitoring covered the job only | **Daily `ops-maintenance` job** with 7 `monitor` rules (failed answers, withheld answers, rate limits, retention, backup age, pipeline health) and the grant drift check. Failures email. |
| 12 | Python 3.10 past end of life | **Python 3.12** in CI and the local `.venv`. |
| 13 | The app could read `ops.app_events` | **Narrowed:** the app has no access to the table. It writes event files to `ops.app_event_files`, which needs WRITE and READ VOLUME in Unity Catalog (no write-only path exists, tested). So it can read at most about two days of redacted events waiting there. Himani chose this over encrypting the files. |
| 14 | Synchronous event writes (about 1.5 s each) | **Background thread** and a file write instead of a warehouse statement. Events reach the table the next morning. |
| 15 | Identifiers in public docs | **Removed** from `databricks.yml` and the docs; the values are in the gitignored `docs/local_facts.md`. Older commits still hold them; history was not rewritten. |

From the outside review of 2026-12-03. Batches A (D-034), B (D-035) and C (D-036) are done:

| # | Item | Resolution |
|---|---|---|
| 16 | Gold went live before its checks | **Fixed** (D-035): built in `gold_next`, checked, then published; rollback with RESTORE |
| 17 | The app could read pending event files | **Fixed** (D-035): events sealed with a public key; the private key is a secret only the pipeline reads |
| 18 | Genie conversations never expired; schema-wide SELECT | **Fixed** (D-035): the app expires its conversations after 90 days; SELECT granted per table |
| 19 | Retention waited on loading; backup monitor too coarse | **Fixed** (D-035): retention runs regardless; backup age per table |
| 20 | Ledger and load gaps | **Fixed** (D-035): lost rows reloaded, atomic swap, raw-root match, IDs checked before padding, atomic file writes, empty refresh fails, redirect/pagination/size limits, all chunks read, statement deadlines, unique test schemas |
| 21 | Weak evidence | **Fixed** (D-035): full evaluation artifacts with checksums; smoke test requires a complete published run and a daily-job heartbeat. Genie is still smoke-tested as the maintainer (no way to sign in as the app) |
| 22 | Portfolio: no demo video, no way to explore without Databricks, no fresh benchmark | **Done** (D-036): offline demo mode, README screenshots, a video script (Himani records it), and a fresh held-out benchmark asked once: 21 of 24 |
| 23 | Genie gets "change between two years" wrong: it uses the latest year instead of the one named, and MIN/MAX turns a fall into a rise | **Fixed** (D-037): one narrowed instruction line, one example, and a clarified growth rule. Wrong answers on 12 new dev questions fell from 6 in 24 to 1 in 24; the original dev split held at 27 of 32. One residual: the end year was swapped once (Newport News) |

Also left: nothing outside Databricks watches the daily job (the smoke test checks its heartbeat when a person runs it), and publishing is table by table, not one transaction.

Also found while clearing item 4: the workspace folder `education-data-explorer/scripts` held older copies of four repo scripts, uploaded by hand for the Phase 1 pull. The bundle had replaced them, so they were **deleted** with Himani's approval (2026-12-02).

## Next

**v2:** see the v2 section at the top of this file. The v1 note below still stands.

Phase 10's README ([`README.md`](../README.md)) and [`evaluation_report.md`](evaluation_report.md) are done. Himani asked to **skip the portfolio pieces for now** (LinkedIn or Substack draft, resume bullets, one-page case study, and recording the video; its script was written in D-036, [`demo_video_script.md`](demo_video_script.md)). Pick them up when asked. The evaluation report and metrics hold every number they would need.

## Facts to carry into later phases

- **Genie answers:** median about 15 s per question through the API, 90th percentile about 20 s. Genie matched names with ILIKE and showed `school_year_label`, as instructed.
- **Re-running the evaluation:** `python eval/run_eval.py --label <what changed> --sections tables,instructions,examples,samples` (dev only). The test split refuses to run without `--final` and has already been used once, so treat any later test run as seen.
- **Keeping the score honest (D-023):** never put a benchmark question or gold SQL into the space. `genie_space.py check` and a unit test enforce this. Tune on dev only and run test once.
- **App:** its service principal's application ID is in `databricks apps get enrollment-explorer` (`service_principal_client_id`). A new app identity needs `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<id>`. Run the live app test with `RUN_APP_TESTS=1 GENIE_SPACE_ID=... DATABRICKS_WAREHOUSE_ID=... pytest tests/integration/test_app_live.py`. Streamlit 1.67.0 is installed in the project's `.venv` (Python 3.12).
- **Windows Git Bash:** set `MSYS_NO_PATHCONV=1` before `databricks api`, `databricks fs` and `databricks bundle run --params ...=/Volumes/...` (D-022).
- **CLI login:** signing in on the Databricks website does not renew the CLI. When the CLI says the refresh token is invalid, run `databricks auth login --profile <profile>` in a terminal.
- **Alert email:** lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). On a new machine, create that file before `databricks bundle deploy`, or the deploy fails for lack of the variable.
- **Commits:** authored by him-agni only, with no co-author trailers. Git commands run only with Himani's approval.
- **Pipeline identity (D-032):** the jobs run as the service principal `education-pipeline`. If a deploy says "must have 'servicePrincipal.user' role" or a task says "does not have access to Databricks Workspace", see runbook step 1b. Scratch runs with `schema_prefix=test_` are done from a laptop (as Himani), because the principal cannot create schemas.
- **App events (D-032):** the app writes files to `ops.app_event_files`; they reach `ops.app_events` when `ops-maintenance` runs (daily 06:00 New York, or `databricks bundle run ops_maintenance`).

## How to resume

```bash
export DATABRICKS_CONFIG_PROFILE=<profile> MSYS_NO_PATHCONV=1
databricks auth profiles                       # is the profile Valid: YES?
pytest                                         # expect 409 passed, 17 skipped (Python 3.12)
databricks bundle validate && databricks bundle deploy
databricks bundle run education_pipeline       # full rebuild and checks, about 8 minutes
python scripts/run_dq.py --layer gold --no-record   # rules for one layer, from a laptop
python eval/validate_questions.py --live
python scripts/genie_space.py check --live     # space definition, leak check, examples run
python scripts/genie_space.py deploy           # push genie/ to the space
python scripts/smoke_test.py                   # after any deploy: app, Genie, pipeline, grants
python scripts/check_grants.py                 # app grants on the inspected objects match grants.sql
databricks bundle run explorer                 # deploy the app code and (re)start the app
databricks bundle run ops_maintenance          # load app events, retention, backups, monitor rules, grant check
python eval/run_eval.py --label check --sections tables,instructions,examples,samples   # dev split, about 10 min
```

- **Identifiers are not in git (D-032, item 15).** `<profile>` is the CLI profile (`databricks auth profiles`). On the owner's machine, the profile name, workspace URL, app URL, warehouse, job and space IDs are in the gitignored [`local_facts.md`](local_facts.md). Elsewhere: `databricks auth describe` (host), `databricks warehouses list`, `databricks bundle summary` (job IDs), `databricks apps get enrollment-explorer` (URL).
- Workspace catalog `workspace`; warehouse "Serverless Starter Warehouse"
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
| 2026-12-02 (later) | D-031 committed (`ca2fd58`) and deployed. D-032 closed items 8-15: 90-day retention and redaction, the `education-pipeline` service principal (both jobs; full pipeline run 48 of 48), weekly backups, the daily `ops-maintenance` job with 7 monitor rules (5 of 5 tasks green), Python 3.12, a write-only event volume with background writes, identifiers out of git. Smoke test PASS. 319 unit tests, 5 of 5 live app tests. |
| 2026-12-02 (later) | CI's first `pip-audit` run failed on 63 known vulnerabilities (Streamlit, Pillow, sqlfluff). Upgraded to Streamlit 1.67.0, Pillow 13.0.0 and sqlfluff 4.5.0: 0 vulnerabilities, all tests and the live app checks pass, and the app was redeployed. |
| 2026-12-02 (later) | Himani's question on the deployed app was answered correctly (Fairfax has 0 charter schools in 223) but not logged: Unity Catalog needs READ VOLUME to write a file (confirmed with a throwaway principal, then removed). Himani chose to grant READ VOLUME over encrypting events (D-032 correction). Grants match (6). |
| 2026-12-03 | Event logging verified on the deployed app. D-033: race by grade, from the pull through a new gold table to Genie. 53 rules pass. Dev 27 of 32, against 26 for the old space the same day. Fairfax elementary: 17.22% Asian. |
| 2026-12-03 (later) | Outside review (about 8/10). Batch A (D-034): allow-list on Genie's SQL, plain-text rendering, redaction before Genie, a tightened scorer with all 371 stored answers re-scored (1 changed, final unchanged), group-level reporting, narrower claims, feasibility app pinned. Batch B listed as items 16-22. |
| 2026-12-03 (later) | Batch B (D-035): gold staged and checked before publishing, sealed event files (secret-held private key), per-table app grants and Genie conversation expiry, per-table backup check and independent retention, loading gaps closed, full evaluation artifacts with checksums, and a stricter smoke test with a heartbeat. All live-tested; smoke test PASS on 64 objects. |
| 2026-12-03 (later) | Batch C (D-036): offline demo mode with answers checked against gold, README screenshots, a video script, the bar-chart fix (it plotted the wrong measure), and a fresh held-out benchmark approved by Himani and asked once: 21 of 24, with all failures on "change between two years" (item 23). |
| 2026-12-03 (later) | Item 23 (D-037): "change between two years" fixed on a new 12-question dev set (wrong answers 6 to 1 in 24), after two regressions were found and undone along the way. Original dev split unchanged at 27 of 32. |
| 2026-12-04 | D-038: regression baseline with a checker (replays catch both of 2026-12-03's regressions), targets with current measurements, two postmortems, and a README section on known limits and deliberate choices. |
| 2026-12-04 (later) | D-038 continued: MLflow tracing per question built and tested, then switched off in the app, because Free Edition apps cannot reach MLflow's trace storage (found with two live questions; Himani chose off and documented); and a list-price cost report ($0.008 per answer). D-039: a monthly Urban source check in `ops-maintenance` (all 10 years match), and a monthly thumbs-down review into gitignored candidates. 409 unit tests. Deployed; smoke test PASS; regression check holds. Pushed as `8db2a18`; CI green. Open postmortem follow-up (alert when the app is used but no events arrive) left on purpose: it would widen the pipeline principal's access (D-039). Project considered complete; only the skipped portfolio pieces remain. |
| 2026-12-10 | Full project review before building further. Doc drift fixed: build plan status table (stray row, Phase 7 approval, post-v1.0.0 summary, demo video script), unit test count 390 to 409 in the README, handoff and metrics, the app resource's warehouse description (events go to a volume since D-032), "six gold tables" in two script docstrings, and a misplaced comment in `app/config.py`. No behaviour change. 409 unit tests pass. |
| 2026-12-11 | v2 plan approved after two changes: housing data for all of VA, MD and DC (not just the 23 DMV jurisdictions, which become a region tag), and the analysis period 2015-16 to 2024-25 split into two non-overlapping periods. Saved as `build_plan_v2.md`; branch `v2/phase-0` opened. Waiting on the Census key. |
| 2026-12-11 (later) | Census key stored as a secret and tested. Zillow approved (by hand download, credited). Phase 0 checks run and written to `feasibility_v2.md`, decisions in D-040: all sources reachable from Databricks except Zillow; MEPS ends 2022-23; EDGE ended 2021-22 and is replaced by each school's census-tract ACS poverty (Himani's choice); HRSA crosswalk (99.5% of school ZIPs match directly); large 2020 ZIP-area redraw; Genie allows 50 tables; the app has no CSP. Himani approved Phase 0; merged into main, `v2/phase-1-states` opened. |
| 2026-12-11 (later) | Phase 1 built in `v2_` schemas (Himani chose separate schemas): VA, MD, DC pulled (2,404,679 rows; VA files identical to v1), division renamed to district, district rule with charter districts and the latest type, total enrollment without adult education (Himani's choice, after finding DC's inconsistent totals), per-state rules. Bronze 5, silver 25, gold 23 rules pass; 33 of 33 benchmark queries identical; MD within 28 of MSDE, DC by sector within 0.7%. D-041. Approved, merged into main and pushed. |
| 2026-12-11 (later) | Phase 2 built (D-042), Himani approved the work list and five choices. MEPS (2015-2022) and SAIPE (2015-2024) pulled into their own raw folders; teacher FTE, lunch counts, ZIP and coordinates back in silver; new gold `district_year_measures` and `school_year_measures`. Found and fixed: three Virginia SAIPE areas served by another district (mapped), SAIPE counts arriving as decimals (were NULL; a rule now catches it). Teachers within 0.1-0.4% of NCES; SAIPE identical to the Census API. Bronze 7, silver 36, gold 32 rules pass; 430 unit tests and 16 live silver tests pass. Scope guard and Genie updated in the repo only. Approved, merged into main and pushed. |
| 2026-12-12 | Phase 3 steps 1-2 committed and pushed (`6f3c56b`); Himani agreed the 12-of-60-months Zillow rule. Step 3, silver (D-043): 22 schools new in 2024-25 placed by the Census geocoder (`pull_geocode.py`, new bronze table); R-CPI-U-RS read from BLS (corrected 2026-04-03 values); 15 new silver tables (13 from bronze, 2 built from them); 5 new rules; silver 95 of 95 pass; HRSA's 3 repeated rows counted as known. 496 unit tests. |
| 2026-12-12 (later) | Phase 3 step 3 committed and pushed (`7241fb8`). Step 4, gold (D-044): `dmv_jurisdiction`, `school_neighborhood_poverty`, `area_profile`; 2015-2019 converted to 2020 ZIP areas (checked against unchanged ZIP areas: income within 0.15% at the median); converted medians need 80% of residents and 50 households (46 tiny ZIP areas were borrowing a neighbor's value); percents judged by margin in points, not CV (CV would flag most low-poverty tracts). Gold 47 of 47 pass, published to `v2_gold`. 496 unit tests. |
| 2026-12-12 (later) | Phase 4 (D-045): analysis plan written before computing, revised with Himani's answers and approved (10 pairs incl. residents' vs students' race shares, 5 scopes, 3 periods). The eligibility scan caught the MEPS coverage condition failing the late period (redefined over MEPS years). `area_profile` gained students' race shares. `analysis/area_correlations.py` wrote 166 results; check pairs strong (P4 +0.77, P5 +0.77, P6 +0.97, all three states, early); boundary check moves rho by 0.04 at most. 511 unit tests. |
| 2026-12-12 (later) | Phase 4 script committed and pushed (`9b166fc`); matplotlib 3.11.2 added as a dev dependency (venv is uv-made: install with `uv pip install --python .venv/Scripts/python.exe`). `analysis/area_plots.py`: 10 scatter plots and 2 interval charts, light and dark (24 PNGs), palette validated with the dataviz validator (3 slots, all pairs); the results table is generated into `findings.md`. `docs/findings.md` drafted, every number checked against the table; waiting for Himani's review. 522 unit tests. |
| 2026-12-12 (later) | Phase 4 approved, merged into main (`465f2b6`, D-046). Phase 5 started on `v2/phase-5-genie`: `--schema-prefix` for the space, eval and validator scripts (a separate v2 build space; live space and app untouched); three-state benchmark draft (96 questions) and the Virginia sets adapted to three states, every gold SQL run on `v2_gold`; waiting for Himani's review. 524 unit tests. |
| 2026-12-12 (later) | Phase 5: Himani approved the benchmark. Instructions, 12 tables and 22 examples for the v2 build space (deployed separately; live space and app untouched). Dev 48 → 54/53 of 54 over two changes; test asked once: three-state 38 of 42, Virginia 16 of 19. Scorer: half-up rounding, question numbers not claims (re-scored, 1 change), empty replies labeled. Floors for three v2 sets; the regression check tells v1 and v2 runs apart. D-047. 532 unit tests. Not committed; waiting for Himani's review. |
| 2026-12-12 (later) | Phase 5 committed and pushed (`627d7ab`). Charter and Title I tuned on a new dev-only set (D-048): charter rule (8 of 8), Title I counts after 2021-22 decline; q411 (Title I ranking) still a known miss, a second change reverted. Final: tuning 13 of 14, three-state dev 54, Virginia dev 28. Not committed. |
