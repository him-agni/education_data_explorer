# Metrics

Every number planned for the README or a resume goes here with how it was measured. Nothing here is a claim until its "How measured" column is filled in.

## v2: the DMV School Explorer (measured 2026-12-11 to 2026-12-13)

The sections after this one are v1 (Virginia only), kept as measured then. Accuracy numbers for v1 belong to the archived v1 space.

| Metric | Value | How measured |
|---|---|---|
| Coverage | Virginia, Maryland and DC; school years 2015-16 to 2024-25; neighborhoods in two periods (2015-2019 and 2020-2024) | `gold.dataset_info`, `gold.area_profile` |
| Raw data | 234 files from 4 sources (Urban Institute, Census Bureau, HRSA, Zillow), 4,086,872 rows | load ledger, `ops.run_log` rows in for the silver step |
| Students, 2024-25 | DC 93,638; Maryland 891,525; Virginia 1,257,315 | `gold.state_year_enrollment` |
| School districts, 2024-25 | DC 61 (DC Public Schools, and each public charter school as its own district); Maryland 24; Virginia 131 | `gold.district_year_enrollment` |
| Operating schools, 2024-25 | DC 245; Maryland 1,408; Virginia 2,126 | `gold.school_year_profile`, status Open, New or Reopened |
| ZIP areas | 1,437 in the three states, 446 of them in the DMV region (23 counties and cities) | `gold.area_profile`, one period |
| Tables | bronze 19, silver 57, gold 13 (12 in the Genie space, plus `dataset_info`) | `information_schema.tables` |
| Data-quality rules | 162 (bronze 20, silver 95, gold 47), all passing | `ops.dq_results`, job run 728338114896562 |
| Full pipeline run, no pull | about 28 minutes: bronze 11.4, silver 2.6, gold 4.2, publish 4.7 | same job run |
| Rebuild from nothing (deployed job, `pull=true`, fresh `r8_` schemas, 2026-12-18) | 83 minutes: pulls 52.5 (Urban 45.7, Census 5.9, geocoder 0.5, HRSA 0.4), bronze 12.8, silver 3.2, gold 5.0, checks 3.3, publish 5.4 (table by table into empty gold); 162 of 162 rules pass; every silver and gold table identical to live except `dataset_info` (pull date) and `quarantine` (the same 3 rows, schema names in their paths) | job run 41969721472374, `scripts/compare_tables.py --right-prefix r8_` |
| Publish in one transaction, run by the job's service principal | 13 tables in one `TRANSACTION` version each; the publish task took under 2 minutes | `r8_` publish rerun, 2026-12-18 |
| Maryland against MSDE's September 30 counts | within 28 students (0.003%) in every year | data dictionary, "Outside check: Maryland and DC" |
| DC against OSSE and the Charter Board | DC Public Schools 2024-25: 6 students fewer than OSSE's preliminary count; charter schools about 0.7% lower than the Charter Board's counts (adult learners left out of both) | same |
| SQL lint fix (Phase 7) changes no data | 36 of 37 silver tables and all 13 gold tables identical (row counts and row hashes); the 3 quarantined rows are the same HRSA rows, differing only in the schema name in their source path | rebuild of silver and gold in the `v2_` schemas from the edited SQL, then `scripts/compare_tables.py --right-prefix v2_` |
| **Held-out three-state test, asked once** | **38 of 42 (90.5%; 95% interval 78% to 96%)**; 17 of 21 groups | run eval-20261212T215735Z, [`evaluation_report.md`](evaluation_report.md) |
| Virginia test (v1 questions on the v2 tables, asked once) | 16 of 19 (84.2%; 62% to 94%) | run eval-20261212T220812Z |
| Declines and questions back, test | 10 of 10 declined; 4 of 4 ambiguous names asked back | same as the three-state test |
| Three-state dev, live space after the switch-over | 54 of 54 | run eval-20261213T045450Z |
| Answer time | median 13.4 s, 95th percentile 19.4 s, slowest 32.7 s | 929 answers in the v2 runs, `latency_seconds` |
| Cost per answer at list price | $0.0043 | `scripts/cost_report.py`, 101 answers on 2026-12-13 |
| Map placement | 9 of 10 live school lists came with coordinate columns; 0 of 10 replies wrote coordinates in the text | live probe after D-050 |
| Demo answers checked against gold | 24 recorded answers (8 in Phase 7, 16 in Phase 8); every table matched independent SQL on gold; 2 replies with wrong wording were retaken or reworded | `scripts/record_demo.py`, 2026-12-13 |
| Reply numbers the table does not back (D-052) | 4 of 749 stored evaluation replies flagged, all 4 real text errors on answers whose tables were right; 0 of 24 demo answers | `app/claims.py` over the v2 evaluation artifacts, 2026-12-13 |
| App grants against `grants.sql` | 0 missing, 0 extra, on 148 objects | `scripts/check_grants.py`, smoke test after the switch-over |
| Live headless app tests | 8 of 8 | `tests/integration/test_app_live.py` |
| Ratings | 14 thumbs-up, 0 thumbs-down (31 days to 2026-12-13) | `scripts/feedback_review.py` |

## Raw layer (Phases 1 and 4, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| Years covered | 2015-2024 (10 school years) | Latest year with Virginia data checked against the live API: 2025 directory returns 0 rows, 2025 enrollment returns HTTP 500 |
| Raw files | 40 (10 each: directory, district directory, enrollment, enrollment by race) | `manifests/urban_manifest.json` |
| Raw rows | 323,523 (about 78.4 MB) across the 40 files | Sum of `rows` and `bytes` in `manifests/urban_manifest.json`, verified against the files in the Volume |
| Files matching manifest checksum, size and line count | 40 of 40 | Files copied from `/Volumes/workspace/bronze/raw/urban` and checked with sha256 |
| Years where individual grades sum to the grade-99 total | 10 of 10 | Sum of non-null enrollment over grades other than 99 vs the grade-99 rows, per year |
| Years where race groups sum to the grade-99 total | 10 of 10, and 0 mismatching school-years of 19,518 | Race groups vs race 99 vs by-grade total, statewide and school by school |
| Statewide total vs VDOE fall membership | within 0.35% of the official VDOE total for 2023 and 2024; within 0.08% to 0.59% of VDOE's school-level files for 2019 to 2023 (2022: 0.24%) | See `docs/data_dictionary.md`. VDOE At-A-Glance page and the Fall Membership Statistics CSVs on data.virginia.gov, checked 2026-12-02 |

## Bronze layer (Phases 2 and 4, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| `bronze.ccd_directory` | 21,485 rows from 10 files | `scripts/check_bronze.py` (SQL `COUNT(*)` per `_source_file` vs manifest) |
| `bronze.ccd_district_directory` | 2,167 rows from 10 files | same |
| `bronze.ccd_enrollment` | 126,066 rows from 10 files | same |
| `bronze.ccd_enrollment_race` | 173,805 rows from 10 files | same |
| Files whose bronze row count equals the manifest | 40 of 40 | same |
| Rows added by re-running the load | 0 in the directory, district directory and enrollment tables (race loaded once) | `COPY INTO` result (`num_affected_rows` = 0) on a second run |
| Columns commented | 147 (54 directory + 71 district + 11 enrollment + 11 race), 0 without a comment | `DESCRIBE TABLE` after `scripts/comment_bronze.py` |
| Bronze values vs independent profile | grade-99 sums, null counts (2020: 2, 2021: 17, 2022: 211) and Title I coverage identical to the API profile | SQL aggregates on bronze vs numbers profiled directly from the API |

## Divisions (Phase 3, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| Agencies in the 2024 Virginia directory | 209: 131 regular school divisions (type 1), 61 specialized, 17 state-operated | `bronze.ccd_district_directory` grouped by `agency_type` |
| Divisions (regular school district in any year) | 132 | `silver.district_year` where `is_school_division` |
| Students outside those 132 agencies | 97 to 315 per year (0.005% to 0.024%) | `silver.enrollment_total` joined to `silver.district_year` |

## Silver layer (Phases 3 and 4, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| `silver.school_year` | 21,485 rows | `scripts/check_silver.py` |
| `silver.district_year` | 2,167 rows | same |
| `silver.enrollment` + `silver.enrollment_total` | 106,548 + 19,518 = 126,066 rows (individual grades plus grade 99) | same |
| `silver.enrollment_race` + `silver.enrollment_race_total` | 154,287 + 19,518 = 173,805 rows (race groups plus race 99) | same |
| Rows quarantined on the real data | 0 of 323,523 bronze rows | `silver.quarantine` is empty |
| Bronze = silver + quarantine | 4 of 4 tables balance exactly | `scripts/check_silver.py` |
| Duplicate keys / wrong-length IDs in silver | 0 / 0 across 6 tables and 11 ID columns | same |
| Rejection rules proved with injected bad rows | All 9 enrollment reasons, the race rules (including zeros to missing), directory duplicate and bad-year, district state-mismatch | `tests/integration/test_silver_rules.py` (11 tests on scratch schemas) |
| School totals with null enrollment (status `missing`) | 2020: 1, 2021: 5, 2022: 15 | `silver.enrollment_total` where `enrollment_status <> 'reported'` |
| Race rows whose placeholder zero was set to missing | 168 (21 school-years x 8 race groups) | `silver.enrollment_race` where `enrollment_status = 'missing'` |
| Silver rebuild from bronze gives identical tables | 14 of 14 tables identical (row counts and row hashes), also from a fresh clone of the repo | Fingerprint before and after a full rebuild (2026-11-25, before the race tables). Superseded by the full raw-to-gold rebuild in the Pipeline section below, which covers all 17 silver tables |

## Gold layer (Phase 4, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| Gold tables | 6 | `scripts/check_gold.py` |
| Rows | state 10, division-year 1,317, school-year 21,485, division-grade 18,514, openings and closings 2,270, demographics 10,404 | `COUNT(*)` per table |
| Columns with a comment | 83 of 83 | `information_schema.columns` |
| Duplicate primary keys | 0 in all 6 tables | `scripts/check_gold.py` |
| Grade rows and race rows vs division total | 0 of 1,317 division-years differ, for both | `scripts/check_gold.py` |
| Division totals vs state total | gap 0.005% to 0.024% every year (limit set at 0.05%) | `scripts/check_gold.py` |
| Division-years flagged as large swings (15% or more) | 11 of 1,317 | `gold.division_year_enrollment` where `large_swing_flag` |
| Permanent school closings / schools opened / temporary closed status / agency changers | 121 / 117 / 10 / 2 | `gold.school_openings_closings` (opened = schools with an `opened_school_year`, 2015 to 2024) |

## Benchmark (Phase 4, measured 2026-11-25)

| Metric | Value | How measured |
|---|---|---|
| Questions | 51 in 28 groups (after owner review, D-019) | `eval/validate_questions.py` |
| Answerable base questions with gold SQL | 18, all verified live (16 on 2026-11-25, g18 and g19 on 2026-12-02) | `eval/validate_questions.py --live` |
| Tables joined per gold SQL | 17 of 18 gold SQL queries use 1 gold table and 1 uses 2 (the charter share question); a raw-table equivalent has not been measured | Count of `gold.` table names in each distinct gold SQL in `eval/questions.csv` |
| Split | 32 dev rows, 19 test rows (37%), phrasings of a question always in the same split | `eval/validate_questions.py` |
| Genie accuracy | See the Genie evaluation section | |

## Pipeline and data quality (Phase 5, measured 2026-12-02)

| Metric | Value | How measured |
|---|---|---|
| Data-quality rules | 47 at v1.0.0 (4 bronze, 24 silver, 19 gold). 48 since D-029 added `bronze.checksums_match_manifest`. 1 is warn-only | `scripts/dq.py`, `tests/test_dq.py` |
| Rules passing on the real data | 47 of 47 (0 warnings) | `ops.dq_results`, job run 200928143042127 |
| Full pipeline run (bronze, silver, gold, all checks; no pull) | 7.9 minutes end to end on serverless compute and the 2X-Small warehouse | Databricks job run 200928143042127 |
| Rows through the pipeline | 323,523 raw rows → 323,523 bronze → 0 quarantined → 323,523 silver → 54,000 gold | `ops.run_log` |
| Rows added by re-running bronze | 0 | `ops.run_log` rows_out unchanged |
| Rebuild from raw files gives identical tables | 23 of 23 identical (17 silver, 6 gold), by row count and a row hash of every column except load-time lineage | Job run into scratch schemas (`schema_prefix=test_`), then `scripts/compare_tables.py --right-prefix test_` |
| Corrupted-file test A: file cut short by 500 rows | Caught by `bronze.manifest_match.ccd_enrollment` (manifest 12,475, bronze 11,975 for 2015). Silver and gold not built | Scratch run 1106975984982956; failure email received |
| Corrupted-file test B: 12,502 rows with an unreadable grade, row count unchanged | Bronze passed (correct). Silver quarantined exactly 12,502 rows. Caught by `silver.quarantine_share.ccd_enrollment` (9.92%, limit 1%) and `silver.race_total_matches_grade_total` (1,876 school-years). Gold not built | Scratch run 720898767953889 |
| Failure alert | Email received by the project owner for a failed run | Owner confirmed 2026-12-02 |

## Genie space (Phase 6, measured 2026-12-02)

| Metric | Value | How measured |
|---|---|---|
| Space contents | 6 gold tables, 1 instruction block, 10 example SQL pairs, 4 sample questions (7 tables and 11 examples since D-033) | `genie/`, `scripts/genie_space.py check` |
| Example SQL that runs and returns rows | 10 of 10 | `scripts/genie_space.py check --live` |
| Benchmark questions or gold SQL repeated in the space | 0 | `scripts/genie_space.py check`, `tests/test_genie_space.py` |
| Smoke test (3 questions outside the test split) | 3 of 3 behaved as expected (correct lookup, clarifying question, decline) in 8 to 13 s each | Genie API, 2026-12-02. Not an accuracy claim: accuracy is measured in Phase 7 |

## Genie evaluation (Phase 7, measured 2026-12-02)

| Metric | Value | How measured |
|---|---|---|
| **Accuracy on the held-out test split** | **17 of 19 (89.5%)**, asked once | `eval/run_eval.py --split all --final`, run eval-20261202T184137Z, scoring rules D-024 |
| Accuracy on the dev split (final space) | 28 of 32 (87.5%). The 4 failures have the right content in another layout | same run |
| Dev accuracy, baseline (table comments only) to final | 65.6% to 87.5% over 5 tuning changes | `docs/eval/changelog.md`, `ops.genie_eval_runs` |
| Out-of-scope questions declined | 9 of 9 (both splits) | same run |
| Ambiguous name ("Richmond") answered with a clarifying question | 2 of 2 | same run |
| Latency per question (Genie API, sending to finished reply) | median 14.8 s, 90th percentile about 20 s | `latency_seconds` in `ops.genie_eval_runs` for the final run |
| Benchmark leaks into the space | 0 | `scripts/genie_space.py check` |

## App (Phase 8, measured 2026-12-02)

| Metric | Value | How measured |
|---|---|---|
| Deployed | `enrollment-explorer` on Databricks Apps, status RUNNING, sign-in required (HTTP 302 without a token) | `databricks apps get`, curl |
| App unit tests | 39 passing (scope guard, Genie reply parsing with faked no-query, error and timeout replies, charts, events) | `tests/test_app.py` |
| Headless end-to-end test against live Genie | 5 of 5: page and data-as-of line, answer with table and SQL (Fairfax 2019-20 = 188,887), feedback, scope guard, events in `ops.app_events` | `tests/integration/test_app_live.py` |
| Grants held by the app's identity | 6: USE CATALOG; USE SCHEMA and SELECT on gold; USE SCHEMA on ops; MODIFY and SELECT on `ops.app_events` only (INSERT needs both) | `sql/governance/grants.sql` (`SHOW GRANTS` output) |
| Manual check in a browser (deployed app) | Passed after one fix. Answers, chart, clarifying question, follow-up, feedback buttons, phone width and keyboard-only use (Tab and Enter) all worked. The first check found events were not recorded (missing SELECT for INSERT). After the fix, the owner's question and thumbs-up reached `ops.app_events`, written by the app's identity, with no write errors since. | Owner, 2026-12-02. `ops.app_events` rows at 20:00 UTC, app logs |

## Security, CI and deploy (Phase 9, measured 2026-12-02)

| Metric | Value | How measured |
|---|---|---|
| App grants vs `sql/governance/grants.sql` | 6 of 6 present, 0 extra, across 16 objects (catalog, 4 schemas, every gold and ops table) | `scripts/check_grants.py --app enrollment-explorer` |
| Smoke test after deploy | PASS: app running, 200 signed in and 302 unsigned, 3 of 3 known Genie answers (14 s, 8 s, 9 s), latest job run 47 of 47 rules, grants match | `scripts/smoke_test.py`, job run 328590036869283 |
| CI checks run locally before the first push | ruff clean, sqlfluff clean (18 files linted, 5 skipped with reasons), 212 unit tests passing | the commands in `.github/workflows/ci.yml` |
| CI on GitHub | green: 2 of 2 jobs (lint and tests; secrets scan over the whole history) on commit 5d5084b | GitHub Actions, checked by the owner 2026-12-02 |
| Revised-file handling (scratch test) | a file revised with the same row count: the row-count rules passed, the checksum rule failed and named it; the next run reloaded exactly that file (223 rows, new value in, old value out, 0 duplicates) | D-029, scratch schemas |
| Rebuild rehearsal (job, Genie space, app, silver and gold deleted, then rebuilt from the runbook) | 12 min 20 s to a passing smoke test; 24 of 24 tables identical to the pre-teardown snapshot | D-028, `scripts/compare_tables.py --right-prefix prerehearsal_`, `scripts/smoke_test.py` |
| Secrets in git history | 0 token patterns, 0 credential files | regex scan of `git log -p --all` before adding gitleaks |
| Gold-only SQL check, false positives | 0 of 195 SQL statements Genie wrote in the 8 evaluation runs | `guard.reads_outside_gold` over `eval/runs/*.json` (D-031) |
| Answer cache, live | repeated first question 1.5 s (cached) vs 21.6 s (Genie), identical rows | real page in AppTest, 2026-12-02 (D-031) |
| Rate limit and withholding, live | 3rd new question in a minute refused at an app limit of 2; a faked ops read shown as withheld with 0 rows | same check (D-031) |
| Pipeline run as the service principal | 48 of 48 rules pass; bronze 2.4 min, silver 0.9 min, gold 1.7 min; all 37 tables and views owned by the principal afterwards | job run 1103516776881611, `information_schema.tables` (D-032) |
| Ops-maintenance job, full run | 5 of 5 tasks succeeded in 1.9 min: event files loaded, retention applied, 8 backup snapshots (first run), 7 of 7 monitor rules pass, grant drift check passes | job run 872550043836514 (D-032) |
| Monitoring catches a real signal | the first run's `monitor.app_withheld_answers_24h` failed on the faked withheld answer from the D-031 live check (a test row, then deleted) | D-032 |
| Smoke test after D-032 | PASS, including the catalog-level grant check | `scripts/smoke_test.py` |
| Race by grade (D-033) | race data 173,805 → 1,122,119 rows; raw 1,271,837 rows; new gold table 146,269 rows; 53 of 53 rules pass; race by grade matches the grade endpoint exactly (0 of 106,548 school-grades differ) | job run 681711419875519, `scripts/dq.py` |
| Dev benchmark after race by grade | 27 of 32 (84.4%) on the final space; 26 of 32 for the old space on the same day (2 platform errors) | `ops.genie_eval_runs`, `docs/eval/changelog.md` |
| Allow-list on Genie's SQL (D-034) | 0 of 224 distinct real Genie queries withheld; 21 of 21 attack cases withheld, including both outside-review bypasses | `guard.query_problem` over `ops.genie_eval_runs` and `ops.app_events`, `tests/test_guard.py` |
| Redaction before Genie (D-034) | 0 of 59 real questions changed; a live question with two phone numbers reached Genie as `[phone]` (read back from Genie's API) | `events.redact`, live AppTest |
| Re-score with the tightened scorer (D-034) | 1 of 371 stored answers changed (run 1, q005, wrong order); final run unchanged | `eval/rescore_runs.py` |
| Held-out test by question group | 10 of 11 groups pass in every phrasing (62% to 98%) | final run, eval-20261202T184137Z |
| Gold staging and publish (D-035) | 23 of 23 gold rules on `gold_next` before publishing; 200,270 rows published, equal on both sides; own keys re-added, all pointing at `gold`; app grants kept | job run 576621313153020 |
| Sealed event loading (D-035) | 18 files read (sealed and older plain), 9 new rows, 0 unreadable, 0 left in the inbox | ops-maintenance run 1004440709382924 |
| Grant drift check scope (D-035) | 64 objects: the catalog, 6 project schemas, every table in them, the volumes (19 before) | `scripts/check_grants.py`, `scripts/smoke_test.py` |
| Evaluation artifacts (D-035) | artifact SHA-256 and deployed-space SHA-256 both match on re-download | eval-20261203T172440Z |
| Fresh held-out benchmark, seven-table space (D-036) | 21 of 24 (87.5%, 69% to 96%); 10 of 12 groups; 3 failures, all "change between two years" | eval-20261203T191351Z, artifact sha256 8f4f5c56a955... |
| Demo recording checked against gold (D-036) | 6 of 6 numeric answers match independent SQL (plus the Henrico list and the Richmond clarification checked by hand); the kindergarten change question was reversed in 2 of 4 tries and was not used | `scripts/record_demo.py` |
| "Change between two years" fix (D-037) | wrong answers on 12 dev change questions: 6 of 24 before, 1 of 24 after (2 runs each); original dev split 27 of 32, unchanged; seen re-check of the benchmark's change questions 4 of 4 (was 1 of 4) | `eval/questions_change_dev.csv`, `ops.genie_eval_runs` |
| Known vulnerabilities in pinned dependencies | 63 before (Streamlit 1.50.0: 2, Pillow 11.3.0: 59, sqlfluff 3.5.0: 2); 0 after upgrading to 1.67.0, 13.0.0 and 4.5.0 | `pip-audit -r requirements-dev.txt -r app/requirements.txt` (D-032) |

## Tests

| Metric | Value | How measured |
|---|---|---|
| Unit tests | 409 passing, 17 skipped (D-039; includes the offline demo page from D-036), on Python 3.12.13 (D-032) (the skipped ones are the warehouse and live-app integration tests) | `pytest` (2026-12-10) |
| Integration tests | 11 passing against a warehouse | `RUN_WAREHOUSE_TESTS=1 pytest tests/integration` |
| Coverage | not measured yet | |

Data is small: exact row counts only, no "big data" claim.
