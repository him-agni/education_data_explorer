# Release notes

## v2.0.0 (2026-12-13): DMV School Explorer

Written for: anyone looking at the project on GitHub who wants to know what this version does and how well it works.

v2 widens the project from Virginia to the DMV region (Virginia, Maryland and DC) and adds the neighborhoods around the schools. The app and Genie space were renamed "DMV School Explorer". The v1 Virginia space is archived, still answering from a frozen copy of v1's tables (`v1_gold`), and v1's published accuracy numbers stay as they were measured.

### What is new

- **Three states.** Enrollment by state, district, school, grade and race for Virginia, Maryland and DC, school years 2015-16 to 2024-25: 216 districts and about 3,800 operating schools in 2024-25. Each DC public charter school is its own district, and DC's adult learners are left out of totals, as in the CCD definition (D-041).
- **School measures.** Teachers and students per teacher for each district, child poverty in each district's area (Census SAIPE), and estimated student poverty for each school (MEPS, to 2022-23) (D-042).
- **Neighborhoods.** For every ZIP area in the three states, in two periods (2015-2019 and 2020-2024): income, rent, home values, poverty, owners and renters and residents' race from the Census Bureau's ACS, with margins of error and reliability flags, plus Zillow home values. Also the poverty of the census tract around each school and the 23 counties and cities of the DMV region (D-043, D-044). Four sources in all: the Urban Institute, the Census Bureau, HRSA and Zillow.
- **Findings.** How neighborhoods and their schools go together, with the analysis plan fixed before the data was looked at (`docs/findings.md`, D-045, D-046).
- **A map.** Answers that list schools or ZIP areas are drawn on a map (D-049, D-050).
- **Guardrails for places.** Genie declines to rate neighborhoods, rank them by race, judge safety, claim causes or compute statistics, and asks which state is meant when a name exists in two (Montgomery County, Frederick County and others).
- **A staged switch-over.** v2 was built and evaluated in separate `v2_` schemas and a build space, then moved into the live schemas in four checked stages (`docs/switchover_v2.md`).

### How well it works

| Measure | Result |
|---|---|
| Accuracy on a new three-state benchmark, held out and asked once | **38 of 42 (90.5%; 95% interval 78% to 96%)** |
| Questions it should decline (ratings, safety, race rankings, causes, statistics) | 10 of 10 declined |
| Ambiguous names answered with a question back | 4 of 4 |
| v1's Virginia test questions on the new tables, asked once | 16 of 19 (84.2%) |
| Median answer time | 13.4 seconds (95th percentile 19.4 s) |
| Data-quality rules passing on the real data | 162 of 162 |
| Cost per answer at list price | about $0.004 |

How each number was measured: `docs/evaluation_report.md` and `docs/metrics.md`. Goals: `docs/targets.md`.

### Fixed in the last phase

- CI had failed its SQL lint step since v2 Phase 3, which also kept the unit tests and the dependency audit from running there. The neighborhood SQL now passes sqlfluff; source column names stay as the Census Bureau, HRSA and Zillow deliver them. A rebuild from the edited SQL gave the same tables.
- The monthly check against Urban's published totals compared Virginia's totals with all three states' rows mixed together, and would have failed on its next run. It now checks each state against Urban's own totals as loaded: 30 of 30 state-years match.
- Charts: a ranking within one year was drawn as an empty line chart, and a longitude column could be charted as the measure. Both fixed, with tests.

### Known limitations

- **Free Edition.** The app stops 24 hours after it starts; restart it with `databricks bundle run dmv_explorer`. When the owner has not signed in for a while, Free Edition pauses all compute until they sign in to the web UI. Only people with access to the workspace can reach it.
- **One source is a hand download.** The job pulls Urban, Census, geocoder and HRSA data; the Zillow file is downloaded by hand, as Zillow's terms require.
- **ZIP areas are not attendance zones.** The schools of a ZIP area are the schools located in it, not the schools its children attend.
- **Source limits.** Census figures are 5-year estimates for two periods; MEPS ends with 2022-23 and Title I with 2021-22; Zillow values are not adjusted for prices.
- **Genie is not deterministic.** About 1 school list in 10 comes back without coordinates, so it shows a table without a map, and answers can vary in shape between runs.
- **Rebuild from nothing** is rehearsed for v1 only (12 minutes). A full v2 job run alone takes about 28 minutes.

## v1.0.0 (2026-12-02)

Written for: anyone looking at the project on GitHub who wants to know what this version does and how well it works.

The first complete version of the Education Data Explorer. It covers Virginia public school enrollment, school years 2015-16 to 2024-25, from the NCES Common Core of Data via the Urban Institute Education Data Portal. You can ask questions in plain English and get answers with the SQL behind them.

### What is in it

- **Pipeline:** an Asset Bundle job on Databricks Free Edition pulls 40 raw files (323,523 rows), then builds bronze, silver and gold tables. A data-quality gate (47 rules) runs after each layer, so a failure stops the build before the next layer and sends an email. Every run is logged in `ops.run_log` and `ops.dq_results`.
- **Gold tables:** six tables, one grain each, with every column commented: statewide and division totals, grades, race and ethnicity, school profiles, and openings and closings. A rebuild from the raw files gives identical tables, proved twice by row hash.
- **Genie space:** defined in the repo (`genie/`): the gold tables, instructions, 10 example SQL pairs and sample questions. A check refuses any benchmark question or answer in the space.
- **App:** a Streamlit app on Databricks Apps. It shows the answer text, a chart, a table and the SQL, plus a "data as of" line. It asks for clarification on ambiguous names and answers out-of-scope topics at once. It has a per-session limit, retry on failure and feedback buttons, and logs to `ops.app_events`. It works at phone width and with the keyboard only.
- **Security:** the app's identity can read gold and add event rows, nothing else. A drift check fails on any missing or extra grant. CI on GitHub Actions runs ruff, sqlfluff, pytest and gitleaks, and stores no Databricks credentials.
- **Operations:** a runbook, a smoke test, and a rebuild rehearsed from the runbook (12 minutes to a passing smoke test).

### How well it works

| Measure | Result |
|---|---|
| Accuracy on held-out test questions, asked once | **17 of 19 (89.5%)** |
| Accuracy on dev questions (used for tuning) | 28 of 32 (87.5%), up from 65.6% with table comments only |
| Out-of-scope questions declined | 9 of 9 |
| Ambiguous names answered with a clarifying question | 2 of 2 |
| Median answer time | about 15 seconds |
| Data-quality rules passing on the real data | 47 of 47 |

Scoring rules: D-024. The tuning history is in `docs/eval/changelog.md`. All numbers and how they were measured are in `docs/metrics.md`.

### Known limitations

- **Virginia only, enrollment only.** No test scores, staff, spending, attendance or forecasts. The design is state-ready, but only Virginia is loaded.
- **Title I data ends in 2021-22**, because the source has none after that.
- **Free Edition stops the app 24 hours after it starts.** Restart it with `databricks bundle run explorer`. The app is reachable only by people with access to the workspace.
- **Genie is not deterministic.** The same question can occasionally get a differently shaped answer, and Genie's own service fails about 1 time in 80 (the app retries once).
- **Open items to be resolved together after v1.0.0** (listed in `docs/handoff.md`):
  - revised source files with an unchanged row count are not detected
  - one gold column comment (`changed_agency`) should be reworded
  - one benchmark question (g15) can be read two ways
  - the 2022 statewide total is not yet confirmed against VDOE
