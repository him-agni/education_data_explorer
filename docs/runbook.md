# Runbook

Written for: whoever operates the Education Data Explorer: running it, restarting it, changing it, or fixing it when the failure email arrives. It assumes a laptop with this repo, the Databricks CLI and Python. Design reasons are in [`decision_log.md`](decision_log.md), numbers in [`metrics.md`](metrics.md).

Every command below runs from the repo folder, after this setup:

```bash
export DATABRICKS_CONFIG_PROFILE=dbc-bc1b7c53-b562 MSYS_NO_PATHCONV=1   # MSYS_NO_PATHCONV only on Windows Git Bash
source .venv/Scripts/activate        # or .venv/bin/activate on macOS/Linux
databricks auth profiles             # the profile must say Valid: YES
```

If the profile says `Valid: NO`, or a command says the refresh token is invalid, run `databricks auth login --profile dbc-bc1b7c53-b562` in a terminal. Signing in on the Databricks website does not renew the CLI.

## What runs where

| Piece | Where | Defined in |
|---|---|---|
| Raw files (40 JSON Lines files + `manifest.json`) | Volume `/Volumes/workspace/bronze/raw/urban` | `scripts/pull_urban.py` |
| Pipeline: bronze, silver, gold, data-quality checks | Databricks job `education-pipeline` (serverless) | `databricks.yml`, `jobs/education_pipeline.job.yml`, `sql/`, `scripts/run_step.py`, `scripts/dq.py` |
| Pipeline records | `ops.run_log`, `ops.dq_results`, `ops.bronze_loads` (raw files loaded, with checksums) | `sql/ops/010_ops_tables.sql` |
| Genie space "Virginia School Enrollment Explorer" | Databricks Genie, over the 6 gold tables | `genie/`, `scripts/genie_space.py` |
| App `enrollment-explorer` | Databricks Apps (sign-in required) | `app/`, `resources/explorer.app.yml` |
| App records | `ops.app_events` | written by the app |
| Access for the app | Unity Catalog grants | `sql/governance/grants.sql`, checked by `scripts/check_grants.py` |
| Evaluation history | `ops.genie_eval_runs` | `eval/run_eval.py` |
| CI | GitHub Actions: ruff, sqlfluff, pytest, gitleaks | `.github/workflows/ci.yml` |

## Everyday tasks

### Restart the app (it stops by itself after 24 hours)

Free Edition stops every app 24 hours after it starts. Nothing is lost; only the compute stops.

```bash
databricks bundle run explorer            # redeploys app/ and starts it, about 1-2 minutes
databricks apps get enrollment-explorer   # compute_status ACTIVE and app_status RUNNING = up
```

The Databricks UI also works: Compute, Apps, enrollment-explorer, Start.

### Check that everything works

```bash
python scripts/smoke_test.py --app enrollment-explorer
```

It checks four things: the app is running and needs sign-in, Genie answers three known questions correctly, the latest pipeline run passed every rule, and the app's grants match `grants.sql`. It takes about a minute and exits 1 on any failure.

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

## Rebuilding and refreshing data

| Goal | Command |
|---|---|
| Rebuild everything from the raw files already in the Volume (about 8 minutes) | `databricks bundle run education_pipeline` |
| Pull from the Urban Institute again, then rebuild | `databricks bundle run education_pipeline --params pull=true` |
| Add a new school year once Urban publishes it, for example 2025 | `databricks bundle run education_pipeline --params pull=true,years=2015-2025` |
| Load another state as well (state-ready design, D-002), for example Maryland (24) | `databricks bundle run education_pipeline --params pull=true,states=51,24` |
| Rehearse the whole pipeline in scratch schemas, without touching the real tables | create the schemas `test_bronze`, `test_silver`, `test_gold` and `test_ops`, then `databricks bundle run education_pipeline --params schema_prefix=test_` |

After a new year or state is added, check three more things, because they assume Virginia 2015-2024:
- the year range in the gold rule `gold.years_present` (job parameter `years`)
- the year ranges written into `genie/instructions.md`
- the intro text in `app/config.py`

Then redeploy the space (`python scripts/genie_space.py deploy`) and rerun the dev evaluation.

**Revised source files** (D-029): if Urban revises a year, re-pull it (`pull=true,years=<year>`). The bronze step compares each file's checksum with the ledger `ops.bronze_loads`, deletes the revised file's old rows and reloads just that file. Its log line reads `raw files: ... 1 revised`. The rule `bronze.checksums_match_manifest` fails the job if bronze and the manifest ever disagree. To see what was reloaded: `SELECT * FROM ops.bronze_loads WHERE action = 'reloaded'`.

## Deploying changes

| What changed | Deploy | Then check |
|---|---|---|
| SQL in `sql/`, scripts, or the job | `databricks bundle deploy`, then `databricks bundle run education_pipeline` | the job passes all 48 rules |
| The Genie space (`genie/`) | `python scripts/genie_space.py check --live`, then `python scripts/genie_space.py deploy` (it also records the space ID for the bundle) | dev evaluation: `python eval/run_eval.py --label <what changed> --sections tables,instructions,examples,samples` (about 10 minutes); log the result in `docs/eval/changelog.md` |
| The app (`app/`) | `databricks bundle deploy`, then `databricks bundle run explorer` | `pytest`, then the smoke test, then a short browser check |
| Grants (`sql/governance/grants.sql`) | `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<application id>` | `python scripts/check_grants.py --app enrollment-explorer` |

The held-out test split of the evaluation has been used once (D-025). Do not run it again to tune: any later test number is a seen number.

## When the failure email arrives

The job emails the address in `.databricks/bundle/dev/variable-overrides.json` when any task fails. Find out which task failed:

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
| The app's events stop appearing in `ops.app_events` | The app lost its grants (for example, a new app identity after deleting and recreating the app) | Run the grants with the app's current ID, then `check_grants.py`. INSERT needs MODIFY and SELECT (D-026). |
| The app shows no "data as of" line | `gold.dataset_info` is missing or the app cannot read gold | Rerun the job; run `check_grants.py`. |

## Access and security

- **The app's identity** may read the gold schema and add rows to `ops.app_events`. Nothing else (D-026). Its application ID: `databricks apps get enrollment-explorer` (field `service_principal_client_id`). A recreated app gets a new identity, so run the grants again.
- **The Genie space** is attached to the app with "Can run" (not "Can edit"), and the warehouse with "Can use", in `resources/explorer.app.yml`.
- **No secrets in git.** The alert email lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). The CLI login is stored by the CLI, not in the repo. CI runs gitleaks over the whole history on every push. GitHub holds no Databricks credentials, so the warehouse and live-app tests run from a laptop only.
- **Who can use the app:** people with access to this Databricks workspace. An unsigned request is redirected to login. Today only the owner and workspace admins hold a permission on it.
- **Rate limits and the answer cache** (D-031) are set in `app/app.yaml`: 5 Genie questions a minute and 100 a day per user, 10 a minute for the whole app, 4 at once, and 15 submissions a minute per user. A repeated first question is answered from a one-hour shared cache. To change a limit, edit `app/app.yaml` and run `databricks bundle run explorer`. Limits and cache live in the app's memory, so a restart clears them.
- **Genie's SQL is checked** before rows are shown. A query that reads outside gold is shown as "withheld" and logged with its SQL: `SELECT * FROM ops.app_events WHERE outcome = 'withheld'`.
- **Errors** never show tracebacks in the browser (`STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none`). Read them in the app's logs (Compute, Apps, enrollment-explorer, Logs).

## Free Edition limits that matter

- Apps stop 24 hours after they start (see "Restart the app").
- At most a handful of apps per account (1 or 3, not confirmed; one is in use).
- One 2X-Small SQL warehouse, shared by the job, Genie, the app and evaluation runs.
- A daily compute quota: run heavy jobs early in the day.
- The account can be deleted after long inactivity. The repo is the source of truth: everything can be rebuilt from it (next section).

## Rebuilding from nothing

Rehearsed on 2026-12-02 (D-028): the job, Genie space, app, and silver and gold tables were deleted and rebuilt with these steps in 12 minutes, and the tables came back identical. The order matters, because each step needs the one before.

1. **Workspace objects:** schemas `bronze`, `silver`, `gold` and `ops` in catalog `workspace`, and the Volume `bronze.raw`:
   `CREATE SCHEMA IF NOT EXISTS workspace.<name>` (four times), then `CREATE VOLUME IF NOT EXISTS workspace.bronze.raw`.
2. **Local settings:** create `.databricks/bundle/dev/variable-overrides.json` with `{"alert_email": "<address>"}`. Step 5 adds `genie_space_id` to the same file.
3. **Job:** `databricks bundle deploy`. On a first deploy this creates the job, then stops at the app with "no value for genie_space_id". That is expected: the Genie space does not exist yet.
4. **Data:** `databricks bundle run education_pipeline --params pull=true` (about 9 minutes, plus the pull). It pulls from the Urban Institute, then builds and checks every layer. Leave out `pull=true` if the raw files are still in the Volume.
5. **Genie space:** `python scripts/genie_space.py deploy`. It needs the gold tables from step 4. It creates the space and records its ID for the bundle.
6. **App:** `databricks bundle deploy` (now creates the app), then `databricks bundle run explorer`. The app keeps the same URL, but gets a **new identity**.
7. **Grants:** `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<new application id>` (from `databricks apps get enrollment-explorer`). Until this step, `check_grants.py` reports all 6 grants missing, which is a useful check that it detects drift.
8. **Check:** `python scripts/check_grants.py --app enrollment-explorer`, then `python scripts/smoke_test.py --app enrollment-explorer`.

What changes in a rebuild:
- The job ID, the Genie space ID and the app's identity all change. The space ID is handled by step 5, and the app identity by step 7.
- A deleted app identity's grants disappear with it (checked in the rehearsal), so nothing needs revoking.
- A trashed Genie space stays in the workspace trash. It is not reused.
- `ops` history (evaluation runs, app events) survives as long as the `ops` schema is kept. It refers to the old space and app by ID.

A rebuild from the same raw files gives identical silver and gold tables (proved twice with `scripts/compare_tables.py`, D-021 and D-028). A rebuild with a fresh pull matches as long as Urban has not revised the data.
