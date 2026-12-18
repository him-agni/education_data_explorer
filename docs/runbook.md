# Runbook

Written for: whoever operates the DMV School Explorer (v2, live since the switch-over on 2026-12-13, [`switchover_v2.md`](switchover_v2.md)): running it, restarting it, changing it, or fixing it when the failure email arrives. It assumes a laptop with this repo, the Databricks CLI and Python. Design reasons are in [`decision_log.md`](decision_log.md), numbers in [`metrics.md`](metrics.md).

Every command below runs from the repo folder, after this setup:

```bash
export DATABRICKS_CONFIG_PROFILE=<profile> MSYS_NO_PATHCONV=1   # your CLI profile (databricks auth profiles); MSYS_NO_PATHCONV only on Windows Git Bash
source .venv/Scripts/activate        # or .venv/bin/activate on macOS/Linux
databricks auth profiles             # the profile must say Valid: YES
```

If the profile says `Valid: NO`, or a command says the refresh token is invalid, run `databricks auth login --profile <profile>` in a terminal. Signing in on the Databricks website does not renew the CLI.

## What runs where

| Piece | Where | Defined in |
|---|---|---|
| Raw files: one folder per source, each with its `manifest.json` (234 files) | Volume `/Volumes/workspace/bronze/raw/`: `urban/`, `census/`, `hrsa/`, `zillow/` | `scripts/pull_urban.py` (in the job), `pull_census.py`, `pull_geocode.py`, `pull_hrsa.py` (laptop), `register_download.py` (Zillow, downloaded by hand) |
| Pipeline: bronze, silver, gold (built in `gold_next`, checked, then published), data-quality checks | Databricks job `education-pipeline` (serverless, runs as the service principal `education-pipeline`) | `databricks.yml`, `jobs/education_pipeline.job.yml`, `sql/`, `scripts/run_step.py`, `scripts/dq.py` |
| Pipeline records | `ops.run_log`, `ops.dq_results`, `ops.bronze_loads` (raw files loaded, with checksums) | `sql/ops/010_ops_tables.sql` |
| Genie space "DMV School Explorer" | Databricks Genie, over 12 gold tables | `genie/`, `scripts/genie_space.py` |
| The v1 space, archived | "Virginia School Enrollment Explorer (v1, archived)" over `v1_gold` (v1 gold cloned at the switch-over; raw files in `v1_gold.raw`) | `sql/switchover/` |
| The v2 build schemas | `v2_bronze`, `v2_silver`, `v2_gold_next`, `v2_gold`, `v2_ops` and the build space "DMV School Explorer (v2 build)": where Genie changes are tuned before the live space | `--schema-prefix v2_` on the scripts |
| App `dmv-school-explorer` | Databricks Apps (sign-in required) | `app/`, `resources/dmv_explorer.app.yml` |
| App records | event files in the volume `ops.app_event_files`, loaded daily into `ops.app_events` (90-day retention) | `app/events.py`, `scripts/ops_maintenance.py` |
| Housekeeping and monitoring | Databricks job `ops-maintenance`, daily at 06:00 New York time: load app events, retention (events, and traces if any), weekly backups into `ops_backup`, `monitor` rules, grant drift check, and on the 1st of each month the Urban source check (D-039) | `jobs/ops_maintenance.job.yml`, `scripts/ops_maintenance.py`, `scripts/dq.py` (`monitor_rules`) |
| Access for the pipeline | the service principal owns `bronze`, `silver`, `gold`, `gold_next`, `ops`, `ops_backup` | `sql/governance/pipeline_grants.sql` |
| Access for the app | Unity Catalog grants | `sql/governance/grants.sql`, checked by `scripts/check_grants.py` |
| Question traces: **off on Free Edition** (the app cannot reach MLflow's trace storage) | MLflow experiment `/Shared/enrollment-explorer-traces`, 90-day expiry | `app/tracing.py`, `scripts/setup_tracing.py` (D-038) |
| Evaluation history | `ops.genie_eval_runs` (v1 and the live space), `v2_ops.genie_eval_runs` (the build space); regression floors in `eval/baseline.json` | `eval/run_eval.py`, `eval/check_regression.py` |
| CI | GitHub Actions on Python 3.12: ruff, sqlfluff, pytest, pip-audit, gitleaks; Dependabot weekly | `.github/workflows/ci.yml`, `.github/dependabot.yml` |

## Everyday tasks

### Restart the app (it stops by itself after 24 hours)

Free Edition stops every app 24 hours after it starts. Nothing is lost; only the compute stops.

```bash
databricks bundle run dmv_explorer        # from main: redeploys app/ and starts it, about 1-2 minutes
databricks apps get dmv-school-explorer   # compute_status ACTIVE and app_status RUNNING = up
```

The Databricks UI also works: Compute, Apps, dmv-school-explorer, Start. If the app then says it "has not been deployed yet" (Free Edition stops it "due to workspace or account status" when it pauses the workspace; sign in to the web UI first, see "Free Edition limits that matter"), use `bundle run`, which deploys the code again.

### Check that everything works

```bash
python scripts/smoke_test.py               # the app dmv-school-explorer by default
```

It checks four things: the app is running and needs sign-in, Genie answers three known questions correctly, the latest pipeline run passed every rule (the full counts come from the job's own defaults and the volume manifests), and the app's grants match `grants.sql`. The class-size check occasionally fails on a correct reply that ends with an offer ("would you like to see that instead?"), which it reads as a clarifying question: read the reply before acting. It takes about a minute and exits 1 on any failure.

### See the last pipeline run

```sql
SELECT step, status, rows_in, rows_quarantined, rows_out, message
FROM ops.run_log WHERE run_id = (SELECT max_by(run_id, started_at) FROM ops.run_log);

SELECT layer, rule_id, observed, status, detail
FROM ops.dq_results WHERE run_id = (SELECT max_by(run_id, checked_at) FROM ops.dq_results)
ORDER BY status DESC, rule_id;
```

### See what people asked the app

```sql
SELECT created_at, event_type, outcome, rating, latency_seconds, question
FROM ops.app_events ORDER BY created_at DESC LIMIT 50;

-- limits, cache hits and withheld answers per day (D-031)
SELECT date(created_at) AS day, event_type, outcome, COUNT(*) AS n
FROM ops.app_events GROUP BY ALL ORDER BY day DESC, n DESC;
```

### See one question step by step (D-038)

**Off on Free Edition:** `TRACE_EXPERIMENT` is empty in `app/app.yaml`, because the app cannot reach the cloud storage MLflow uploads trace contents to. Use `ops.app_events` (above) instead. On a workspace where the app can reach it: set `TRACE_EXPERIMENT` to `/Shared/enrollment-explorer-traces`, add `mlflow-skinny==3.18.0` to `app/requirements.txt` (not `mlflow-tracing`: the Apps image ships `mlflow-skinny`, and the two clash), run `python scripts/setup_tracing.py`, and redeploy.

Once on, in the workspace: **Experiments**, `/Shared/enrollment-explorer-traces`, the **Traces** tab. Each trace is one question: `answer_question` (the redacted question and the outcome: answered, cached, blocked, withheld) and inside it `genie` (the SQL Genie wrote, the row count, how long it took, any error). Traces hold no result rows. Tracing is off in demo mode, and a tracing failure never stops an answer.

### Monthly (D-039)

| Task | Command | What to do with it |
|---|---|---|
| Review thumbs-down answers | `python scripts/feedback_review.py --days 31` | It writes `eval/candidates/feedback-<date>.csv` (gitignored: what people typed). For each real miss, rewrite the question in your own words, write the correct SQL against gold by hand, and add it to a **dev** split. Never to a held-out set: you have seen it. |
| Cost at list price | `python scripts/cost_report.py --days 31` | Genie cost per day and per answer. Compare with the target in [targets.md](targets.md). |
| Urban source check | automatic: the `source` task of `ops-maintenance` on the 1st; by hand: `python scripts/ops_maintenance.py --task source --force` | When it fails, see the failure table below. |

## Rebuilding and refreshing data

| Goal | Command |
|---|---|
| Rebuild everything from the raw files already in the Volume (about 28 minutes) | `databricks bundle run education_pipeline` |
| Pull every source again (Urban, Census, geocoder, HRSA; about 57 minutes, then the rebuild), then rebuild | `databricks bundle run education_pipeline --params pull=true` |
| Add a new school year once Urban publishes it, for example 2025 | `databricks bundle run education_pipeline --params pull=true,years=2015-2025` |
| Rehearse the whole pipeline in scratch schemas, without touching the real tables | create the schemas `test_bronze`, `test_silver`, `test_gold` and `test_ops`, then `databricks bundle run education_pipeline --params schema_prefix=test_` |

After a new year is added, check three more things, because they assume 2015-2024:
- the year range in the gold rule `gold.years_present` (job parameter `years`)
- the year ranges written into `genie/instructions.md`
- the intro text in `app/config.py`

Then redeploy the space on the build schemas first (`--schema-prefix v2_`), rerun the dev sets, then deploy the live space (see "Deploying changes").

**Neighborhood sources** are pulled by the job with `pull=true` since v2 Phase 8 (D-052): after Urban, the tasks `pull_census` (the key comes from the secret `education-data-explorer/census-api-key`, which the pipeline principal can read), `pull_geocode` and `pull_hrsa` write into the `census` and `hrsa` folders beside `bronze.raw/urban`. Measured in the cloud on 2026-12-13: Urban 50.6 minutes, Census 5.7, geocoder 0.4, HRSA 0.3, and all 233 files byte-identical to the laptop pulls. The Zillow file is still downloaded by hand (below). The same scripts run from the laptop:
```bash
python scripts/pull_census.py --out raw/v2/census          # ACS and geography; reads the Census key from the secret education-data-explorer/census-api-key
python scripts/pull_geocode.py --urban raw/v2/urban --out raw/v2/census   # tracts for schools Urban has not geocoded yet
python scripts/pull_hrsa.py --out raw/v2/hrsa
python scripts/register_download.py raw/v2/zillow/<file>.csv --dataset zhvi_zip --source https://www.zillow.com/research/data/ --downloaded-on <date>
databricks fs cp -r raw/v2/census dbfs:/Volumes/workspace/bronze/raw/census --overwrite   # and hrsa, zillow
```
The Zillow file is downloaded by hand in a browser, never by script (Zillow's terms, D-040). A new ACS period (for example 2021-2025) also needs the period lists in the silver and gold SQL and the Genie instructions changed; plan it as a change, not a refresh.

**Revised source files** (D-029): if Urban revises a year, re-pull it (`pull=true,years=<year>`). The bronze step compares each file's checksum with the ledger `ops.bronze_loads`, deletes the revised file's old rows and reloads just that file. Its log line reads `raw files: ... 1 revised`. The rule `bronze.checksums_match_manifest` fails the job if bronze and the manifest ever disagree. To see what was reloaded: `SELECT * FROM ops.bronze_loads WHERE action = 'reloaded'`.

## Deploying changes

| What changed | Deploy | Then check |
|---|---|---|
| SQL in `sql/`, scripts, or the job | from main: `databricks bundle deploy`, then `databricks bundle run education_pipeline` | the job passes all 162 rules (bronze 20, silver 95, gold 47); `sqlfluff lint sql` before pushing |
| The Genie space (`genie/`) | first the build space: `python scripts/genie_space.py check --live --schema-prefix v2_`, then `deploy --schema-prefix v2_`; after the dev sets hold, the live space: the same without `--schema-prefix` (it also records the live space ID for the bundle) | on the build space, the four v2 dev sets: `python eval/run_eval.py --label <what changed> --sections tables,instructions,examples,samples --questions eval/questions_dmv.csv --split dev --schema-prefix v2_` (also `questions_va.csv`, `questions_change_dev_va.csv`, `questions_charter_title_dev.csv`; about 25 minutes in all), then `python eval/check_regression.py --set dmv_dev` (and `va_dev`, `va_change_dev`, `charter_title_dev`); log the result in `docs/eval/changelog.md` |
| The app (`app/`) | from main: `databricks bundle deploy`, then `databricks bundle run dmv_explorer` | `pytest`, then the smoke test, the live headless tests (`RUN_APP_TESTS=1 GENIE_SPACE_ID=<id> DATABRICKS_WAREHOUSE_ID=<id> pytest tests/integration/test_app_live.py`), then a short browser check |
| Grants (`sql/governance/grants.sql`) | `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<application id>` | `python scripts/check_grants.py` |

Every held-out test split has been used once: v1's (D-025, D-036) and v2's (D-047). Do not run them again to tune: any later test number is a seen number. A new accuracy claim needs a new benchmark, approved before it is asked.

## When the failure email arrives

Both jobs email the address in `.databricks/bundle/dev/variable-overrides.json` when any task fails. Find out which task failed:

```sql
SELECT step, status, message FROM ops.run_log WHERE run_id = '<run id from the email>';
SELECT rule_id, observed, warn_above, fail_above, detail FROM ops.dq_results
WHERE run_id = '<run id>' AND status = 'fail';
```

| Symptom | Likely cause | Fix |
|---|---|---|
| `check_bronze` fails on `bronze.manifest_match.*` | A raw file is missing, cut short, or loaded twice | Compare the file with the manifest (row count, sha256). Re-pull that year (`pull=true,years=<year>`). |
| `check_bronze` fails on `bronze.checksums_match_manifest` | Bronze holds different content from the raw file the manifest describes (for example, a file was replaced outside the pull) | Rerun the job: the bronze step reloads files whose checksum changed. If it fails again, compare `ops.bronze_loads` with the manifest. |
| `check_silver` fails on `silver.quarantine_share.*` | Many rows were rejected: the source changed shape | `SELECT reason, COUNT(*) FROM silver.quarantine GROUP BY 1`, then read the rejected `row_json`. |
| `check_silver` fails on `silver.balance.*` | A silver build lost or duplicated rows | A bug in the silver SQL. Rerun `python scripts/run_dq.py --layer silver --no-record` locally to see the numbers. |
| `check_gold` fails on `gold.years_present` | The `years` parameter asks for a year that was not loaded | Pull that year, or correct the parameter. |
| `gold.state_change_from_prior_year` fails (above 10%) | A lost or doubled load, not a real change | Check the bronze row counts for the newest year. |
| A step fails with a path like `C:/Program Files/Git/Volumes/...` | Git Bash rewrote a `/Volumes/...` argument | `export MSYS_NO_PATHCONV=1` and rerun (D-022). |
| A step failed, and its retry also failed | A real error, not a hiccup (build steps retry once; checks never retry) | Read the task output in the job run page. |
| The app answers "Genie could not answer this time" | Genie's own FAILED status (about 1 in 80 questions in Phase 7) | The app has already retried once. Ask again. If it keeps failing, check the warehouse is running. |
| The app's events stop appearing in `ops.app_events` | The app lost WRITE or READ VOLUME on `ops.app_event_files` (both are needed to write a file; for example, a new app identity), or the ops-maintenance job has not run | Run the grants with the app's current ID, then `check_grants.py`. Look for "event not recorded" in the app logs. Run `databricks bundle run ops_maintenance`. |
| ops-maintenance: `monitor.app_failed_answers_24h` fails | More than 25% of the last day's questions failed or timed out (5 or more asked) | Genie or the warehouse is struggling: run `python scripts/smoke_test.py`, and read `error` in `ops.app_events`. |
| ops-maintenance: `monitor.app_withheld_answers_24h` fails | Genie wrote SQL that reached outside gold, and the app withheld it | Treat as a security event: `SELECT question, genie_sql FROM ops.app_events WHERE outcome = 'withheld'`. Check the app's grants. |
| ops-maintenance: `monitor.days_since_backup` fails | The backup task failed for 8 days or more | Read the `backup` task output; `SELECT * FROM ops.run_log WHERE step = 'ops_backup' ORDER BY started_at DESC`. |
| ops-maintenance: `monitor.app_events_past_retention` fails | The retention task stopped deleting | Read the `retention` task output and rerun the job. |
| ops-maintenance: `check_grants` fails | The app's grants drifted (missing or extra) | Rerun `sql/governance/grants.sql`; an extra grant means someone widened access, so find out who. |
| A task fails with "does not have access to Databricks Workspace" | The pipeline service principal lost its `workspace-access` entitlement | Add it back (runbook step 1b). |
| ops-maintenance: `source` fails with "is new at Urban" (1st of the month) | Urban has published a school year we have not loaded | `databricks bundle run education_pipeline --params pull=true,years=2015-<new year>`, then change the `years` default in `jobs/education_pipeline.job.yml` so later runs and checks include it, and refresh any year mentioned in the Genie space's instructions. |
| ops-maintenance: `source` fails with "revised at Urban" | Urban changed a year we already loaded | Re-pull that year (`pull=true,years=<year>`): the load ledger reloads the revised files (D-029). Note the change in the data dictionary. |
| No traces appear in the experiment (tracing switched on) | The app lost CAN_EDIT on it (for example, a new app identity); or "Failed to send trace" in the app logs: the app cannot reach MLflow's storage (as on Free Edition) | `python scripts/setup_tracing.py`. A "tracing off" log line names the MLflow packages installed; more than one means they clash. |
| The app shows no "data as of" line | `gold.dataset_info` is missing or the app cannot read gold | Rerun the job; run `check_grants.py`. |

## Access and security

- **The app's identity** may read the 12 Genie tables and `gold.dataset_info`, each granted by name (D-035), and write event files in `ops.app_event_files`. Unity Catalog needs READ VOLUME to write a file, but the files are sealed: the app cannot open them (D-035). It has no access to `ops.app_events`. Its Genie conversations are deleted after 90 days. Its application ID: `databricks apps get dmv-school-explorer` (field `service_principal_client_id`). A recreated app gets a new identity, so run the grants again.
- **The jobs** run as the service principal `education-pipeline`, which owns the project's five schemas and nothing else (D-032). Its application ID: `databricks service-principals list`. The maintainer keeps ALL PRIVILEGES and MANAGE on the same schemas.
- **Privacy (D-034):** email addresses, phone numbers (with or without separators, and international), SSN-shaped numbers and street addresses are removed **before the question is sent to Genie**. Names and other free text are not, which is why the app asks people not to type personal details. The app's log deletes rows older than 90 days; their files leave the table's history after VACUUM's 7 days, and both depend on the daily job running. Genie keeps its own copy of each conversation, which this project does not yet expire.
- **The Genie space** is attached to the app with "Can run" (not "Can edit"), and the warehouse with "Can use", in `resources/dmv_explorer.app.yml`.
- **No secrets in git.** The alert email lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). The CLI login is stored by the CLI, not in the repo. CI runs gitleaks over the whole history on every push. GitHub holds no Databricks credentials, so the warehouse and live-app tests run from a laptop only.
- **Who can use the app:** people with access to this Databricks workspace. An unsigned request is redirected to login. Today only the owner and workspace admins hold a permission on it.
- **Rate limits and the answer cache** (D-031) are set in `app/app.yaml`: 5 Genie questions a minute and 100 a day per user, 10 a minute for the whole app, 4 at once, and 15 submissions a minute per user. A repeated first question is answered from a one-hour shared cache. To change a limit, edit `app/app.yaml` and run `databricks bundle run dmv_explorer`. Limits and cache live in the app's memory, so a restart clears them.
- **Genie's SQL is checked against an allow-list** (the 12 Genie tables and `dataset_info`) before rows are shown (D-034). Genie has already run the query by then, so this decides what is shown, not what runs: the boundary for what runs is the app's grants. A query that reads anything else (another table, a table function, a file path) is shown as "withheld", and the reason is logged: `SELECT question, error, genie_sql FROM ops.app_events WHERE outcome = 'withheld'`.
- **Errors** never show tracebacks in the browser (`STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none`). Read them in the app's logs (Compute, Apps, dmv-school-explorer, Logs).

## Free Edition limits that matter

- Apps stop 24 hours after they start (see "Restart the app").
- **Free Edition pauses all compute when the owner has not signed in for a while.** The app says "stopped due to workspace or account status", the warehouse will not start ("Cannot create the resource, please try again later") and scheduled jobs do not run (the daily maintenance run of 2026-12-18 never started). Sign in to the web UI ("Welcome back, your workload was paused as you were away"), then `databricks bundle run dmv_explorer`, then `python scripts/smoke_test.py`. Seen on 2026-12-13 (the app also lost its deployment) and 2026-12-18.
- A bundle allows only one app per source folder, which is why the old app was unbound from the bundle at the switch-over (`databricks bundle deployment unbind`).
- At most a handful of apps per account (not confirmed; two ran side by side during the switch-over).
- One 2X-Small SQL warehouse, shared by the job, Genie, the app and evaluation runs.
- A daily compute quota: run heavy jobs early in the day.
- The account can be deleted after long inactivity. The repo is the source of truth: everything can be rebuilt from it (next section).

## Rebuilding from nothing

Rehearsed for v1 on 2026-12-02 (D-028): the job, Genie space, app, and silver and gold tables were deleted and rebuilt with these steps in 12 minutes, and the tables came back identical. v2 was rehearsed on 2026-12-18 (D-052) without touching live: the deployed job with `pull=true` into fresh `r8_` schemas (set up like step 1b, owned by the pipeline principal) pulled every source but Zillow and built, checked and published every layer in 83 minutes, and silver and gold came out identical to live (`scripts/compare_tables.py --right-prefix r8_`). The job, Genie space and app steps were not repeated; they are unchanged since v1. The order matters, because each step needs the one before.

1. **Workspace objects:** schemas `bronze`, `silver`, `gold`, `gold_next` and `ops` in catalog `workspace`, and the Volume `bronze.raw`:
   `CREATE SCHEMA IF NOT EXISTS workspace.<name>` (five times), then `CREATE VOLUME IF NOT EXISTS workspace.bronze.raw`.
1a. **Census key:** a free key from the Census Bureau, stored only as the Databricks secret `education-data-explorer/census-api-key` (`databricks secrets put-secret`), never on disk.
1b. **Pipeline identity (D-032):** both jobs run as the service principal `education-pipeline`, not as a person.
   - `databricks service-principals create --display-name education-pipeline --active`, then give it the `workspace-access` and `databricks-sql-access` entitlements (`databricks service-principals patch`). Without `workspace-access` every task fails at once with "does not have access to Databricks Workspace".
   - Give yourself the "Service principal: User" role on it (Settings, Identity and access, Service principals, education-pipeline, Permissions). Without it the deploy fails with "must have 'servicePrincipal.user' role".
   - Warehouse: `databricks warehouses update-permissions <warehouse id> --json '{"access_control_list":[{"service_principal_name":"<application id>","permission_level":"CAN_USE"}]}'`.
   - `python scripts/run_sql.py sql/governance/pipeline_grants.sql --set pipeline_sp=<application id> --set maintainer=<your user name>`: it creates `ops_backup` and the event volume, keeps your full rights, and makes the principal the owner of the schemas and volumes.
2. **Local settings:** create `.databricks/bundle/dev/variable-overrides.json` with `{"alert_email": "<address>"}`. Step 5 adds `genie_space_id` to the same file.
3. **Job:** `databricks bundle deploy`. On a first deploy this creates the job, then stops at the app with "no value for genie_space_id". That is expected: the Genie space does not exist yet.
4. **Data:** first the Zillow file, downloaded by hand and registered ("Neighborhood sources" above), copied into `bronze.raw/zillow`. Then `databricks bundle run education_pipeline --params pull=true` (about 53 minutes of pulls, then about 30 of building, checking and publishing: 83 minutes in the 2026-12-18 rehearsal). It pulls Urban, Census, geocoder and HRSA, then builds and checks every layer. Leave out `pull=true` if the raw files are still in the Volume.
5. **Genie space:** `python scripts/genie_space.py deploy`. It needs the gold tables from step 4. It creates the space and records its ID for the bundle.
6. **App:** `databricks bundle deploy` (now creates the app), then `databricks bundle run dmv_explorer`. The app keeps the same URL, but gets a **new identity**.
7. **Grants:** `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<new application id>` (from `databricks apps get dmv-school-explorer`). Until this step, `check_grants.py` reports all 18 grants missing, which is a useful check that it detects drift.
7b. **Traces (only if tracing is switched on):** `python scripts/setup_tracing.py`: creates the trace experiment and gives the app CAN_EDIT and the pipeline principal CAN_MANAGE (to delete old traces). Rerun it after any new app identity.
8. **Check:** `python scripts/check_grants.py`, then `python scripts/smoke_test.py`.

What changes in a rebuild:
- The job ID, the Genie space ID and the app's identity all change. The space ID is handled by step 5, and the app identity by step 7.
- A deleted app identity's grants disappear with it (checked in the rehearsal), so nothing needs revoking.
- A trashed Genie space stays in the workspace trash. It is not reused.
- `ops` history (evaluation runs, app events) survives as long as the `ops` schema is kept. It refers to the old space and app by ID.
- Tables that existed before the pipeline principal took over are handed to it with `python scripts/transfer_ownership.py --to <application id>`. Views are not handed over: drop them, and the next silver run recreates them.

## Demo mode and screenshots (D-036)

- **Offline demo:** `streamlit run app/demo_app.py` (or `DEMO_MODE=1 streamlit run app/app.py`). It replays `app/demo_answers.json`; nothing is sent or logged. `app/demo_app.py` forces demo mode and drops the Databricks settings, so a public host can never reach the workspace; it is the file the public demo runs.
- **Re-record after changing the space or the data:** `python scripts/record_demo.py`. Then check each answer, its numbers and its wording, against gold before committing; Genie can be wrong, and in v1 one recording was. The v2 recording (2026-12-13) keeps the clearest of two takes for each question.
- **Add questions without re-recording the checked ones:** add them to `QUESTIONS` in `scripts/record_demo.py` and to a topic in `config.EXAMPLE_GROUPS` (a test requires both), then run `python scripts/record_demo.py --add`. To retake one answer, delete it from `app/demo_answers.json` and run `--add` again.
- **Screenshots:** start the demo with `--server.port 8599 --theme.base light --client.toolbarMode viewer`, then run `python scripts/take_screenshots.py` in an environment with Playwright 1.65.2. The PNG files go to `docs/images/`.
- **Video:** follow `docs/demo_video_script.md`.

## Gold staging and rollback (D-035)

Each pipeline run builds gold in `gold_next`, checks it there, and only then publishes it to `gold`, the schema the app and Genie read. A failed gold rule leaves the published gold untouched; look at `gold_next` to see what failed.

**Publishing is one transaction (D-052):** `scripts/publish.py` overwrites all 13 gold tables inside one `BEGIN ATOMIC ... END` block, so readers see the old gold or the new one, never a mix, and a failure changes nothing. Databricks allows this only on tables with the `catalogManaged` feature; publish switches it on where missing (it needs the table owner, the pipeline's service principal). A release that adds a table or changes columns or keys is published table by table as before (`DEEP CLONE`), and the run log's message says which way it went and why (`ops.run_log`, step `publish`).

To roll back, use Delta time travel. A transactional publish is one version of each table, shown as `TRANSACTION` in the history:
```sql
DESCRIBE HISTORY gold.district_year_enrollment;                       -- find the version before the bad publish
RESTORE TABLE gold.district_year_enrollment TO VERSION AS OF <version>;
```
Restoring keeps the app's grants. Restore every gold table to the same publish, so they stay consistent with each other.

## Sealed app events (D-035)

The app seals each event with `app/event_public_key.pem`. Only the pipeline's service principal can read the private key, in the secret `education-data-explorer/event-private-key`.
- **Rotate the key:** run `databricks bundle run ops_maintenance` first, so nothing sealed with the old key is waiting. Then run `python scripts/rotate_event_key.py --reader <pipeline application id>`, commit the new public key, and run `databricks bundle run dmv_explorer`.
- **A file that cannot be opened** (wrong key, damaged) stays in the inbox. After 2 days it fails the `load_events` task, which emails you.
- **Read a pending file by hand** (as the owner, who manages the secret): download it with the Files API and open it with `sealed.open_sealed(blob, private_key)`.

## Backups and restoring (D-032)

The ops-maintenance job takes a dated `DEEP CLONE` snapshot of every table that cannot be rebuilt from the raw files, every 7 days, into `ops_backup`, and keeps the 5 newest of each. That covers `ops.run_log`, `ops.dq_results`, `ops.genie_eval_runs` and `ops.bronze_loads`, plus bronze, the raw rows as delivered. App events are left out on purpose, so a backup never outlives their 90-day retention. Silver and gold are rebuilt from bronze by the pipeline.

```sql
SHOW TABLES IN ops_backup;                                                    -- snapshots: <schema>__<table>__<YYYYMMDD>
CREATE OR REPLACE TABLE ops.dq_results DEEP CLONE ops_backup.ops__dq_results__20261202;  -- restore one table
```
For a mistake made within the last 7 days, Delta time travel is quicker: `RESTORE TABLE ops.dq_results TO TIMESTAMP AS OF '<time>'`.

The snapshots live in the same workspace, so they do not protect against losing the account (Free Edition accounts can be deleted after long inactivity). For that, keep an offsite copy of the raw files from time to time:
`databricks fs cp -r dbfs:/Volumes/workspace/bronze/raw ./raw-backup/raw` (all four source folders, with their manifests). Together with the repo, that rebuilds everything except the ops history.

A rebuild from the same raw files gives identical silver and gold tables (proved twice with `scripts/compare_tables.py`, D-021 and D-028). A rebuild with a fresh pull matches as long as Urban has not revised the data.
