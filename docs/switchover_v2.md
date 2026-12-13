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

### 1. Archive v1 (no user-visible change) — done 2026-12-12
1. `python scripts/run_sql.py sql/switchover/010_archive_v1_gold.sql`: the schema `v1_gold` with a `DEEP CLONE` of each of the 8 live `gold` tables, and the volume `v1_gold.raw`. Check: every table identical to its source row for row (`EXCEPT ALL` both ways: 0 and 0). **Passed.**
2. `python scripts/copy_volume_files.py --source /Volumes/workspace/bronze/raw/urban --target /Volumes/workspace/v1_gold/raw/urban`: the 41 v1 raw files, each checked by SHA-256 after copying. **Passed.**

The v1 Genie space is **not** pointed at `v1_gold` here, as first planned: the deployed old app only accepts `workspace.gold` tables (its allow-list, D-034), so it would withhold every answer. The space moves at stage 4, after the old app is deleted. Until then the v1-only `division_*` tables stay in `gold`, so restarting the old app remains a rollback. (The old app was stopped anyway: Free Edition stops apps after 24 hours.)

Rollback: drop `v1_gold`.

### 2. Load v2 into the live schemas — done 2026-12-12
1. Copy the v2 raw files and manifests from `v2_bronze.raw` to `bronze.raw` (each source folder; the Urban folder replaces the Virginia-only one, which stays in `v2_bronze.raw` and in the weekly `ops_backup`).
2. Merge Phase 6 into main and `databricks bundle deploy` from main: the job gets the v2 defaults (states 51,24,11; sources urban,census,hrsa,zillow; MEPS, SAIPE and NHGIS datasets). Run it with pull off. It builds bronze, silver and `gold_next`, runs every rule, and publishes to `gold`. Shared table names (`state_year_enrollment`, `school_year_profile`, `school_openings_closings`, `dataset_info`) then hold three states for the old app too.
3. Check: rules pass (bronze 20, silver 95, gold 47); `python scripts/compare_tables.py` finds `gold` equal to `v2_gold` apart from load-time columns; `dataset_info.source` credits every source.
4. Apply `sql/governance/grants.sql` for the current app identity, so the daily grant check (6 AM Eastern) finds the new tables granted.

Done 2026-12-12: raw files copied (urban 162 plus 40 identical, census 32, hrsa 3, zillow 2, each SHA-256 checked); job run 728338114896562 passed every rule (bronze 20, silver 95, gold 47) and published; `compare_tables.py` found every silver and gold data table identical to the v2 build, the only differences expected ones (the quarantine's file paths, the new credits in `dataset_info`, the v1-only `division_*` tables in `gold`, `area_correlations` only in `v2_gold`); grants applied for the old app identity (21 OK; `check_grants` lists only the 4 `division_*` grants as extra, until stage 4). **Passed.**

Rollback: copy the `v1_gold` tables back over `gold` (DEEP CLONE) and the v1 raw files back from `v1_gold.raw`, and redeploy the job from the `v1.0.0` tag.

### 3. New Genie space and new app — run 2026-12-12
1. `python scripts/genie_space.py check --live`, then `deploy` (no prefix): created "DMV School Explorer" over `gold` (all 22 examples run on live `gold`) and wrote its ID to the bundle's gitignored overrides as `genie_space_id`. The v1 space's ID is kept there as `v1_genie_space_id`, for stage 4.
2. A bundle allows only one app per source folder, so the old app could not stay a bundle resource beside the new one. `databricks bundle deployment unbind explorer` (with the bundle files as on main) took `enrollment-explorer` out of the bundle without touching it: it keeps its v1 code and the v1 space, stopped. `resources/dmv_explorer.app.yml` replaces `resources/explorer.app.yml`. Merged to main, then `databricks bundle deploy` (2 created, 0 deleted) and `databricks bundle run dmv_explorer`.
3. `python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<new app id>` (21 OK); `python scripts/check_grants.py --app dmv-school-explorer`: grants match. **Passed.**
4. Check:
   - `python scripts/smoke_test.py --app dmv-school-explorer`: **PASS** (app, Genie, pipeline 20/95/47 rules, grants). It first failed on the pipeline check, which still counted v1's Urban-only bronze rules; it now builds the full counts from the job's own defaults and the volume manifests.
   - The live headless tests against the new space (default `GOLD_SCHEMA=gold`): **7 of 7.**
   - The regression check on a dev run of the new space: `python eval/run_eval.py --questions eval/questions_dmv.csv --split dev ...`, then `python eval/check_regression.py --set dmv_dev --run <that run>` (`--run` skips the set's `v2_` prefix match). Run `eval-20261213T045450Z`: **54 of 54**, holds the baseline (floor 50). A first attempt stopped on a DNS failure reaching the workspace and saved nothing.
   - **Himani opens the app in a browser** and confirms the map tiles load (if they do not, the fallback of D-040: points over state and county outlines, no tiles).

Rollback: users stay on the old app (`databricks apps start enrollment-explorer`); delete the new app and space.

### 4. Retire the old app
1. Delete `enrollment-explorer` (`databricks apps delete enrollment-explorer`: it is no longer a bundle resource); revoke its identity's grants. Drop the v1-only `division_*` tables from `gold` and `gold_next` (archived in `v1_gold`). Point the v1 space at `v1_gold` and retitle it "(v1, archived)". Rename the remaining defaults (`smoke_test.py`, `check_grants.py`, `setup_tracing.py`, `cost_report.py`, the `ops_maintenance` job's `--app`).
2. Check: the next scheduled job and `ops-maintenance` runs succeed; the smoke test passes.

Rollback: none needed for users (the new app is live); the archived v1 space remains in `v1_gold` for the v1 numbers.

## After it
- Docs: README (DMV list, sources and credits, known limits), runbook, data dictionary, the handoff's v1 sections (7 gold tables), evaluation report v2. That is Phase 7.
- The `v2_` schemas stay until v2.0.0 is tagged, as the reference build; then they can be dropped.
