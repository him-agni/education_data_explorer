# Decision log

Newest entries last. Phase 0 checks are in `docs/feasibility.md`.

## D-001: Years covered (2026-11-23)
Pull 2015-2024 for Virginia. 2024 is the latest year with data (2025 directory is empty and 2025 enrollment returns HTTP 500). Evidence: live API calls.

## D-002: State-ready design (2026-11-23)
All tables carry `state_fips` and `state_name`. Pull script and job take a list of states. Only Virginia (51) is loaded in v1. Decided with the project owner.

## D-003: Where the pull runs (2026-11-23)
`educationdata.urban.org` is reachable from a Databricks serverless notebook (HTTP 200). **Decision (project owner): the pull runs inside Databricks by default**, writing straight to `/Volumes/workspace/bronze/raw`, with no upload step. The script must also keep a local mode as a backup. Only one small page was tested so far, so a full multi-year pull inside Databricks is still to be proven.

## D-004: Title I scope (2026-11-23)
Title I fields are empty for 2022-2024 in the Virginia directory (populated 2015-2021). **Decision (project owner): keep the Title I benchmark question, scoped to 2015-2021.** Genie instructions must state that Title I data ends in 2021, and the benchmark also checks that Genie says so instead of guessing for later years.

## D-005: Data terms (2026-11-23)
Urban's data is under ODC-By v1.0. Attribution is required (cite the portal and the dataset). Urban asks to be notified of public projects. The plan still commits only the pull script and manifest, not raw files.

## D-006: Raw file layout (2026-11-25)
Files are written to `ccd/<dataset>/fips=<state>/year=<year>/part.jsonl` plus one `manifest.json`. The plan's layout was `ccd/<dataset>/year=<year>/`. The extra `fips=` level supports the state-ready design (D-002). All grade requests for one year go into one file per dataset (the `grade` field is in every row).

## D-007: Deterministic raw files (2026-11-25)
`pull_urban.py` sorts keys and rows before writing, uses LF line endings and UTF-8. Re-running on unchanged source data gives byte-identical files and the same sha256 (checked: second run of Virginia 2022 reported `unchanged`). Values are never altered. A file is rewritten only when its bytes change.
Known catch for Phase 2: `COPY INTO` remembers files by path. If Urban revises data and a file is re-pulled with new content at the same path, `COPY INTO` will skip it. Bronze loading must handle this on purpose (for example a forced reload, or rebuilding bronze from the manifest checksums).

## D-008: Grades requested (2026-11-25)
`enrollment` requests every codebook grade: `pk`, 0-15, 99, 999 (19 requests per year). Empty grades cost a request but protect against silently missing a grade in another year. `enrollment_race` requests only grade 99 (total) for v1.

## D-009: Full pull ran as a serverless Databricks job (2026-11-25)
`databricks jobs submit` ran `pull_urban.py` on serverless compute and wrote straight to `/Volumes/workspace/bronze/raw/urban`: Virginia 2015-2024, directory and enrollment, 20 files, 0 failures. All 20 files match their manifest checksums, sizes and line counts. Notes for the Phase 5 job definition:
- A serverless task needs an `environments` block and an `environment_key` on the task. `{"environment_version": "4"}` was accepted (an empty spec is rejected).
- Databricks' runtime reports `sys.exit(0)` as a failed task (SystemExit). The script now exits only on a non-zero code.
- On Windows Git Bash, set `MSYS_NO_PATHCONV=1` for `databricks api` and path arguments that start with `/`.

## D-010: Where the manifest is committed (2026-11-25)
The manifest produced by the Databricks run is committed as `manifests/urban_manifest.json` (public URLs, row counts, checksums, fetch times). Raw data files are not committed.

## D-011: Bronze load design (2026-11-25)
- Tables are created schema-less (`CREATE TABLE IF NOT EXISTS bronze.x;`) and `COPY INTO ... FORMAT_OPTIONS ('primitivesAsString'='true') COPY_OPTIONS ('mergeSchema'='true')` infers the columns. Confirmed to work on Free Edition. Result: all source columns are strings; only `_ingested_at` is a timestamp, `_source_file` is a string.
- `PATTERN = '*/*/part.jsonl'` is required for the `fips=<n>/year=<y>/part.jsonl` layout. `**/part.jsonl` fails with PATH_NOT_FOUND (each `*` matches one folder level).
- `_source_file` values look like `dbfs:/Volumes/<catalog>/bronze/raw/urban/ccd/<dataset>/fips=51/year=2015/part.jsonl`.
- SQL files use `${catalog}` and `${pulled_on}` placeholders, filled by `scripts/run_sql.py` (`--catalog`, `--set pulled_on=...`). A missing placeholder is an error, never a silent blank.
- Bronze column comments are generated from Urban's own codebook labels by `scripts/comment_bronze.py`.
- `scripts/check_bronze.py` compares rows per source file with the manifest (exit code 1 on any mismatch). It is the guard against a half-uploaded or half-loaded file and is a pure, unit-tested comparison.
- Still open (from D-007): what to do if Urban revises data and a file is re-pulled at the same path. `COPY INTO` would skip it. Current stance: detect via checksum vs manifest, and load revisions from a new path so silver's "keep the latest `_ingested_at`" rule picks the newest row.

## D-012: District directory pulled in v1; division = regular school district in any year (2026-11-25)
Supersedes the earlier plan to defer the district directory. The school directory has no agency type, so a count of "divisions" could only be guessed from names. The district directory has Urban's own `agency_type`. Facts from the data: 209 agencies in 2024 (131 regular local school districts, 61 specialized, 17 state-operated). 132 agencies are type 1 in at least one year. Greensville County and Williamsburg-James City County were type 3 (supervisory union) in 2015-2016. 62 agencies were relabelled from type 4 to type 9 in 2018.
Rule: `silver.district_year.is_school_division` is true when the agency is type 1 in ANY year. A per-year filter would leave about 14,267 students outside divisions in 2015; the any-year rule leaves 97. Decided with the project owner.
Consequence for gold: division tables use `is_school_division`. The state total includes every agency, so it matches VDOE. Division sums differ from the state total by 0.005% to 0.024%.

## D-013: Silver design (2026-11-25)
- Checks are written as views (`silver.v_*_checked`) that flag each bronze row with a reason, so the silver table and the quarantine insert read one definition of "bad".
- One quarantine table for all sources (`silver.quarantine`, with `source_table`, the raw key fields and the whole row as JSON). The plan named `quarantine_enrollment`; one table is simpler to count and to report on.
- Duplicate losers are quarantined with reason `duplicate_loser`, so the proof is bronze = silver + quarantine.
- Enrollment is split into `silver.enrollment` (individual grades) and `silver.enrollment_total` (grade 99), so the total can never be added to the grades.
- The state check compares ID prefixes with `fips` instead of hardcoding 51 (state-ready design, D-002).
- Dimension tables are generated from the codebook by `scripts/gen_dim_sql.py`, not typed by hand.
- Null enrollment is read as `missing` (see the data dictionary note).
- No staffing, finance or score columns are carried into silver.

## D-014: Silver rules are tested with injected bad rows (2026-11-25)
The real Virginia data is clean: 0 rows quarantined. A silent quarantine proves nothing about the rules, so `tests/integration/test_silver_rules.py` runs the real silver SQL against scratch schemas holding deliberately corrupted rows, then drops them. All 9 enrollment reasons fire once, the newer duplicate wins, special values map to NULL plus a status, and the any-year division rule holds. The test needs a warehouse, so it is skipped unless `RUN_WAREHOUSE_TESTS=1` (CI cannot run it).

## D-015: Testing before gold found data issues that gold must carry (2026-11-25)
Pre-gold testing (rebuild identity, fresh clone from GitHub, 14 manual checks) passed. It also surfaced source-data issues, listed in the data dictionary: a division merger (Covington City into Alleghany Highlands, 2022), 11 division-years with 15% or larger swings that school counts do not explain, and "schools reporting" that varies by year.
Gold design consequences (proposed for Phase 4, to confirm there): `division_year_enrollment` carries `schools_reporting` beside the enrollment; year-over-year change and percent change are columns; a flag marks swings of 15% or more; Genie instructions say that large single-year changes can come from mergers or reporting changes and that causes are not established. The Phase 5 stability rule should warn on these swings and not fail the run.

## D-016: Race data in v1; zeros that stand in for missing totals become NULL (2026-11-25)
Race enrollment (grade 99 split by race, 173,805 rows) is pulled, loaded and cleaned in v1, as recommended at the start. Findings: every school-year has one row for races 1-7 and 99 (race 9 "Unknown" for fewer schools); race groups sum to the race 99 total and to the grade-99 total in all 10 years and school by school (0 mismatches). Trap: for the 21 school-years whose total is null, every race group is `0`, not null. Silver sets those zeros to NULL with status `missing`, so demographic shares do not count non-reporting schools as having no students. The race 99 row is kept in `silver.enrollment_race_total`.

## D-017: Gold design (2026-11-25)
- Six gold tables built around the benchmark questions (see the data dictionary). Each has one grain, plain column names, comments on every column (83 in total) and an informational primary key. Child tables have informational foreign keys to `division_year_enrollment`.
- `division_name` is the latest name per division ID, so grouping and joining work across years. History stays in `silver.district_year`.
- Year-over-year columns compare with year-1 by join, not by `LAG`, so a gap year cannot produce a wrong comparison.
- `large_swing_flag` (15% or more in one year) and `schools_reporting` / `schools_missing_enrollment` travel with the enrollment (follow-up to D-015).
- Openings and closings use the directory status (New, Closed, Reopened, Changed agency), not first and last year listed, because a school that changes agency gets a new ID. Covington High is the proof case.
- `division_type` is derived from the name (County, City, Other). Three divisions fall under Other.
- Constraints are informational (not enforced); they document the joins for Genie.
- `scripts/check_gold.py` checks comments, keys, grade and race reconciliation, the division-versus-state gap (limit 0.05%, observed at most 0.024%) and one name per division.

## D-018: Benchmark design (2026-11-25)
- `eval/questions.csv`: 46 questions in 26 groups: 16 answerable base questions (the 8 answerable seed bullets expand into 10 groups, g01 to g10, because the growth and shrink bullet gives 3; groups g11 to g16 are 6 of my own) with 2 to 3 phrasings each, one "ask to clarify" group (Richmond City versus Richmond County), and 9 declines (8 out of scope plus the Title I 2023 edge case). All 16 gold SQL queries run on the gold tables.
- Phrasings of one question always share a split, so tuning on a dev phrasing cannot leak into a held-out test phrasing. The test split is 16 rows (35%).
- Gold SQL uses the documented defaults (growth means percent change; "since 2015" compares 2015 with the latest year; Title I questions use 2021, the last year with data). It does not claim to be the true answer, for example Radford City tops the percent-growth ranking because of an unexplained 2020 jump.
- `eval/validate_questions.py` enforces the structure (unit-tested) and, with `--live`, runs every gold SQL.
- The questions are a draft for the project owner's review before Genie is built.

## D-019: Benchmark changes after the owner's review (2026-11-30)
The project owner reviewed all 26 groups. Everything was kept except:
- g04 ("fastest-growing") was ambiguous between size and performance. Reworded so it says enrollment / number of students. The remaining choice (percent change, not headcount) is still the documented default.
- Added g18 (dev, 2 phrasings): single division with the largest headcount increase since 2015.
- Added g19 (test, 2 phrasings): single division with the largest headcount decline since 2015.
- Added one phrasing to g13 ("growing or shrinking" latest year vs previous year).
Result: 51 questions in 28 groups (18 answerable groups with gold SQL, 1 clarify, 9 declines); 32 dev, 19 test (37%). Phrasings of one question still share a split. The live run of the new gold SQL is pending a Databricks re-login.
Update (2026-12-02): `eval/validate_questions.py --live` passed for all 18 gold SQL queries. g18 returns Loudoun County (+5,284 students, 2015 to 2024) and g19 returns Fairfax County (-6,484).

## D-020: Data-quality rules and limits (2026-12-02)
47 rules in `scripts/dq.py`: 4 bronze, 24 silver and 19 gold. Each rule measures one number and grades it pass, warn (recorded, the job goes on) or fail (the job stops before the next layer). A check that cannot run is a fail, never a silent pass. Every run writes one row per rule to `ops.dq_results`. The rules come from the earlier check scripts and manual checks, so there is one definition of each check. `check_bronze.py`, `check_silver.py` and `check_gold.py` now print the same rules without recording them.
Limits set from the real data (measured 2026-12-02):
- Count rules (manifest match, bronze = silver + quarantine, unique keys, ID lengths, grade and race sums, comments, primary keys, the division-versus-state gap, one name per division, years present): fail above 0. The real data has 0 everywhere.
- Quarantine share per bronze table: warn above 0%, fail above 1%. The real data quarantines 0 rows, so any rejection deserves a look, and more than 1% means the source changed shape.
- Schools with no reported total, in the worst year: warn above 1%, fail above 5%. Observed: 0.80% (2022, 15 of 1,884).
- Largest one-year statewide change: warn above 5%, fail above 10%. Observed: 3.49% (2020, the pandemic year). A 10% change in one year would mean a lost or doubled load, not a real change.
- Division-years with a swing of 15% or more: warn only, above the 11 known and documented ones (D-015). This is the only rule that never fails.

## D-021: Pipeline job design (2026-12-02)
- Defined as a Databricks Asset Bundle (`databricks.yml`, `jobs/education_pipeline.job.yml`), deployed with `databricks bundle deploy`. Bundles work on Free Edition.
- Tasks: should_pull → pull (optional, off by default) → bronze → check_bronze → silver → check_silver → gold → check_gold. Each layer is checked before the next is built, so a fail stops bad data from moving up. Gold is still replaced before `check_gold` runs. A staged swap was judged too much for this size.
- The tasks are serverless Python tasks (environment version 4, `databricks-sdk` and `requests` pinned to the tested versions). They run the repo's SQL on the SQL warehouse through `scripts/run_sql.py`, the same code used from a laptop, so what is tested is what runs. `scripts/run_step.py` builds a layer and writes `ops.run_log`, and `scripts/run_dq.py` runs the rules.
- Parameters: `pull`, `states`, `years`, `datasets`, `catalog`, `raw_root`, `schema_prefix`. Silver and gold always rebuild from all of bronze, so `states` and `years` limit the pull and are recorded in the run log. `schema_prefix=test_` runs the whole job against scratch schemas (`test_bronze`, …), which is how the job was tested. The bronze SQL takes `${raw_root}` instead of a fixed Volume path for the same reason.
- The failure-alert email is a bundle variable with no default. Its value lives only in `.databricks/bundle/dev/variable-overrides.json`, which is gitignored, so the address is never committed.
- Task arguments use the single-token `--flag=value` form, so an empty parameter such as `schema_prefix` cannot shift the arguments after it.

## D-022: Two platform traps found while building the job (2026-12-02)
- **A skipped task skips everything after it, and the run still shows success.** With `bronze` depending only on `pull`, a run with `pull=false` excluded every task and reported SUCCESS in 7 seconds. `bronze` now depends on both branches (`should_pull` false, or `pull`) with `run_if: AT_LEAST_ONE_SUCCESS`. A failed pull still stops the run.
- **A doubled quote in a SQL value drops the apostrophe.** On the warehouse, `SELECT 'It''s'` returns `Its` (two literals joined), while `'It\'s'` returns `It's`. In `COMMENT` statements a doubled quote works: the live gold comments keep their apostrophes, and no bronze codebook label has one. New code that writes values (`scripts/ops_log.py`) uses backslash escaping, and a unit test pins this down.
- **Serverless retries a failed task once by default, and `max_retries: 0` does not stop it.** A zero is dropped on deploy, and serverless auto-optimization then retries the task. A retried check only fails again and writes its `ops.dq_results` rows twice. Build steps keep one retry on purpose (`max_retries: 1`): each is safe to repeat (bronze loads are idempotent, silver and gold are full rebuilds). Check tasks set `disable_auto_optimization: true`, which switches the retry off.
- **Git Bash rewrites `/Volumes/...` in CLI arguments** to `C:/Program Files/Git/Volumes/...`. One test run failed this way: the bronze step logged the bad path and failed, and the alert email arrived. Always set `MSYS_NO_PATHCONV=1` before `databricks bundle run --params raw_root=/Volumes/...`.

## D-023: The Genie space is defined in the repo (2026-12-02)
- The space "Virginia School Enrollment Explorer" is built from `genie/space.json` (title, tables, sample questions), `genie/instructions.md` (text instructions) and `genie/examples.sql` (10 example question-and-SQL pairs). `scripts/genie_space.py deploy` creates the space or updates it in place, using the serialized-space API that the CLI and SDK provide. The space is found by its title, so no ID needs to be stored. A deploy round-trip returns exactly what was sent, and redeploying updates the same space.
- Only the six gold tables. Their column comments carry the synonyms (division, district, LEA, and so on), so the synonyms are not repeated in a separate list.
- Sections can be deployed one at a time (`--sections tables` is comments only). That supports the Phase 7 loop: a baseline from comments alone, then one change at a time.
- **Keeping the score honest.**
  - The instructions hold only the documented defaults (D-004, D-018: growth means percent change, "since 2015" means 2015 against the latest year, Title I uses 2021 when no year is given) and general facts about the data. A drafted rule about "last year" was removed because it mirrored the wording of a test question.
  - The examples use divisions and years the benchmark does not ask about.
  - `genie_space.py check` refuses any example or sample question that repeats a benchmark question, and any example SQL that repeats a gold SQL. A unit test runs the same check on the repo's space.
- Ambiguous short names found in the data: Richmond, Franklin and Roanoke each have a City and a County division. The instructions say to ask which one is meant.
- The smoke test used no test-split questions. A lookup returned the right number (Fairfax 2019-20, 188,887) in 13 s. "Richmond" got a clarifying question. Class size was declined with no SQL (8 s).

## D-024: How Genie answers are scored (2026-12-02)
`eval/run_eval.py` asks every question in a new Genie conversation, through the API, at most about 5 questions a minute. It scores each answer with pure, unit-tested functions (`tests/test_run_eval.py`, 34 tests) and writes one row per question to `ops.genie_eval_runs`, with the git commit and deployed sections, so every score traces back to the exact space.
- **Answer questions:** Genie's result must have the same number of rows as the gold SQL's result, and the required columns must be found in it with the same values, row by row. Row order, column names and extra columns do not matter: "which five divisions" is answered by the five, in any order. Numbers are compared after rounding to 1 decimal, and a school-year label such as 2019-20 equals 2019. A percent given as a fraction (0.047 for 4.7%) does not match.
- **Required columns** (`eval/required_columns.json`): every gold column by default. Ranking and "which" questions need only the names, because the right set of names can only come from the right measure. Single-value questions need only the value. The race mix accepts either shares or counts. q022 (charter count and share) needs both, while its sibling q023 (share only) needs the share.
- **Ask to clarify:** pass when Genie asks a question back and returns no numbers. Listing both Richmond divisions with their numbers is a reasonable reply, but it is not what the benchmark asks for, so it fails.
- **Decline:** pass when Genie runs no SQL, or its SQL returns no rows. Returning a number counts as answering, for example a count of 0 Title I schools for 2023.
- **Failure tags** (automatic): error, no_sql, row_count, values, asked_clarification, answered_instead_of_declining, did_not_clarify. Causes such as wrong table, year or measure are tagged by hand in `docs/eval/changelog.md`.
- **Test split guard:** `--split test` refuses to run without `--final`, so held-out questions cannot be run by accident while tuning.
- **Strict scoring kept after the baseline (owner decision, 2026-12-02).** Three baseline failures had the right content in another shape: q006 ranked all 131 divisions when no count was asked (its top five are right), q012 used the county name instead of the division name, and q020 used 20 long rows instead of 10 wide ones. The scorer was not relaxed after seeing results, and Genie is not tuned toward the scorer's shape. These are reported as "right content, other shape", and the headline accuracy is a conservative lower bound.
- **Correction (2026-12-02):** the "ask to clarify" check first looked only for a question mark, so "Please specify whether you mean Richmond City or Richmond County" was scored a fail. That broke the rule above. Request phrases now count as asking back, and the stored clarify and decline replies of every earlier run were re-scored (one change: run 2, q036). See `docs/eval/changelog.md`.

## D-025: When tuning stopped, and the reported numbers (2026-12-02)
- Tuning ran on the dev split only: baseline plus 5 changes (`docs/eval/changelog.md`). It stopped when every remaining dev failure was a shape failure. Changing Genie's layout to suit the scorer was ruled out by the owner (D-024). Dev scores in the last three tuning runs were 28, 27 and 29 of 32, so run-to-run noise is about one or two questions.
- The test split was asked once, on the final space: **17 of 19 (89.5%)**. Dev on the same run: 28 of 32 (87.5%). These two numbers are the reported accuracy. The test result is not tuned further.
- The two test failures (g15) are a different reading of "every year from 2019 to 2024". The benchmark's reading stays as set before any Genie run, and the result is reported as measured. If the wording is ever changed, that needs a new, never-seen test question, not a re-run of this one.
- Lesson recorded: an instruction can be confidently wrong. "A school that changed division is neither an opening nor a closing" made Genie drop Covington High's real 2023 closing (run 3). The gold table was right and the instruction was fixed. The gold column comment on `changed_agency` says something similar and is a candidate for clearer wording (open item).

## D-026: App design (2026-12-02)
- **Streamlit 1.50.0 on Databricks Apps**, the version proven in Phase 0. It is deployed through the same Asset Bundle as the job (`resources/explorer.app.yml`). The Genie space is attached with "Can run" and the warehouse with "Can use". App name `enrollment-explorer`. It sits behind workspace sign-in: an unsigned request is redirected to login (HTTP 302).
- **Least privilege** (`sql/governance/grants.sql`): the app's service principal can read the gold schema and add rows to `ops.app_events`. Nothing else: no bronze, silver or other ops tables, and no DDL. The SQL is run once per new app identity with `--set app_sp=<application id>`.
- **"Data as of" comes from a one-row `gold.dataset_info`** that the pipeline builds (school years covered, pull date, source), so the app reads only gold. Its `_built_at` column starts with an underscore, so the rebuild-identity check skips it. It is not part of the Genie space.
- **Modules:** `genie_client.py` turns a Genie reply into one of answer, empty, clarify, message, error or timeout, retrying once after an error (Genie's FAILED status hit 3 of the 246 questions asked in Phase 7). A timeout is not retried, because that would double the wait. `results.py` chooses a chart (line for years, bar for up to 25 categories, none for a single value or a long ranking) and shortens tables to 25 rows. `events.py` writes `ops.app_events` with named statement parameters, never by pasting the typed question into SQL, and a logging failure never breaks the page. All pure and unit-tested (39 tests), with faked Genie replies for the no-query, error and timeout cases.
- **Scope guard:** topics the data does not cover (test scores, graduation, staff and ratios, spending, attendance, programs, forecasts) get an instant, consistent answer, with no 15-second trip to Genie. Genie's own instructions decline the same topics as a second line. The patterns are word-bounded and tested against near misses ("Russell County", "graduating seniors").
- **Limits:** 20 questions per browser session, and 400 characters per question. "Start a new conversation" clears the chat but not the count. Reloading the page starts a new session, so this is a guard against runaway use, not a hard quota.
- **Feedback** is two text-labelled buttons ("👍 Helpful", "👎 Not helpful"), recorded once in `ops.app_events` and passed to Genie's own feedback. `st.feedback` was dropped: Streamlit 1.50's test harness crashes on it while it has no value, and plain buttons are equally keyboard- and screen-reader-friendly.
- **Free Edition stops the app 24 hours after it starts.** Restart it with `databricks bundle run explorer` (redeploys `app/` and starts it). The handoff and the runbook carry the same instruction.
- **Follow-up questions stay in one Genie conversation**, so "Richmond City" works as an answer to Genie's clarifying question.
- **Tested end to end headlessly:** `tests/integration/test_app_live.py` drives the real page (Streamlit `AppTest`) against live Genie and checks the answer (188887), the SQL, feedback, the scope guard and the rows in `ops.app_events` (5 of 5 passed). It runs locally under the developer's identity. The deployed app's identity is checked by a person in a browser.
- **Correction found by the owner's browser check (2026-12-02):** the deployed app's events were not being recorded. Its logs showed `INSUFFICIENT_PERMISSIONS ... does not have SELECT on Table 'workspace.ops.app_events'`: in Unity Catalog, INSERT needs SELECT as well as MODIFY. The headless test passed only because it ran under the developer's identity, which holds every privilege. SELECT is now granted on that one table (not on the ops schema). As a result, the app's identity can read the event log, which holds questions people typed. The app code never reads it. Lesson: a permission test must run as the identity being tested. The headless test proves the page; the browser check proves the grants.
- The deployed app logs also showed the platform's source security scan reporting "scanner run failed" during the build (the app started normally) and a Streamlit deprecation warning for `use_container_width`, now replaced by `width="stretch"`.
- **Owner check, Richmond County (2026-12-02):** Genie's 650 elementary students (Pre-K to grade 5, 2024-25) for Richmond County Public Schools is right. It is a small rural division (1,398 students, three schools), not the city of Richmond (20,962). Genie first asked City or County, then stated its grade range and offered K to 5 (604) as an alternative.

## D-027: Security checks, CI and deploy checks (2026-12-02)
- **Grant drift check:** `scripts/check_grants.py` reads what the app's identity actually holds on the catalog, all four schemas and every gold and ops table (16 objects), and fails on anything missing **or extra**. Extra privileges are how least privilege erodes. A unit test keeps its expected list identical to the GRANT statements in `sql/governance/grants.sql`. The `SHOW GRANTS` lines moved out of `grants.sql` into this check.
- **CI** (`.github/workflows/ci.yml`, GitHub Actions on every push and pull request):
  - ruff (lint and format)
  - sqlfluff
  - pytest (the warehouse and live-app tests skip without credentials)
  - gitleaks over the whole git history

  The workflow token is read-only, and no Databricks credentials are stored in GitHub. Before adding it, the full history was searched for token patterns and credential files: none found.
- **SQL lint is set to the house style** (`.sqlfluff`: Databricks dialect, 2-space indents, upper-case keywords). Rules that only express taste are off (line breaks, join order, aliasing every expression, function and literal casing); parsing, reference and consistency rules stay on. Fixes made:
  - whitespace in 5 files (checked to be whitespace-only)
  - qualified column references in one gold file and two manual checks (same meaning)

  A pipeline run afterwards passed all 47 rules. Not linted, and why (`.sqlfluffignore`): the bronze files, because sqlfluff 3.5 cannot parse `COPY INTO`, and the generated `010_dimensions.sql`, whose generator is the source of truth.
- **Smoke test after a deploy:** `scripts/smoke_test.py` checks that the app is running and requires sign-in (200 signed in, 302 otherwise), that Genie gives three known answers (a number, a clarifying question, a decline) parsed by the app's own client, that the latest job run passed every rule and `gold.dataset_info` exists, and that the grants match. It asks Genie as the person running it. The app's own identity is covered by the grants check and a browser check.
- **Runbook:** `docs/runbook.md`: what runs where, restarting the app, health checks, refreshing data (new year, new state, scratch rehearsal), deploying each kind of change, a symptom, cause and fix table for the failure email, access and security, Free Edition limits, and the order for rebuilding from nothing.

## D-028: Rebuild rehearsal, partial teardown (2026-12-02)
Approved by the owner as a partial teardown. Deleted:
- the job and the app (`databricks bundle destroy`)
- the Genie space (trashed)
- the `silver` and `gold` schemas

Kept: the raw files, bronze, and all `ops` history (the evidence behind the reported numbers). The schemas were snapshotted first (deep clones) to prove the result.

Results:
- **Rebuilt by the runbook's steps in 12 minutes 20 seconds** (20:31:34 to 20:43:54 UTC), ending with a passing smoke test. The pipeline step took about 9 minutes.
- **All 24 tables identical** to the snapshot (17 silver, 7 gold), by row count and row hash (`scripts/compare_tables.py`). This is the second proof of rebuild identity after D-021.
- **The grant check detects drift.** On the new app identity it reported all 6 grants missing, then an exact match after `grants.sql` was run.
- **The deleted identity's grants were already gone.** Unity Catalog drops them with the principal, so nothing needed revoking.
- **One snag, fixed.** `databricks.yml` held the Genie space ID as a default, so step 3 of the old runbook failed on the app ("Space ... has been trashed"), and a real first deploy would fail the same way. The ID is no longer in `databricks.yml`: `genie_space.py deploy` writes it into the gitignored `.databricks/bundle/dev/variable-overrides.json`, and the runbook now creates the space before the app.
- The job and the Genie space got new IDs in the rebuild (see `databricks bundle summary` and the overrides file). The app URL is unchanged, and its identity is new.

## D-029: Revised source files are detected and reloaded (2026-12-02)
Closes the gap left open in D-007 and D-011, using the approach the owner chose: a load ledger with automatic reload.
- **Ledger:** `ops.bronze_loads` records every raw file loaded into bronze, with the manifest checksum, row count, action, run and time. Each bronze run compares the manifest with the ledger before loading (`scripts/bronze_ledger.py`, pure and unit-tested):
  - **new:** loaded by the normal `COPY INTO`
  - **unchanged:** nothing to do
  - **revised:** the checksum differs, or (before the ledger existed) the bronze row count differs. The file's old bronze rows are deleted (matched on `_source_file`) and that one file is reloaded with `COPY INTO ... FILES = (...) COPY_OPTIONS ('force' = 'true')`.
  - **already in bronze:** files loaded before the ledger existed, recorded once if their row count matches.
- **Bronze is no longer strictly append-only:** a revised file's rows are replaced. This is deliberate, because bronze must match the raw files, and the pull already overwrites a revised raw file. The ledger keeps the history of checksums.
- **New rule** `bronze.checksums_match_manifest`, which fails above 0. It catches what the row-count rule cannot: a file whose values changed while its row count stayed the same. There are now 48 rules (5 bronze, 24 silver, 19 gold).
- **Tested end to end in scratch schemas:**
  1. First load: 40 new files, all rules pass.
  2. Second run: 40 unchanged, nothing reloaded.
  3. One file revised with the same row count: the four row-count rules still passed, and the new checksum rule failed and named the file.
  4. Next bronze run: exactly that file reloaded, the revised value present, the old value gone, no duplicates, all rules pass.
- **On the real tables**, the first run recorded the 40 existing files once (the "already in bronze" case).

## D-030: Open items closed after v1.0.0 (2026-12-02)
The owner chose to clear the open items in one batch, after tagging v1.0.0 and before Phase 10.
1. **Revised source files:** fixed with the load ledger (D-029).
2. **2022 statewide total against VDOE:** VDOE's statewide page now shows only 2023-24 onward. So the check used VDOE's own school-level Fall Membership files (Virginia Open Data Portal), first validated on 2023-24, where they run 0.03% below the official figure. Urban 2022 is 0.24% below VDOE. It also extended the check to 2019 to 2023, which are within 0.08% to 0.59% (data dictionary).
3. **LinkedIn verification and app quota:** the quota question is closed, because the project runs on one app. Verification is the owner's account step, outside the project.
4. **Phase 0 leftovers:** the workspace folder `genie-hello-app` and the scratch notebook were deleted, after their contents were checked. The hello-world source is kept in `feasibility/hello_genie_app/`, and the notebook's result is in `feasibility.md`. A third leftover, the folder `education-data-explorer/scripts` (older copies of four repo scripts from the Phase 1 manual upload), was also deleted with the owner's approval.
5. **Source plan document:** closed. Everything it was needed for is built or decided, and Phase 10 chooses its own README order for the owner to review.
6. **Gold comments on openings and closings:** `changed_agency` and `closed_school_year` now say that a move is not itself a closing, but a school that moved can close later and is then counted (Covington High, 2023). This is the same lesson as D-025. The reported evaluation numbers came from the earlier wording and stand as measured.
7. **Benchmark g15:** kept as is and documented (D-025). The reported test accuracy stays 17 of 19.

## D-031: Security review: limits, a shared answer cache, and stricter inputs (2026-12-02)
The owner asked for a full security review. Its findings and the fixes made are below; weaknesses left open are in the handoff's open items.
- **Rate limits across sessions** (`app/guard.py`, settings in `app/app.yaml`). The 20-question session limit was the only limit, and a page reload reset it. Now:
  - every submission counts toward 15 a minute per user, blocked ones included, so nobody can flood `ops.app_events`
  - Genie calls are limited to 5 a minute and 100 a day per user, and 10 a minute for the whole app
  - at most 4 Genie calls run at once
  - users are told apart by a hash of the sign-in header the Databricks Apps proxy adds; the hash is not logged
- **Shared answer cache.** A conversation's first question is answered from memory if anyone asked it, worded the same, in the last hour (case, spaces and end punctuation ignored). That costs no Genie call and no limit. The key includes gold's build time, so a rebuild starts fresh.
  - Only `answer`, `empty` and `message` results are shared, never `clarify`, because its follow-up needs the conversation.
  - Conversation and message IDs are dropped, so one user's follow-up can never join another user's conversation. A follow-up to a cached answer starts a new conversation (the trade-off).
  - Cached answers are logged as `event_type = 'cached'`.
- **Genie's SQL is checked before rows are shown.** The app identity can read `ops.app_events`, which holds other people's questions, because INSERT needs SELECT (D-026). Anything that is not a single SELECT or WITH, or that names bronze, silver, ops, system or information_schema tables, or file and secret functions, is shown as "withheld" instead. All 195 SQL statements Genie wrote in the evaluation runs pass the check.
- **Model text is made inert.** Genie's text, the question and suggestion labels are rendered without images, links or clickable URLs, so a steered answer cannot make a browser fetch a URL. Streamlit already escapes HTML.
- **No tracebacks in the browser.** Streamlit's default `showErrorDetails = "full"` is now `none`. Also: viewer-only toolbar, and a 50 MB websocket cap instead of 200 MB.
- **Inputs pasted into SQL are held to safe shapes.**
  - `--catalog` and `--schema-prefix` (job parameters anyone with run rights can change) must be plain names, and `--raw-root` must be a plain `/Volumes/...` path.
  - Manifest file paths must match the exact layout the pull writes before the ledger puts them into DELETE and COPY INTO statements.
  - This also removed the ledger's `''` quoting, which is wrong on Databricks (D-022).
- **The pull follows `next` links only on the same https host.**
- **CI:** actions pinned to commit SHAs, checkout without stored credentials, `pip-audit` over the pinned dependencies, and Dependabot.
- **Found on the way:** an answer whose SQL returned no rows was shown as a bare notice without its SQL. It now shows the text, a "no rows" note and the SQL.
- **Tested:** 292 unit tests (71 new), 5 of 5 live app tests. A live check of the real page in four sessions: a faked ops read was withheld; a repeated question came from the cache in 1.5 s instead of 21.6 s, with identical rows; and the third new question in a minute hit the app-wide limit.

## D-032: Security review follow-up: open items 8 to 15 closed (2026-12-02)
The owner asked to fix the weaknesses left open by D-031.
- **8. Privacy of questions.** Owner's choice, on the builder's suggestion: keep app events for **90 days**.
  - The daily `retention` task deletes older rows and runs `VACUUM`, so they also leave the table's history after 7 days.
  - Before an event is stored, `app/events.py` replaces email addresses, phone numbers and SSN-shaped numbers. Enrollment numbers, years, ranges and school IDs are kept (unit-tested).
  - App events are not backed up, so no copy outlives the retention period.
  - Rule `monitor.app_events_past_retention` fails if anything older survives.
  - Genie keeps its own copy of each conversation, outside this project's control.
- **9. The jobs no longer run as the owner.** A service principal `education-pipeline` runs both jobs (`run_as`, found by display name, so no ID is in git).
  - It owns the five project schemas and their volumes and tables (`sql/governance/pipeline_grants.sql`, `scripts/transfer_ownership.py`). It has the warehouse ("Can use") and nothing else in the workspace.
  - The owner keeps ALL PRIVILEGES and MANAGE on the same schemas, so laptop scripts, the evaluation and the Genie UI work as before.
  - Found on the way:
    - binding a job to a principal needs the "Service principal: User" role, which its creator does not get automatically
    - the principal needs the `workspace-access` entitlement, or every task fails at once
    - only an admin can give a view to a principal, so the four silver views were dropped and are recreated by the silver step
- **10. Backups.** Every 7 days the `backup` task snapshots the tables that cannot be rebuilt, and bronze, into `ops_backup` with a dated `DEEP CLONE`, keeping 5.
  - Covered: the ops run log, rule results, evaluation runs and load ledger.
  - Rule `monitor.days_since_backup` fails after 8 days without one.
  - Restore steps and an offsite copy of the raw files are in the runbook. The snapshots share the workspace, so the offsite copy is what protects against losing the account.
- **11. Monitoring.** A daily job `ops-maintenance` (06:00 New York) runs the new `monitor` rule layer. Any failure sends the same email as the pipeline.
  - `monitor.app_failed_answers_24h`: over 25% failed or timed out, with 5 or more questions asked.
  - `monitor.app_withheld_answers_24h`: any withheld answer.
  - `monitor.app_rate_limited_24h`: warns above 50.
  - Retention and backup age (above).
  - `monitor.failed_rules_7d` and `monitor.days_since_pipeline_success`: warnings.
  - The grant drift check also runs daily, for schemas, tables and volumes. Reading the catalog's grants needs MANAGE on the catalog (`BROWSE` was tried and is not enough), which is too broad for the principal. So the catalog level stays with the smoke test, which runs as a person.
  - The app's 24-hour stop on Free Edition is expected, so it is not alerted on.
  - The first monitor run failed `monitor.app_withheld_answers_24h` on the faked answer from the D-031 live check, which shows the rule works. That test row was then deleted.
- **12. Python 3.12.** CI, the local `.venv` (3.12.13) and ruff's target moved from 3.10, which is past end of life. 13 `timezone.utc` became `datetime.UTC`. The Databricks runtimes (serverless environment 4, Apps) are 3.11 or newer.
- **13 and 14. The app can no longer read the event log, and logging no longer slows it.** The app writes each event as a JSON file to the volume `ops.app_event_files`, on a background thread.
  - Its MODIFY and SELECT on `ops.app_events` were revoked.
  - **Correction, found after deploying:** the plan was WRITE VOLUME only, so the app could not read the files either. But Unity Catalog needs READ VOLUME to write a file. The deployed app logged "does not have READ VOLUME", and a throwaway test principal confirmed it, with and without overwrite. Together with D-026 (INSERT needs SELECT), Unity Catalog offers no write-only path.
  - The owner chose to grant READ VOLUME, over encrypting the event files. The app can now read only the files still waiting in the inbox: at most about two days of redacted events, against the whole 90-day table before. Genie SQL that reads files (`read_files`) is withheld by the guard, and `monitor.app_withheld_answers_24h` alerts on it.
  - Encrypting each event with a public key, with the private key in a secret only the pipeline can read, remains the way to make the inbox unreadable to the app, if that is ever needed.
  - One question asked on the deployed app before the fix was not logged.
  - The `load_events` task copies the files into the table (`COPY INTO`, idempotent) and deletes the folders of days that are over.
  - Trade-off: events reach `ops.app_events` the next morning, not at once.
- **15. Identifiers out of git.**
  - The workspace host left `databricks.yml` (the CLI profile supplies it).
  - The docs no longer carry the workspace or app URL, the profile name, or the job, space and warehouse IDs. They name the command that prints each value, and the values sit in the gitignored `docs/local_facts.md`.
  - Earlier commits still contain them. Rewriting published history was judged worse than the exposure, since none of them is a credential and sign-in is required.
  - The bundle's permissions name the `admins` group instead of a user, for the same reason.
- **Vulnerable dependencies (found by CI, 2026-12-02).** The first `pip-audit` run (added in D-031) failed both commits, correctly. It found:
  - Streamlit 1.50.0: 2 advisories, an SSRF on Windows hosts and a weak hash that needs local access
  - Pillow 11.3.0, pulled in by Streamlit: 59 advisories
  - sqlfluff 3.5.0, CI only: 2 advisories, which matter only when linting untrusted SQL

  None was exploitable as deployed: the app runs on Linux and takes no image uploads, and CI lints only the repo's own SQL. All three were upgraded anyway to the newest releases at least two weeks old: Streamlit 1.67.0, Pillow 13.0.0 (pinned in `app/requirements.txt`) and sqlfluff 4.5.0. sqlfluff 4 found one missing subquery alias in `manual_checks.sql`. After the upgrade, `pip-audit` reports no known vulnerabilities, 319 unit tests and 5 of 5 live app tests pass, and the smoke test passes on the redeployed app.

## D-033: Race and ethnicity by grade (2026-12-03)
The owner asked the app "what percentage of Fairfax County elementary students are Asian?". Genie answered for all grades and said so, because only the all-grades race counts (grade 99) had been pulled. The owner chose to add race by grade, the larger of the two options offered.
- **Pull.** `enrollment_race` now requests every grade, like `enrollment`: 19 requests a year instead of 1. Race data grew from 173,805 to 1,122,119 rows (174 MB), and raw data from 323,523 to 1,271,837 rows. The same 10 files were rewritten, and the load ledger reloaded them as revised files (D-029).
- **Silver** needed no change: it was built with a grade column for this. Two silver rules assumed one row per school and year, and failed by about 100,000 on the first load:
  - `silver.races_sum_to_total` now compares within each grade
  - `silver.race_total_matches_grade_total` now uses the all-grades row
  - new rule `silver.race_grade_totals_match_grades` compares each grade's race total with that grade's enrollment from the grade endpoint

  The data itself matched exactly: 0 of 106,548 school-grades differ, and 0 of 19,518 school-years.
- **Gold: new table `gold.division_year_grade_demographics`** (146,269 rows: a division, grade, race group and year).
  - `grade_band` groups grades into Pre-K, Elementary (K-5), Middle (6-8), High (9-12) and Other. A band is a grade range, not the students of schools called elementary.
  - `pct_of_grade_enrollment` is a share within one grade.
  - Rules: comments, primary key, race rows add up to `division_year_grade`, and each race group summed over grades equals `division_year_demographics`. Both sums matched exactly, so both rules fail above 0.
  - The rule count went from 48 to 53: 5 bronze, 25 silver, 23 gold.
  - `.sqlfluff` raised its file-size limit, because the comments file passed 20 KB and was being skipped silently.
- **Genie:**
  - The space gained the table (7 tables).
  - Two instruction lines: where race by grade lives and its bands, and how to compute a share over a band ("filter the numerator by race, never the denominator").
  - One example, "What percent of Stafford County's elementary students were Hispanic in 2022-23?". Stafford is not in the benchmark, and the leak check passes.
- **Tuning, on the dev split only** (`docs/eval/changelog.md`):
  - The first version (three instruction lines and a "latest year" example) dropped dev from 28 to 26.
  - Isolation runs showed the drop came from the change, not noise. With yesterday's space redeployed, q010 passed 2 of 2; with the new one it failed 3 of 3.
  - A fixed-year example fixed q010.
  - One instruction line was too little: Loudoun came back as 100% Black (race filtered in the denominator), and Richmond City got a needless "City or County?".
  - The example that computed a share over all rows was copied with a race filter added, which gave the same 100%.
  - The final version (two lines, and an example of one group's share) answered 8 of 8 race-by-grade spot checks correctly. q010 passed 3 of 3 spot checks.
- **Result.**
  - Final dev run: **27 of 32 (84.4%)**. The failures are the 4 known layout ones and q010, which is borderline (3 of 4 across its runs today).
  - Same-day baseline with yesterday's space: 26 of 32, with 2 Genie platform errors.
  - So the new table costs nothing measurable on the existing questions, and race-by-grade questions now work.
  - The held-out test split was **not** rerun. The published 17 of 19 (89.5%) describes the space as it was on 2026-12-02 (six tables).
  - Fairfax County elementary (K-5), 2024-25: 12,971 Asian students of 75,312, which is 17.22% (all grades: 18.48%).

## D-034: Outside review, batch A: claims made to match the controls (2026-12-03)
An outside review rated the project about 8/10 as a portfolio piece, and found that several security and evaluation claims were stronger than the code. Six findings were reproduced before fixing:
- the SQL check accepted `other_catalog.private.customer_records`, and ``csv.`/Volumes/...` ``
- redaction missed `2025550123` and `+442079460958`
- the markdown cleaner passed `![a [b] c](//attacker.example/pixel)`
- the scorer passed an invented refusal ("The average class size is 25 students.") and an invented clarification

The owner chose to fix the claims first (batch A). The structural items are batch B, listed in the handoff.
- **Genie's SQL: allow-list, not block-list.** `guard.query_problem` reads every table after FROM and JOIN, including comma lists, subqueries and WITH names, and FROM inside EXTRACT, TRIM and similar is not mistaken for a table. Rows are shown only when every table is one of the seven Genie tables (`config.GENIE_TABLES`, kept equal to `genie/space.json` by a test). Table functions, file paths and other catalogs are withheld, with the reason logged.
  - 0 of 224 distinct queries Genie has written are withheld; 21 attack cases are, including both of the review's bypasses.
  - What this is not: Genie has already run the query when the app sees it. The check decides what is shown; the app's grants decide what can run. The docs now say so.
- **Text is shown as plain text.** The regex sanitiser was dropped. Genie's text and the question are shown with `st.text`, which renders no Markdown or HTML; only bold markers are removed first. Button labels always render Markdown, images included, so Genie's suggestion labels are escaped character by character.
- **Redaction before Genie.** The question is redacted as soon as it is submitted, so Genie, the answer cache, the page history and the log only receive the redacted text. A live check read the message back from Genie's API: it held `[phone]`.
  - New patterns: phone numbers without separators, international numbers, 9-digit ID numbers, street addresses. Names are still not caught.
  - A notice by the question box asks people not to type personal details, and says that Genie keeps its own conversation history.
  - 0 of 59 real questions (benchmark, examples, everything asked in the app) are changed by redaction.
- **Scorer.**
  - A decline or clarification fails if its text states numbers other than years and school-year labels.
  - Top-n rankings (gold SQL ending in ORDER BY ... LIMIT n with n of 2 or more: g02, g03, g04) must come in the gold order.
  - `eval/rescore_runs.py` re-scored all 371 stored answers. One changed: run 1, q005, pass to fail (the right names in the wrong order). The final run (dev 28 of 32, test 17 of 19) did not change.
- **Reporting.** The evaluation report and README now say which space and date each figure belongs to, and report test results by question group: 10 of 11 groups, 62% to 98%. The 19 test questions are phrasings of 11 underlying questions. "Conservative lower bound" was removed: the scorer was shown to pass wrong answers as well as fail right ones.
- **Narrower claims.**
  - The grant drift check says what it does not inspect: other catalogs, bronze and silver tables, ops_backup, functions, workspace permissions, group membership.
  - Retention says what it depends on: the daily job, and VACUUM for the physical files.
  - Genie's own conversation history is named as not yet expired by this project.
- **Leftover feasibility app** pinned to the same safe versions (Streamlit 1.67.0, Pillow 13.0.0) and added to CI's pip-audit.
- **Licence:** MIT for the code (`LICENSE`, owner's choice), stated separately from the data's ODC-By credit.
- **Not done in batch A:** the batch B items in the handoff.

## D-035: Outside review, batch B: structural fixes (2026-12-03)
The structural half of the outside review (D-034), handoff items 16 to 21. Each was tested live as well as in unit tests.
- **16. Gold is checked before it goes live.** `gold` now builds into the staging schema `gold_next` (`run_sql.stage_gold`), and `check_gold` runs all 23 rules there (`run_dq --gold-schema gold_next`). Only then does the new `publish_gold` task copy each table into `gold` with `CREATE OR REPLACE ... DEEP CLONE`.
  - An experiment came first. DEEP CLONE copies a table's keys (pointing at the source) and keeps the target's grants. So publish drops the copied constraints and re-adds the project's own, and it checks the row counts match.
  - The first staged run: 23 of 23 rules on `gold_next`, 200,270 rows published, `pk_`/`fk_` keys all pointing at `gold`, and the grants intact.
  - The previous gold is restorable with Delta time travel.
  - Not atomic across tables: the copy takes seconds, table by table.
- **17. Event files are sealed.** The app encrypts each event before writing it (`app/sealed.py`): AES-256-GCM with a fresh key, wrapped with RSA-OAEP for a public key committed as `app/event_public_key.pem`.
  - The private key exists only in the Databricks secret `education-data-explorer/event-private-key`. Its ACL: READ for the pipeline service principal, MANAGE for the owner, nothing for the app.
  - So the READ VOLUME the app needs (D-032) only ever shows it ciphertext. Without the public key, the app writes nothing rather than writing in clear.
  - The loader opens each file, inserts with a NOT IN guard on event_id (idempotent), and deletes exactly the files it loaded. A file still unloaded after 2 days fails the task.
  - Live: 18 files read (sealed, plus plain ones from earlier that day), 9 new rows (the rest already loaded), 0 unreadable, 0 left.
  - `cryptography` is pinned at 50.0.2; 51.0.0 was a day old.
  - Rotation: `scripts/rotate_event_key.py`.
- **18. Narrower reads, expiring conversations.**
  - The app's SELECT is granted per table: the seven Genie tables and `dataset_info`. The schema-wide grant is revoked, so a new gold table is not readable until granted.
  - The drift check now inspects every table in all six project schemas (64 objects, against 19 before). Its grant collection is shared with the smoke test.
  - The app deletes its own Genie conversations older than 90 days, at start and every 12 hours, matching the event log.
- **19. Retention and backups.** Retention runs even if event loading failed (`run_if: ALL_DONE`). `monitor.days_since_backup` now judges each backed-up table's newest snapshot; a missing table counts as 9999 days. Before, any one fresh snapshot could hide a stale one.
- **20. Loading gaps closed.**
  - The ledger treats a matching checksum with lost bronze rows as revised.
  - A revised file is staged, its row count checked, and swapped in with one `INSERT ... REPLACE WHERE` (no delete-then-reload window), matched on the configured raw root (no fixed `/urban/`).
  - Silver checks an ID's digits and length before padding it, because `lpad` cuts long strings. A 13-digit ID is now quarantined; this was tested on the real silver SQL.
  - Raw files and the manifest are written to a temporary file, verified, then renamed.
  - An empty refresh of a file that exists fails instead of silently keeping the old data.
  - Redirects are followed only on the same https site, at most 3. Pagination refuses cycles, more than 1,000 pages, and responses over 50 MB.
  - Every result chunk is read, and a truncated result raises.
  - Every statement has a 30-minute deadline, after which it is cancelled.
  - Genie results flag truncation, and the app says so.
  - The silver integration test uses unique schemas and drops only what it created.
- **21. Stronger evidence.**
  - Each evaluation run writes a full artifact (every reply with all rows, plus the deployed space as the API returns it) to `ops.eval_artifacts`. Its SHA-256 and the space's SHA-256 are recorded on every row (three new columns). Text is no longer cut at 2,000 characters.
  - A two-question check confirmed both checksums match.
  - The smoke test requires a complete run (bronze, silver, gold and publish succeeded, with every layer's full rule count) and a heartbeat (each daily task within 26 hours).
  - Genie is still smoke-tested as the maintainer: there is no way to sign in as the app's identity from a laptop. The daily monitor's failed-answer rule covers the app's identity.
- **Still not covered:** nothing outside Databricks watches the daily job (the heartbeat is checked by the smoke test, which a person runs). Publishing is per table, not one transaction. Batch C (demo, offline exploration, fresh benchmark) is open.

## D-036: Outside review, batch C: demo, screenshots, fresh benchmark (2026-12-03)
The portfolio half of the outside review (handoff item 22).
- **Demo mode.** `DEMO_MODE=1 streamlit run app/app.py` runs the real app with no Databricks account. Answers are replayed from `app/demo_answers.json` (`app/demo.py`).
  - Recording: `scripts/record_demo.py` asks the live Genie space. Each recorded answer was checked against the gold tables with independent SQL before it was saved.
  - In demo mode nothing is sent or logged, the shared cache is off, and Genie's follow-up suggestions are not replayed.
  - `?q=` in the URL asks a recorded question at once, for screenshots and links.
  - `tests/test_demo.py` drives the page offline, so it runs in CI.
- **What recording the demo found:**
  - Genie answered "How did statewide kindergarten enrollment change from 2015-16 to 2024-25?" with a **reversed trend** in 2 of 4 tries. It used MIN and MAX as the start and end values: +7.86% instead of −7.29%. The demo uses a by-year question instead.
  - Asked about Norfolk "from 2016-17 to 2023-24", Genie once used 2024-25 as the end year.
  - A Genie follow-up suggestion invented a "Virginia Beach County" division. Suggestions are unverified model output.
  - **The app's bar chart plotted the wrong number:** for "which divisions gained the most" it drew each division's 2015-16 enrollment (the first numeric column), sorted alphabetically. Bar charts now show the measure the answer is about (a change, percent, share or rate column, else the last number), horizontally, in the result's own order. This fix is live in the app.
  - The example buttons now disappear as soon as a question is asked.
- **Screenshots** for the README: `scripts/take_screenshots.py` (Playwright with the installed Chrome; not a project dependency) captures the demo app once each answer is drawn.
- **Video:** `docs/demo_video_script.md` is a shot-by-shot script for a 2.5-minute recording. The owner records it.
- **Fresh held-out benchmark** (`eval/questions_v2.csv`): 24 questions in 12 groups, written for the seven-table space.
  - Each gold query was run and checked before any question was asked. The owner approved the set, and it was asked **once** (`--final`).
  - Coverage: race by grade, changes between two years, a school count, an ordered top-3 ranking, a grade-band trend, the pre-K share, openings, the ambiguous "Franklin", and two declines.
  - The leak check now guards both benchmark files, and tests keep the two sets and the demo disjoint.
- **Result: 21 of 24 (87.5%, 95% interval 69% to 96%); 10 of 12 groups in every phrasing (55% to 95%).**
  - All three failures are wrong answers, not layout: q105 and q106 used 2024-25 for "to 2023-24", and q108 reversed a decline with MIN/MAX.
  - Every race-by-grade, ranking, trend, count, clarification and decline question passed.
  - This is the current release's held-out figure. The 17 of 19 from 2026-12-02 stays as the six-table space's figure, and its questions remain a regression set.
- **Next (not done):** both failure modes call for an instruction: read each year's value from its own row, and never replace a named year with the latest one. Tune and measure it on the dev split. `questions_v2.csv` has now been used, so any later run on it is a seen number.

## D-037: "Change between two years" fixed (handoff item 23, 2026-12-03)
The fresh benchmark (D-036) failed only on "change between two years" questions. Genie made two mistakes: it used the latest year instead of the one named, and it took MIN and MAX of the two values as the start and end, which turns a fall into a rise. The fix was tuned on new dev questions only, never on a test set.
- **Tuning set** `eval/questions_change_dev.csv`: 12 questions in 6 groups, split dev.
  - The divisions and years appear in no benchmark, example or demo question.
  - Four groups fall and two rise; four end on a year that is not the latest.
  - The leak check guards this file too.
- **Baseline**, two runs: 5 and 6 of 12. Classified by signed value: **6 of 24 answers were wrong** (4 with the sign reversed, 2 with the end year swapped). The rest of the failures were the right values in another layout (each year listed).
- **What was tried, in order:**
  1. **A broad line ("use exactly those two years") plus an example** (Fauquier County, 2016-17 to 2020-21, a fall, with each year's value read from its own row): 10 and 10 of 12, 1 wrong in 24. But the original dev questions q010 and q011 failed 4 of 4. "Exactly those two years" also caught "compare … from 2019 to the latest year", which wants every year.
  2. **The line narrowed** to "how much something changed between two named school years", adding that "show or compare from one year to another" means every year: q011 3 of 3; tuning set 11 of 12, 0 wrong. q010 still 0 of 3.
  3. **Without the example:** 0 wrong, but mostly year-by-year layouts; q010 1 of 3. Genie answered "growing the fastest" with the latest one-year change.
  4. **Final:** the narrowed line, the example, and six words added to the existing growth rule ("not the latest one-year change").
- **Result of the final space:**
  - Tuning set 10 and 12 of 12, **1 wrong in 24** (Newport News, end year swapped once), against 6 in 24 before.
  - Original dev split 27 of 32: the same as before this change, with the 4 known layout failures and q010 (borderline, 2 of 3 in spot checks).
  - The demo's kindergarten question correct 3 of 3 (it was reversed 2 of 4 times).
  - A **seen** re-check of the fresh benchmark's change questions, labelled as such because that set was already used: 4 of 4, against 1 of 4 when it was asked as a held-out set.
- The published held-out figures stay as measured: 21 of 24 for the seven-table space before this fix, and 17 of 19 for the six-table space. A new held-out figure would need a new, unused question set.

## D-038: Regression baseline, targets, postmortems, tracing (off on Free Edition) and cost (2026-12-04)
From a review of LLMOps practices: the quick wins first.
- **Regression baseline** (`eval/baseline.json`, `eval/check_regression.py`). A run fails when accuracy falls below a floor, when a must-pass question fails, or when Genie's own platform errors hit more than 2 questions. Platform errors are reported apart, because a flaky service is not a worse space.
  - **Original dev split:** floor 25 of 32, against a baseline of 27. Today's runs scored 24 to 27, and the 24 came from a version that was rolled back. 18 must-pass questions never failed in 13 full runs.
  - **Change set:** floor 9 of 12, and no must-pass questions yet: only two runs exist on the final version.
  - Replayed on stored runs, it flags both regressions seen on 2026-12-03 (24 of 32, and 5 of 12) and passes the current version.
  - Held-out questions are never in the baseline (a test checks this).
- **Targets** (`docs/targets.md`): goals for answer quality, speed, data and operations, each with its current measurement and source. Labelled as targets, not results. There is no availability target, because Free Edition stops the app daily.
- **Postmortems** (`docs/postmortems/`): a blameless template and two real incidents.
  - The app silently stopped logging questions (WRITE VOLUME alone cannot write a file). Its one open follow-up is an alert when the app is used but no events arrive.
  - Genie reported falls as rises (D-037).
- **README:** a "Known limits and deliberate choices" section:
  - Free Edition is a learning platform, so this shows production practices, not a production service
  - no fine-tuning, and why
  - custom rules rather than Lakeflow expectations, and why
  - no production target
  - accuracy is a range
  - the known gaps
- **Tracing** (added the same day). One MLflow trace per question (`app/tracing.py`), in the experiment `/Shared/enrollment-explorer-traces`: a root span `answer_question` (redacted question in; outcome, cached or not, row count, error out) and a child span `genie` (Genie's SQL, row count, latency, truncation, error).
  - **Why MLflow:** it runs on Free Edition (probed: a trace was written, read back and deleted), and it is Databricks' own tool. The app pins `mlflow-skinny`, not the slimmer `mlflow-tracing`: the Apps image already ships `mlflow-skinny` 2.16.2, and `mlflow-tracing` installed beside it wrote a second version into the same `mlflow` folder, so the first live question logged "tracing off: ImportError" (the answer itself was fine). Pinning `mlflow-skinny==3.18.0` makes pip replace the old one. The "tracing off" log line now lists the MLflow packages installed.
  - **What a trace never holds:** result rows. The SQL and counts are enough to see what went wrong.
  - **It cannot break an answer:** every MLflow call is wrapped, so a tracing failure is logged and the answer goes on. Off in demo mode and in tests.
  - **Retention:** the daily `retention` task deletes traces older than 90 days through the REST endpoint `traces/delete-traces`, in batches. Test runs (`schema_prefix`) leave the shared experiment alone.
  - **Access:** `scripts/setup_tracing.py` gives the app CAN_EDIT and the pipeline principal CAN_MANAGE.
  - **Result: switched off in the app on Free Edition.** With the packages fixed, the second live question created a trace, but its contents never arrived: MLflow uploads them to cloud storage (`*.storage.cloud.databricks.com`), and the app's network refuses that connection. The app reaches only the workspace itself. From a laptop the same upload works.
    - **Options considered:** Unity Catalog trace tables (MLflow writes spans through the workspace) would need the app to write to tables, which it deliberately cannot do today (it only drops sealed files into a volume, D-035). Removing the code would lose a working, tested design.
    - **Chosen (Himani):** keep the code and its tests, set `TRACE_EXPERIMENT` empty in `app.yaml`, and remove the MLflow pin from the app, so the image's own packages are left alone. Turning it on elsewhere is one setting, one requirement line and `setup_tracing.py`.
    - **What covers the gap:** `ops.app_events` already records each question's outcome, Genie's SQL, the row count and the latency. Traces would have added the per-step timing.
    - The two stub traces from the live tests were deleted. The retention task's trace expiry stays, and costs nothing while the experiment is empty.
- **Cost** (`scripts/cost_report.py`). Genie cost per day and per answer at list price, from `system.billing.usage`, `system.billing.list_prices` and `system.query.history`. 2026-12-03: 439 answers, $3.49, about $0.008 each. The warehouse share is split by statement time, so it is an estimate: an idle warehouse also bills, and the pipeline shares it.

## D-039: Monthly Urban source check and thumbs-down review (2026-12-04)
The rest of the LLMOps quick wins: noticing when the source moves on, and learning from bad answers.
- **Source check** (`source` task in `ops-maintenance`). On the 1st of each month: one request to Urban's summaries endpoint (Virginia's enrollment total per year) and one read of `gold.state_year_enrollment`.
  - It fails, and so emails, when Urban has a year we have not loaded, has changed a year we have, or no longer has one. The message says what to run.
  - Years before 2015 are ignored, because the project starts there on purpose.
  - On 2026-12-04 all 10 years matched Urban exactly.
  - **Why monthly, not daily:** Urban publishes a year about once a year. A daily check would email every day until someone acts. On other days the task only records "not due", so the heartbeat still sees it run.
  - Uses the pull script's own fetch (retries, same-site redirects only, a size limit), so `requests` was added to the job's environment.
- **Thumbs-down review** (`scripts/feedback_review.py`). Monthly, by hand: every answer rated down, joined to the SQL Genie wrote, merged by question and ranked by how often it was rated down.
  - Written to `eval/candidates/` (gitignored), because the questions are what people typed.
  - A candidate becomes a benchmark question only after it is rewritten, has hand-written gold SQL, and goes into a **dev** split. Never into a held-out set: it has been seen.
  - 2026-12-04: 8 ratings in 31 days, none down.
- **Not done:** an alert when the app is used but no events arrive (the open follow-up from the event-loss postmortem). It would need the pipeline principal to read `system.query.history`, a wider grant than it has, so it stays open.

## D-040: v2 Phase 0 results and what they change (2026-12-11)
v2's plan ([`build_plan_v2.md`](build_plan_v2.md)) was approved on 2026-12-11. Phase 0 checked every source; the evidence is in [`feasibility_v2.md`](feasibility_v2.md).
- **Zillow approved by Himani**, on Zillow's statement that its research data is "free for public use … proper and clear attribution of all data to Zillow is required". Credit: "Home values: Zillow Home Value Index (ZHVI), Zillow Research." The file is **downloaded by hand**, never by script, because Zillow blocks automated reads.
- **Census key** in the secret `education-data-explorer/census-api-key`, readable by the pipeline principal through its existing READ on the scope. Never on disk.
- **Pulls run inside Databricks** for Urban, the Census API, Census files and HRSA (all reachable from serverless; EDGE was too, before it was dropped).
- **MEPS ends 2022-23**, so the late period has MEPS for 3 of 5 school years. Gold records the years each average covers, and the findings say so. The early period is complete.
- **EDGE is replaced by tract poverty** (Himani, 2026-12-11). EDGE ended in 2021-22 (2 of the late period's 5 years) and used a different ACS window each year. Instead, each school gets the ACS 5-year poverty rate of its census tract in each period. The tract comes from Urban's NHGIS endpoints (2010 boundaries for the early period, 2020 for the late one), and the Census geocoder covers schools new in 2024-25. Poverty then has three measures with separate roles: MEPS at school level (main), SAIPE for district trends over the whole decade, and tract poverty for the school's neighborhood in both periods. State-defined counts (VA, MD, DC) were considered and left out: their definitions differ between states and over time.
- **ZIP crosswalk from HRSA** (UDS Mapper shut down in 2024). 99.5% of school ZIPs equal their ZIP area, so the crosswalk is a fallback for about 0.5% of schools.
- **The 2020 ZIP-area redraw is large** (by land, 463 of 1,442 ZIP areas kept 95% or more). Early-against-late change needs a population-weighted conversion; the options are in `feasibility_v2.md` and are decided in Phase 3.
- **"Most residents" needs 2020 population,** which the 2020 ZIP-to-county file lacks. States come from the 2020 census API; counties (the DMV tag) from 2020 blocks.
- **Map:** the app sends no content security policy, so tiles can load. The fallback, if they don't in Phase 6, is outlines from Census boundary files with no tiles.
- **Genie** allows 50 tables per space; v2 needs about 10.

## D-041: v2 Phase 1: three states through the pipeline (2026-12-11)
Virginia, Maryland and DC, 2015-2024, built with the existing pipeline. Details and numbers: the v2 section of [`data_dictionary.md`](data_dictionary.md).
- **Separate `v2_` schemas** (Himani's choice). v2 is built into `v2_bronze`, `v2_silver`, `v2_gold_next`, `v2_gold` and `v2_ops` (raw files in the volume `v2_bronze.raw`) from the laptop with `--schema-prefix v2_`, as test runs are. The live v1 app, Genie space and deployed job are untouched, and the bundle is not redeployed from v2 branches until the Phase 6 switch-over. Laptop runs pass `--manifest` with the local copy, because the steps read it from a path that exists only inside Databricks. Schemas: `sql/governance/v2_schemas.sql`.
- **"Division" becomes "district"**, a mechanical rename of every identifier in gold, silver, Genie, the app's allow-list, grants, the benchmark and tests (table of names in the data dictionary). Stored evaluation runs and past docs keep the old names. Comments keep "school division" as Virginia's word. The County/City/Town column read from names is `jurisdiction_type`; `district_type` (Regular or Charter) is new.
- **District rule:** regular (type 1) or charter (type 7) in any year; `district_type` from the latest such year. DC listed new charter schools as regular districts in the year before they opened, so a year-by-year or any-year type would be wrong. Tested live (`tests/integration/test_silver_rules.py`).
- **Total enrollment = every grade except adult education** (Himani's choice). DC's Urban total leaves out adult education and ungraded students in 2015-16 and includes them later, and DC's race data never includes adult learners. Silver sums each school's grades without adult education when it has grade detail, else keeps Urban's total, which stays in `reported_total_enrollment`. Virginia and Maryland are unchanged school by school; Virginia's statewide totals equal v1's. Rejected: Urban's totals as reported (a false DC jump in 2016) and including adult education everywhere (not CCD's definition, and DC 2015 lacks it).
- **Rules per state.** The district-to-state gap joins on state, with limits per state set at about twice the observed maximum (VA 0.05%, MD 0.10%, DC 0.40%; observed 0.024%, 0.046%, 0.182%). Gold checks every state and year (`run_dq.py --states`, also passed by the job's gold check). Silver's grade and race rules compare with the new totals. The old gap join, by year only, would have compared each state's total with every state's districts.
- **Known DC source quirks are counted, not hidden:** 8 school-years (3 district-years in gold) in 2019-20 where race groups exceed the total by 1-2 students ("grade not specified"), and The Next Step PCS 2015-16 (4 race groups empty instead of 0). Rules fail on any new case. The large-swing warning counts regular districts only (DC charters had 105).
- **Checks:** Virginia's 40 raw files are byte-identical to v1's. All 33 distinct benchmark gold queries give identical answers (old SQL on v1 `gold`, renamed SQL on `v2_gold` limited to Virginia). Maryland is within 28 students of MSDE every year; DCPS within 6 of OSSE's 2024-25 count with adult learners added back; DC charters about 0.7% below the Charter Board's count without adult learners. 413 unit tests and 13 live silver tests pass (new: the DC charter district case and a school with adult education).
- **Left for later phases:** Virginia benchmark questions that do not name the state become ambiguous with three states (Phase 5). The Genie space title, the app text and the monthly Urban source check (Virginia only) change at the switch-over (Phase 6).

## D-042: v2 Phase 2: school measures (2026-12-11)
Teachers, students per teacher and two poverty measures, for Virginia, Maryland and DC. Details and numbers: the "v2 school measures" section of [`data_dictionary.md`](data_dictionary.md). Himani approved the work list and the five choices below.
- **Reverses part of D-013.** Silver brings back the directory fields it dropped: teacher FTE (schools and districts), the lunch counts and lunch program, ZIP, latitude and longitude. Salaries, other staff, finance and scores stay out.
- **Two new Urban pulls:** MEPS (school poverty, 2015-2022, where 2022 = 2022-23) and SAIPE (district child poverty, 2015-2024). They are not CCD, so their raw files go in `meps/schools/` and `saipe/districts/`; the pull skips years a source does not have instead of writing empty pulls. New bronze tables `bronze.meps` and `bronze.saipe`; the job's default dataset list includes them (deployed at the switch-over).
- **Students per teacher uses the district file's teacher FTE** (Himani's choice): it counts teachers not assigned to one school and is what NCES uses. Its state sums are within 0.1-0.4% below NCES's published totals (Digest table 208.40) for Virginia, Maryland and DC in 2015 and 2017-2019 (NCES also counts state agencies). The school-level sums stay in silver as a cross-check; no ratio per school is published (Himani's choice).
- **Implausible ratios are kept and flagged** (Himani's choice): `students_per_teacher_suspect` when outside 5-30. 12 known: 11 small DC charter district-years and Radford City 2022. A district with students reporting 0 teachers is read as not reported: 25 DC charter districts in 2016-17 and Charlotte County 2021-22.
- **SAIPE areas are mapped to the districts that serve them.** Virginia has areas without a district of their own: James City County (served by Williamsburg-James City County, whose leaid is Williamsburg City's area), Emporia City (Greensville County) and Fairfax City (Fairfax County). Without the mapping Williamsburg-James City County would show Williamsburg City's 24% instead of about 10%. A district's figure adds its areas' counts and recomputes the percent. Two Department of Defense areas (Dahlgren, Quantico) have no schools in the data. The mapping is `silver.saipe_area_district`; a rule fails on any new unmapped area. Charter districts have no SAIPE (Himani's choice): DC Public Schools' area is all of DC.
- **Units and years:** MEPS arrives as a percent and SAIPE as a fraction; both are stored as percents. SAIPE's year is the calendar year of the estimate, stored against the school year that starts that fall, as Urban does. Urban's SAIPE equals the Census SAIPE API exactly (checked for DC 2015 and 2024, the mapped Virginia areas 2015, and Montgomery and Prince George's 2024). SAIPE counts arrive as "74755.0", so silver converts through a decimal: a direct whole-number conversion gave NULL, which a rule now catches.
- **Two new gold tables** (Himani's choice), so the Phase 1 tables and their benchmark answers are unchanged: `district_year_measures` (one row per district-year of `district_year_enrollment`) and `school_year_measures` (one row per school-year of `school_year_profile`). `school_year_profile` gains `zip`, `latitude` and `longitude` for Phase 3.
- **Lunch counts are "as reported" only:** many states and years report none (Virginia 2020, Maryland 2016, DC after 2015; direct certification only in some years), and CEP schools give every student free meals. Genie may quote one school's number, never use them for trends or comparisons.
- **MEPS coverage:** schools with an estimate hold at least 98.5% of students in every state-year except Virginia 2020-21 (87.7%), the year Virginia reported no free-lunch counts. Genie is told not to use Virginia 2020-21 for statewide MEPS trends.
- **New rules** (silver 25 to 36, gold 23 to 32): balance, keys and ID lengths for MEPS and SAIPE; SAIPE counts present; every SAIPE area has a district; school locations inside the three states (7 known without coordinates, listed the year before opening); measure tables have the rows of the tables they extend; ratios outside 5-30 (12 known); districts without teachers (26 known); SAIPE for every regular district and no charter; MEPS coverage of 98% per state-year up to 2022 (1 known).
- **Scope guard and Genie (repo only, live from the switch-over):** teachers and students per teacher are answerable; class-size questions are answered at once and pointed to students per teacher; salaries and staff other than teachers are still declined. The Genie space and the app's allow-list include the two new tables, and the grants file grants them; none of this is applied to the live v1 space, app or grants before Phase 6.

## D-043: v2 Phase 3: the neighborhood layer, raw to silver (2026-12-11)
ACS by ZIP area and tract, Zillow home values, the HRSA ZIP crosswalk and the school tracts, for all of DC, MD and VA, in both periods. Steps 1-3 of Phase 3 (raw, bronze, silver); gold follows.
- **One raw folder per source**, beside `urban/`, each with its own `manifest.json`: `census/` (`scripts/pull_census.py`, plus `scripts/pull_geocode.py`), `hrsa/` (`scripts/pull_hrsa.py`) and `zillow/` (downloaded by hand, recorded with `scripts/register_download.py`). The school tracts are Urban data in `urban/nhgis/`. `--sources` on `run_step.py` and `run_dq.py` picks which sources bronze loads (default `urban`, so the live v1 job is unchanged); their SQL is in `sql/bronze/<source>/`, and their ledger keys start with the source. Census columns with spaces keep their names through Delta column mapping.
- **2010-to-2020 ZIP areas: option (a), census blocks weighted by 2020 population** (Himani, 2026-12-11). The Census relationship file between the two sets of ZIP areas has land area only. Instead, each 2020 block's 2020 population is split over the 2010 blocks it overlaps by land area; each piece belongs to its 2010 block's ZIP area (2010 census API) and its 2020 block's ZIP area (2020 ZCTA-to-block file). `silver.zcta_crosswalk_2010_2020` holds 5,515 pairs with two shares: `share_of_2010` converts counts, `share_of_2020` weights medians and rates. The ZIP-area-to-county and ZIP-area relationship files planned in Phase 0 are not needed. Limits: ZIP areas that cross into a neighbor state are converted from their DC, MD and VA part; 15 residents fall outside the pieces (8 in 2010 blocks in neighbor states, 7 in 2020 blocks with no ZIP area).
- **"Most residents" decides a ZIP area's state and county.** `silver.zcta_2020_geography` has the 1,442 2020 ZIP areas with a block in DC, MD or VA: 1,437 have most residents in the three states (DC 57, MD 477, VA 903); 5 belong to WV, NC or TN and are out of the study. The state uses the ZIP area's parts in every neighbor state; the county uses 2020 blocks. 446 of the 1,437 are `boundary_changed`: under 95% of their residents were in the 2010 ZIP area with the same code (991 at 95% or more, 327 at 75-95%, 50 at 50-75%, 69 under 50%).
- **Dollars in 2024 terms with R-CPI-U-RS**, as the Census Bureau advises: 2015-2019 values x 462.511 / 375.813 = 1.2307. BLS renamed the series (Retroactive Series) and corrected it on 2026-04-03; its 2019 average (375.81) differs from the older table (376.5). BLS refuses scripted downloads, so the two annual averages are kept in `silver.cpi_u_rs` with the source file named. Original values stay beside the `_2024_dollars` ones.
- **Census missing codes become NULL with a note.** Medians carry `_note`: `not_computed` (-666666666), `top_coded` (250001 income, 3501 rent, 2000001 home value), `bottom_coded` (2499, 99, 9999), `moe_open_interval` (-333333333), `moe_not_computed` (-222222222). A count's margin of -555555555 (fixed by the population controls) becomes 0.
- **Zillow: the 12-of-60-months rule** (Himani, 2026-12-11). A period's average uses the months that have a value: `complete` (60), `partial` (12-59, average kept and flagged), `too_few` (1-11, no average), `none`. DC 22 ZIPs complete in both periods; MD 426 ZIPs (384 complete early); VA 794 (668 complete early). Values are nominal. The month columns are read by name pattern, so a newer download needs no SQL change.
- **School tracts** come from Urban's geocoded block group, not its reported county (they differ for a few schools). A school may sit in another state's tract. Bedford city's 2010 tracts are renamed to Bedford County (51019), as ACS 2015-2019 names them. Every school in 2015-2023 has an Urban tract; the 22 schools new in 2024-25 (DC 2, MD 6, VA 14) were placed by the Census geocoder, all in a tract. Every school's tract has an ACS estimate for its period.
- **HRSA's spreadsheet repeats 3 rows exactly** (ZIPs 42223, 57638, 65761, none in our states); silver quarantines them as duplicates, and the quarantine rule counts them as known.
- **New rules** (bronze 9 to 20 with `--sources` for all four, silver 36 to 95): balance, keys and ID lengths for 13 new silver tables and 2 built from them; block tables add up to each state's official 2010 and 2020 population (exact); crosswalk shares add up to 1; the crosswalk keeps every resident but the known 15; every school tract has ACS; every Zillow value is readable.

## D-044: v2 Phase 3: the neighborhood layer in gold (2026-12-12)
Step 4 of Phase 3: three gold tables built from the silver of D-043, with their rules. Himani approved the three choices marked "approved" on 2026-12-12, with the phase.
- **`gold.dmv_jurisdiction`** (23 rows): the jurisdictions of the build plan with their county FIPS codes and the districts that serve each. The list and each district are fixed in the SQL, except DC, which takes every DC school district (DC Public Schools and 82 charter districts). Fairfax City has no district of its own and is served by Fairfax County Public Schools, as in SAIPE (D-042). Names come from the Census tract names, so they match `area_profile.county_name`.
- **`gold.school_neighborhood_poverty`** (7,830 rows: 3,936 early, 3,894 late): one row per school in `school_year_profile` and period. The tract is the school's tract in its latest school year of the period (2010 tracts early, 2020 tracts late); `tracts_in_period` counts schools that moved or were re-geocoded (221 early, 73 late). Every school-period has a tract. The rate's margin of error uses the Census Bureau's formula for a derived proportion (ACS General Handbook 2018, chapter 8).
- **`gold.area_profile`** (2,874 rows: the 1,437 ZIP areas of D-043 in both periods): state, county, `in_dmv_region` (more than half of the 2020 residents in the 23 jurisdictions: DC 57, MD 270, VA 119 ZIP areas), ACS income, rent, home value, poverty, owners and renters and race shares with margins and reliability, Zillow, schools and their average MEPS and tract poverty, and the boundary flag.
- **2015-2019 converted to 2020 ZIP areas** with the weights of D-043. Counts are spread by `share_of_2010`, times the share of the 2010 ZIP area's residents in DC, MD or VA (3 ZIP areas cross a state line, 4,275 residents); percents are computed from the converted counts. Medians are averages of the 2010 medians weighted by `share_of_2020`. **Approved (Himani, 2026-12-12):** a converted median needs 2010 ZIP areas with a value holding 80% of the residents, and at least 50 converted households in the group it describes (all households, renters, owners). Without the second condition, 46 of the 87 ZIP areas under 100 residents borrowed a neighbor's median; ACS itself publishes a median for only about half of ZIP areas with 25-50 households. Check: for the 965 ZIP areas whose boundary did not change, converted income is within 0.15% of the published value at the median (2.1% at the 99th percentile), poverty within 0.05 points (0.9).
- **Reliability flags (approved by Himani, 2026-12-12):** `reliable`, `use_with_caution`, `unreliable`, `no_estimate`. Dollars by coefficient of variation (MOE / 1.645 / value): under 15%, 15-30% (or no margin published), 30% or more. Percents by margin of error in percentage points: under 5, 5-10, 10 or more. Not the coefficient of variation for percents: with a 30% cut, 62-72% of tract poverty rates would be unreliable, mostly low-poverty tracts (30% of tracts are under 5%), so leaving unreliable values out of correlations would drop affluent areas. Unreliable shares: ZIP-area estimates 8.1% early, 11.4% late; school tracts 7.1% and 12.1%.
- **Schools join ZIP areas through their address ZIP code** (HRSA crosswalk), as the build plan says (ZIP only; approved by Himani, 2026-12-12, with the latest-year tract and the weighting by students). 99.8% of school-years with students match (VA 34 and MD 2 do not). `schools` counts schools with students in any year of the period; `students_per_year` averages the period's years; MEPS and tract poverty averages are weighted by students. MEPS ends in 2022-23, so `meps_last_school_year` shows the late period's coverage.
- **Zillow joins on the ZIP area's code**: every Zillow ZIP with a value in the three states has a ZIP area of the same code. ZIP areas with a value hold 98.0-99.3% of each state's residents in each period.
- **New gold rules** (gold 32 to 47): comments and keys of the three tables; 23 jurisdictions each with a district; one neighborhood row per school-period, each with a tract; two rows per ZIP area; school-years without a ZIP area (fail above 1% in any state); Zillow coverage (fail under 97% of residents in any state-period); values in range; unreliable shares (warn above 15%, fail above 30%); boundary changes equal the 446 known.

## D-045: v2 Phase 4: the analysis plan, and two gold changes it needed (2026-12-12)
- **The pairs are written down before anything is computed**, in `docs/analysis_plan_v2.md`: 10 pairs, 5 scopes (VA, MD, DC, all three, DMV region), 3 periods (early, late, change), inclusion rules, Spearman correlation with bootstrap intervals, fixed words for size, no p-values. Himani's answers (2026-12-12): race and ethnicity are linked to the schools' students only, never to poverty or housing; DC stays a scope even where it has too few ZIP areas; Claude recommends the pairs. Himani approved the plan on 2026-12-12.
- **`gold.area_profile` gains the students' race and ethnicity** (`students_white_pct`, `students_black_pct`, `students_hispanic_pct`, `students_asian_pct`, `students_other_or_multiple_pct`): the CCD all-grades counts of the ZIP area's schools, summed over the period's school years, as a percent of students whose race is reported. Same groups as the ACS (White, Black, Asian not Hispanic). The remaining group is not paired: "some other race" exists only in the ACS, and "two or more races" is reported differently.
- **`meps_students_covered_pct` now counts only the school years MEPS publishes** (up to 2022-23). Over all five years the late period could not pass the 90% condition (MEPS covers 3 of 5 years), which the eligibility scan showed: 0 to 2 ZIP areas per scope. The scan counted eligible ZIP areas only, no correlation.

## D-046: v2 Phase 4: correlations, figures and findings (2026-12-12)
Phase 4 done as the plan of D-045 fixed it; Himani approved it and the merge on 2026-12-12.
- **`analysis/area_correlations.py`** writes `gold.area_correlations`: 150 results (10 pairs x 5 scopes x 3 periods) and 16 boundary checks, Spearman's rho with a 2,000-resample bootstrap interval (seed 20261212). The table sits outside the gold_next and publish flow, so the gold rules and publish leave it alone. Every result has at least 20 ZIP areas (DC 20-22).
- **`analysis/area_plots.py`** draws a scatter plot per pair and two interval charts, each in light and dark (24 PNGs in `docs/images/findings/`), and writes the table of every result into `docs/findings.md`, so no number is copied by hand. matplotlib 3.11.2 is a dev dependency (and numpy 2.5.5 is pinned).
- **Results:**
  - Check pairs are strong within each period: P4 0.71-0.80, P5 0.64-0.77 (except DC early, no clear relationship), P6 0.96-0.99.
  - Zillow home values and income against students in poverty: −0.62 to −0.84 in every scope and period.
  - Renting: 0.33-0.37 in Virginia, 0.54-0.66 in Maryland, DC and the DMV region.
  - Residents' against students' race shares: 0.79-0.93 for all three states; DC 0.66-0.89 with wide intervals.
  - Change is weak throughout, the check pairs included (P4 and P5 0.13-0.21), so `findings.md` warns that weak change results say little.
  - Boundary check: rho moves by 0.04 at most.
- **Noted in the findings, not changed:** the P6 change compares a Census change in 2024 dollars with a Zillow percent change, as the plan fixed, so it is weak by construction; the DMV region's P1 change is +0.17 against −0.11 for the three states.

## D-047: v2 Phase 5: the three-state Genie space and its evaluation (2026-12-12)
Himani approved the benchmark questions on 2026-12-12, before any was asked, and the phase and its merge (with D-048) the same day.
- **A separate build space.** `--schema-prefix v2_` on `scripts/genie_space.py`, `eval/run_eval.py`, `eval/validate_questions.py` and `eval/rescore_runs.py`: the space "Virginia School Enrollment Explorer (v2 build)" reads `workspace.v2_gold`; runs go to `v2_ops.genie_eval_runs` and the volume `v2_ops.eval_artifacts`. The live space, its ID in the bundle overrides, and the app are not touched; the title and app identity change in Phase 6.
- **Benchmarks:** `eval/questions_dmv.csv` (96 questions, 48 groups, 42 held out) and the Virginia sets adapted to three states (`questions_va.csv`, `questions_change_dev_va.csv`; same IDs; filtered to Virginia; students per teacher and Maryland enrollment are answers now). The v1 files are unchanged.
- **The space:** 12 tables (the three neighborhood tables added; `area_correlations` left out because Genie declines correlation questions); instructions for ZIP areas, periods, the DMV region, margins of error, ACS against Zillow dollars, the schools of a ZIP area, tract poverty, apostrophes in SQL names, statewide school and kindergarten counts; a "Questions to decline" section (rating places, ranking places by race, causes, correlations); 22 examples, all run on `v2_gold`, none repeating a benchmark question or gold SQL. The app allow-list, `grants.sql` and `check_grants.py` list the three tables (repo only, applied at the switch-over, as for D-042).
- **Results** (details in `docs/eval/changelog.md`): dev 48 of 54 at the start, then 52, 54 and 53 after two changes; Virginia dev 29 of 32 twice; Virginia change 10 and 11 of 12. Test, asked once: **three-state 38 of 42 (90.5%)**, Virginia 16 of 19 (84.2%; v1's space scored 17 of 19 on v1 data).
- **Two scorer changes**, both making the scorer judge what Genie said rather than how it was written: numbers are rounded half up from the exact text, as SQL ROUND does (1.65 became 1.6 under Python's `round()`); a decline may repeat numbers from the question (a ZIP code). The second was found on the test split; all 365 stored v2 answers were re-scored and only that one changed. An empty reply (only suggested questions) is now labeled as such.
- **Regression floors** in `eval/baseline.json` for three v2 sets (`schema_prefix` v2_): three-state dev 50 of 54, Virginia dev 27 of 32, Virginia change 9 of 12; must-pass are the guardrail declines and v1's must-pass Virginia questions that passed both v2 runs. `eval/check_regression.py` tells v1 and v2 runs apart by the gold schema of their space.
- **Known misses for later tuning** (dev only from now): Virginia charter schools (Genie uses the DC charter-district idea), Title I for a year after 2021-22 (gives 2021-22 counts instead of only declining), a named year replaced by the latest year once (d22), schools of a ZIP counted by postal ZIP (d37).

## D-048: v2 Phase 5: charter schools and Title I after 2021-22 (2026-12-12)
Himani asked to tune the two misses the test split found (D-047). Tuned on dev only: the test questions are used.
- **New dev-only tuning set** `eval/questions_charter_title_dev.csv` (14 questions, 7 groups), in the leak check's benchmark list. It scored 6 of 14 on the D-047 space.
- **Charter rule** in `genie/instructions.md`: charter schools are `is_charter` in every state; `district_type = 'Charter'` only for DC's charter districts; the state share divides by `state_year_enrollment`; no answer of 0 without a query. Charter questions 8 of 8 in four runs (2 of 8 before).
- **Title I line tightened:** for 2022-23 or later, say only that there is no data and offer 2021-22; no query and no 2021-22 numbers unless asked. Counts now decline; the ranking question q411 still answers with 2021-22 (a known miss). A second change (the case also listed under "Questions to decline") did not fix q411 and coincided with a Virginia Title I miss, so it was reverted.
- **Final space:** tuning set 13 of 14 (twice), three-state dev 54 of 54, Virginia dev 28 of 32 (the four known v1 layout failures), Virginia change 11 of 12. New regression set `charter_title_dev` (floor 12, the eight charter questions must pass). The test splits are not asked again.

## D-049: v2 Phase 6: the app (2026-12-12)
Himani's choices (2026-12-12): a new app `dmv-school-explorer` (the old one deleted only after the new one passes the checks); v1 archived (v1 gold deep-cloned into `v1_gold`, the v1 space pointed there and kept); ZIP answers on the map at the ZIP area's center point, bundled in the app; the State/DMV picker starts on all three states.
- **Rename** to "DMV School Explorer": title, intro, empty-question prompt, chat placeholder, the Genie space title (the build space renamed in place, same ID), and five three-state sample questions (the app's and the space's, kept equal by a test; checked against every benchmark).
- **Picker:** VA, MD, DC, all three, DMV region. Genie gets the question plus "(Scope picked in the app: Maryland only.)"; all three states adds nothing, so a question naming a state or ZIP is asked as benchmarked. The scope is part of the answer-cache key, a scope change starts a new Genie conversation, each answer shows its scope, and the event log records the question as sent. Demo mode has no picker (its answers were recorded for all three states).
- **Map:** answers with `latitude`/`longitude` are drawn at the schools; answers with a ZIP code column at the ZIP area's center (pydeck, hover label, points outside the three-state box left out and counted). `app/zip_points.json` holds the 1,437 ZIP areas' internal points from the Census Gazetteer of 2024 (`scripts/make_zip_points.py`); the "2020" Gazetteer lacks 44 of the 2020 ZIP areas (campus, federal and PO-box ones), as it predates their final delineation. Map tiles in a real browser are checked at the switch-over.
- **Scope guard:** crime and safety, and school ratings (best, worst, good schools, GreatSchools, Niche), answered at once. Rankings by race, causes and correlations stay with Genie's declines (D-047): patterns would block covered questions.
- **Credits:** the footer and `gold.dataset_info.source` credit Urban (CCD, MEPS, SAIPE), the Census Bureau (with its API notice), Zillow and HRSA.
- **`GOLD_SCHEMA`** (gold or v2_gold only) sets the schema the app's allow-list and data line use, so the new app can be tested on the v2 build space before the switch-over. Found by the live test: a variable name reused by the rate-limit step dropped the picked scope from answers; fixed.
- **Switch-over** written as a staged runbook with checks and rollbacks: `docs/switchover_v2.md`. Run 2026-12-12/13, stages 1 to 4, every check recorded there. A bundle allows one app per source folder, so the old app was unbound from the bundle (stage 3) and deleted with the CLI (stage 4).
- **Approved by Himani on 2026-12-13**, after the switch-over and her browser check (with D-050). Phase 6 was merged before approval because the switch-over deploys only from main.

## D-050: Location columns for the map (2026-12-13)
- **Problem:** the app draws a map only from location columns (`latitude`/`longitude`, or a ZIP code). Genie listed schools without them, so a list of schools got no map (Himani's browser check, switch-over stage 3).
- **Decision:** the ZIP 20852 example now selects `latitude, longitude`, and a short "Places on the map" instruction asks for them on every school list (and `zcta` on ZIP-area lists), keeping the columns the question asks for. The instruction alone did nothing; the example did the work. A live headless test now checks that a school list carries coordinates and gets a map.
- **Checked:** all four v2 dev sets on the build space hold their floors (54, 29, 9, 13; `docs/eval/changelog.md`), then deployed to the live space.
- **Follow-up (2026-12-13, Himani):** Genie then wrote the coordinates into its reply text too. One more instruction line keeps them out (the map and table show them). Dev sets 54, 27, 10, 13, all at or above their floors; on the live space no reply text carried coordinates in 10 school lists.

## D-051: v2 Phase 7: docs, demo, and three fixes found on the way (2026-12-13)
- **Docs for v2:** README rewritten for the DMV School Explorer (sources and credits, known limits); evaluation report with a v2 section, v1's results kept under their own heading as published; runbook (four raw sources, the laptop pulls, the build space, `dmv_explorer`, 162 rules); data dictionary (an overview of the 12 live gold tables, the v1 table section labeled as v1); metrics (a v2 section) and targets (current values); demo video script; release notes for `v2.0.0`.
- **Demo:** `scripts/record_demo.py` recorded 8 DMV questions from the live space; each number was checked against gold, and the clearest of two takes was kept for each question. Seven new screenshots, two of them maps.
- **Fix 1, CI:** the SQL lint step had failed since Phase 3 (132 findings in the neighborhood SQL), so CI also skipped the unit tests and the dependency audit. The SQL was rewritten to pass sqlfluff; source column names stay as delivered (ALL_CAPS from the Census Bureau and HRSA, CamelCase from Zillow), allowed by a pattern in `.sqlfluff`, so the project's own names are still checked. **Checked:** silver and gold rebuilt from the edited SQL in the `v2_` schemas, with silver rules 95 of 95 and gold rules 47 of 47 passing: 36 of 37 silver tables and all 13 gold tables identical (row counts and row hashes); the 3 quarantined rows are the same HRSA rows, differing only in the schema name in their source path.
- **Fix 2, the monthly Urban check (D-039):** it read every row of `gold.state_year_enrollment`, now three states, into one total per year and compared that with Virginia's totals at Urban. It would have failed on 2027-01-01. It now checks each state (Virginia, Maryland, DC) against Urban's own totals as loaded (`reported_total_enrollment` in `silver.enrollment_total`, summed by state and year), because gold leaves DC's adult learners out (D-041; about 400 a year). Checked live: 30 of 30 state-years match. Rejected: comparing with gold (DC never matches) and comparing DC with a tolerance (would hide a real revision of a few hundred students).
- **Fix 3, charts:** a ranking within one school year was drawn as a line chart with one point per line; its year column is now a label and the ranking gets bars. Coordinates are never the charted measure. Both found in the new screenshots, fixed test-first.
- **Not changed:** v1's published numbers. The `v2_` build schemas can be dropped after `v2.0.0` is tagged.
- **Approved by Himani 2026-12-13.** The `v2.0.0` tag follows the demo video.

## D-052: v2 Phase 8: a clearer app and a public demo (2026-12-13, in progress)
- **Asked by Himani** after Phase 7, with a guided chat app as the model: a page a new visitor understands without help, more recorded answers, a public demo link, then production items; the video and `v2.0.0` after that.
- **Layout (part A):** a sidebar (what the app is, what it can and cannot answer, the area picker, "About the data", the data date, the privacy note); a four-step "how it works" strip; a welcome message with example questions as buttons, one tab per topic (Schools and students, Teachers and poverty, Neighborhoods, Handled with care), one button per row so whole questions show. The chat input sits inside a container, not pinned, because a pinned input made the page open scrolled to the bottom, below the title. Rejected: two columns of buttons (Streamlit cut the questions short) and one long list of 25 buttons.
- **Sources under every answer:** `app/citations.py` names the sources from the tables the SQL read (`guard.tables_read`) and, for tables with columns from several sources (`area_profile`), from the columns it used. Census answers get a line on 5-year estimates and margins of error; values flagged `use_with_caution` or `unreliable` get a visible note. Sources come from the SQL, not from Genie's text, so they cannot be made up.
- **Public demo (part B):** `app/demo_app.py` forces demo mode and removes the Databricks settings before the app starts, so the public page answers only from the recording and cannot reach the workspace, whatever the host's environment. Hosted on Streamlit Community Cloud from GitHub `main`, deployed by Himani (it needs her GitHub sign-in). Rejected: a live public Genie endpoint (cost, abuse, and Free Edition stops apps after 24 hours).
- **Recording:** 16 questions approved by Himani added to the 8 from Phase 7 (24 in all) with `scripts/record_demo.py --add`, which keeps the checked answers. Every table was checked against gold with independent SQL (for example the state totals against the sum of districts, the DC kindergarten counts against `district_year_grade`). Two replies had right tables but wrong text: the Fairfax reply named the wrong lowest year (retaken, correct), and the Wakefield High reply twice restated the question as "Annandale High School ... 2021-22", copied from the space's Annandale example; it was reworded to every Arlington high school (correct restatement, same MEPS feature). Open: the copied restatement is a Genie space issue, to tune on dev only.
- **Chart fixes found in the new answers, test-first:** quality columns (`_reliability`, `_suspect`, `_status`, `_flag`, `_changed`) are never chart categories and margins of error (`_moe`, `_se`) never the charted value (DC incomes had been drawn as their margins of error summed by reliability flag); a ZIP code is a label, not a number; a Census `period` is a time axis like a school year (Census and Zillow side by side as two lines); a column with one value throughout is not a category (one ZIP code is one line; one district's schools are bars).
- **Parts A and B approved by Himani 2026-12-13**, including the Arlington question in place of Wakefield High; merged into main. Part C continues on its own branch.
- **Public demo live (2026-12-13):** https://educationdataexplorer.streamlit.app/, deployed by Himani on Streamlit Community Cloud from `main`, main file `app/demo_app.py` (the form had no Python setting; the default works). Checked from outside: the page loads, an example answers with its chart, map and sources, no errors. Found there: the sidebar's privacy note said questions are sent to Genie and kept for 90 days, under the banner saying nothing is sent. Demo mode now shows its own note (no Genie call, no log, no trace, no feedback sent; checked in the code). The README links the demo at the top.
- **Part C, item 1: numbers in the reply checked against the table.** Genie writes its reply after the query runs, and the words can be wrong where the table is right. `app/claims.py` finds the numbers a reply states (not years, school-year labels, numbers from the question, age ranges, or numbers in a sentence that asks something) and shows a warning under the reply for any that no cell backs at the precision stated. Backed: rounding half up, whole-number bounds ("above 30%"), signs dropped ("lost 6,859"), hedged round numbers at their own precision ("about 26,000"), numbers inside text cells, row counts, and the difference, percent change or ratio of two values of one column. Results cut short are not checked. **Measured before switching it on,** on the 749 stored evaluation replies with a table and text (30 runs): 4 flagged, all 4 real errors in replies whose tables were right ("a decrease of 72,233" for 26,233; "7,859" for 6,859; "1,243,624" for 1,244,624; "declined by 334" for 34); none of the 24 demo answers flagged. The rules against false alarms were written from that same set (ratios, offers, the SAIPE "aged 5 to 17"), so the false-alarm rate on new replies is not yet known. Not done: logging the count in the app's events (needs an `ops` column).
- **Part C, item 2: gold published in one transaction (chosen by Himani 2026-12-13).** Before, publish replaced the 13 gold tables one `DEEP CLONE` at a time, so a reader could briefly see new tables beside old ones (open since D-035). Tested on the warehouse first, in a throwaway schema: a `BEGIN ATOMIC ... END` block of `INSERT OVERWRITE` statements is all or nothing (a runtime error in the second statement left the first table unchanged), but only on tables with the `catalogManaged` feature, which can be switched on in place (`ALTER TABLE ... SET TBLPROPERTIES`, data, grants and keys kept), and no DDL may run inside the block. `scripts/publish.py` (7 unit tests with a fake warehouse): when gold has the same tables, columns and keys as gold_next, it switches the feature on where missing, overwrites every table in one block, then copies changed comments; otherwise it publishes table by table as before and switches the feature on for every table. The run log's message says which way and why. **Rehearsed on the build schemas** (`v2_gold_next` to `v2_gold`): first publish atomic (feature switched on), second atomic with nothing switched; a full 13-table block with a forced error in its last statement left every table's version unchanged; `RESTORE` to the version before a publish worked; with one table dropped, publish went table by table, recreated it and switched the feature back on, and the next publish was atomic; afterwards 18 keys as in gold_next, all 13 tables identical to live gold, gold rules 47 of 47. The live gold tables are owned by the pipeline's service principal, so the first live publish switches the feature on itself. **Risks accepted:** the Databricks docs do not say whether the feature is in preview or whether it can be switched off; the change to the live tables is treated as one-way.
- **Part C, item 3: the Census, geocoder and HRSA pulls inside the job.** With `pull=true` the job now runs `pull` (Urban), `pull_census`, `pull_geocode` and `pull_hrsa` one after another (the Census pull and the geocoder write the same manifest), and bronze waits for the last; a failed pull stops the chain and bronze does not run. The three scripts take `--raw-root` (Urban's folder, as every job task does) and write into the folder beside it, by the same rule as bronze (`check_bronze.source_root`). The Census key comes from the secret, which the pipeline principal can read (checked: one service principal with READ). Zillow stays a hand download (D-040). **Tested in the cloud without deploying:** a one-time run of the same four tasks on serverless (as the maintainer, into a scratch folder of the build volume, since deleted): Urban 50.6 min, Census 5.7, geocoder 0.4, HRSA 0.3, and all 233 files (201 Urban, 31 Census, 1 HRSA) byte-identical to the laptop pulls. A full pull plus the build is about 85 minutes, inside the job's 2-hour timeout.
- **Part C items 1-3 approved by Himani 2026-12-17**; merged into main and deployed. Item 4, the rebuild rehearsal, follows with the deployed job.
- **Part C, item 4: rebuild rehearsal (2026-12-18).** The deployed job, run as the pipeline principal with `pull=true` into fresh `r8_` schemas set up like the live ones (the Zillow file copied in by hand), pulled every source but Zillow and built, checked and published every layer: 83 minutes (pulls 52.5, of which Urban 45.7; build, checks and publish 29.7), 162 of 162 rules. Every silver and gold table matched live by row count and row hash except `dataset_info` (today's pull date) and `quarantine` (the same 3 HRSA rows, with `r8_` in their paths). Rerunning only `publish_gold` took the one-transaction path as the principal. The 30-minute rebuild target is missed: the pulls alone take 53 minutes; it holds only with the raw files kept. Not repeated: deleting and recreating the job, space and app (unchanged since v1, and it would take the app down).
- **Found in the rehearsal: published comments named the staging schema.** Gold is staged by rewriting `gold.` to `gold_next.` in its SQL, comments included, so `gold_next`'s comments say "Join to gold_next.dmv_jurisdiction". The old DEEP CLONE publish copied that wording (the `v2_gold` build schema has 9 column and 2 table comments naming `v2_gold_next`), and so would the new comment copy; live gold was clean only because no release had been published since the switch-over. `scripts/publish.py` now writes the live schema's name into every copied comment (`live_wording`) on both paths. Live gold also lacks the table comments of 10 of its 13 tables (lost in the DEEP CLONE copies); the next publish restores them. Checked on `r8_`: 249 of 249 column comments the same as live gold, none naming `gold_next`.
- **Free Edition pauses compute when the owner has been away** (2026-12-17/18): app, warehouse and scheduled jobs refused to start ("workspace or account status", "Cannot create the resource") until Himani signed in to the web UI. First taken for the daily quota; the run history showed no heavy use. Runbook updated.
