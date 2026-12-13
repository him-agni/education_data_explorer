# v2 switch-over runbook (Phase 6, part B)

Written for: Himani, who approves each stage before it runs, and whoever repeats or undoes the switch-over later.

The switch-over makes v2 the live product: the live `gold` schema gets the three-state tables, a new Genie space "DMV School Explorer" reads it, and a new app `dmv-school-explorer` replaces `enrollment-explorer`. Decisions: D-049 (new app, v1 archived to `v1_gold`, ZIP points in the app, picker starts on all three states).

**Nothing here runs from a v2 branch.** Phase 6 is merged into main first; every `databricks bundle deploy` runs from main.

## Where things stand before it

| Object | Today | After |
|---|---|---|
| `gold`, `gold_next` | v1: 7 `division_*`-era tables and `dataset_info` (Virginia) | v2: 13 published tables (VA, MD, DC) |
| `bronze`, `silver` | v1, Urban only | v2: Urban, Census, HRSA, Zillow |
| Raw files | `bronze.raw/urban` (Virginia) | three states plus `census/`, `hrsa/`, `zillow/` |
| Genie space | "Virginia School Enrollment Explorer" over `gold` | archived as "(v1, archived)" over `v1_gold`; new "DMV School Explorer" over `gold` |
| App | `enrollment-explorer` | `dmv-school-explorer`; the old app deleted after the checks pass |
| Job | `education-pipeline`, Virginia, Urban | three states, four sources |

## Stages

Each stage ends with a check. Stop at a failed check; the rollback for each stage is beside it.

### 1. Archive v1 (no user-visible change)
1. `CREATE SCHEMA v1_gold` and `DEEP CLONE` each live `gold` table into it. Check: row counts equal.
2. Grant the current app's identity SELECT on the `v1_gold` tables. Point the v1 space at `v1_gold` (its v1.0.0 definition, qualified to `v1_gold`) and retitle it "Virginia School Enrollment Explorer (v1, archived)". Check: the v1 smoke question (Fairfax 2019-20: 188,887) answers from `v1_gold` through the old app.

Rollback: point the space back at `gold`; drop `v1_gold`.

### 2. Load v2 into the live schemas
1. Copy the v2 raw files and manifests from `v2_bronze.raw` to `bronze.raw` (each source folder; the Urban folder replaces the Virginia-only one, which stays in `v2_bronze.raw` and in the weekly `ops_backup`).
2. Merge Phase 6 into main and `databricks bundle deploy` from main: the job gets the v2 defaults (states 51,24,11; sources urban,census,hrsa,zillow; MEPS, SAIPE and NHGIS datasets). Run it with pull off. It builds bronze, silver and `gold_next`, runs every rule, and publishes to `gold`.
3. Check: rules pass (bronze 20, silver 95, gold 47); `python scripts/compare_tables.py` finds `gold` equal to `v2_gold` apart from load-time columns; `dataset_info.source` credits every source.
4. Drop the v1-only tables left in `gold` and `gold_next` (the `division_*` names, archived in `v1_gold`).

Rollback: the old app reads `v1_gold` since stage 1, so users are unaffected; rerun the v1 job definition from the `v1.0.0` tag to restore v1 `gold`.

### 3. New Genie space and new app
1. `python scripts/genie_space.py deploy` (no prefix): creates "DMV School Explorer" over `gold` and writes its ID for the bundle.
2. The bundle gains the app `dmv-school-explorer` (resource `dmv_explorer`) on that space; the old `explorer` resource stays, pointed at the archived v1 space, until stage 4. Deploy and run it.
3. `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<new app id>`; `python scripts/check_grants.py --app dmv-school-explorer`.
4. Check: `python scripts/smoke_test.py --app dmv-school-explorer`; the live headless tests against the new space; the regression check (`eval/check_regression.py --set dmv_dev`) on a dev run of the new space; **Himani opens the app in a browser** and confirms the map tiles load (if they do not, the fallback of D-040: points over state and county outlines, no tiles).

Rollback: users stay on the old app; delete the new app and space.

### 4. Retire the old app
1. Remove the `explorer` resource and deploy (this deletes `enrollment-explorer`); revoke its identity's grants. Rename the remaining defaults (`smoke_test.py`, `check_grants.py`, `setup_tracing.py`, `cost_report.py`, the `ops_maintenance` job's `--app`).
2. Check: the next scheduled job and `ops-maintenance` runs succeed; the smoke test passes.

Rollback: none needed for users (the new app is live); the archived v1 space remains in `v1_gold` for the v1 numbers.

## After it
- Docs: README (DMV list, sources and credits, known limits), runbook, data dictionary, the handoff's v1 sections (7 gold tables), evaluation report v2. That is Phase 7.
- The `v2_` schemas stay until v2.0.0 is tagged, as the reference build; then they can be dropped.
