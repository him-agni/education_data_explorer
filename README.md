# DMV School Explorer

Ask plain-English questions about public schools in Virginia, Maryland and DC, and about the neighborhoods around them. You get an answer, a chart or a map, a table and the SQL behind it.

This repo holds a complete data product built on Databricks Free Edition:
- a tested pipeline that turns ten years of federal school data and Census neighborhood data into clean tables
- a Databricks Genie space that answers questions about those tables
- a measured accuracy score, on questions Genie never saw during tuning
- a small web app with a map

> **"List the high schools in Arlington in 2023-24."** → the four schools, on a map, with the SQL it ran.
>
> **"How many students are in Montgomery County?"** → "Montgomery County exists in both Maryland and Virginia. Could you specify which state you mean: Maryland or Virginia?"
>
> **"Which DMV neighborhood is the best place to buy a house?"** → It declines: the data describes places but does not rate them.

**Try the public demo: [educationdataexplorer.streamlit.app](https://educationdataexplorer.streamlit.app/)**. It is the real app answering from 24 recorded Genie answers, so it needs no account and sends nothing to Databricks.

![A list of Arlington high schools answered with a map, the table and the SQL](docs/images/demo_map_schools.png)

## Try it in two minutes, without Databricks

Demo mode runs the real app on your laptop. It replays 24 answers recorded from Genie, grouped by topic, so you can click through the interface (answers, charts, maps, tables, the SQL, the sources, the scope guard, a question it asks back about and two it declines) with no account:

```bash
pip install -r app/requirements.txt
streamlit run app/demo_app.py      # always demo mode, whatever the environment
```

The recorded answers are in `app/demo_answers.json`, each checked against the gold tables before it was saved. Any other question gets a short note, except questions outside the data, which the scope guard answers offline. More screenshots: [the start page](docs/images/demo_home.png), [a trend with its chart](docs/images/demo_trend_chart.png), [a ranking](docs/images/demo_ranking.png), [a ZIP area on the map](docs/images/demo_map_zip.png), [asking back about Montgomery County](docs/images/demo_clarify.png), [declining an out-of-scope question](docs/images/demo_out_of_scope.png).

## Results

| | |
|---|---|
| Accuracy on a held-out three-state benchmark (asked once, 2026-12-12) | **38 of 42 (90.5%)**, 95% interval 78% to 96%; by question group, 17 of 21 ([report](docs/evaluation_report.md)) |
| The v1 Virginia test questions on the three-state tables (asked once) | 16 of 19 |
| Questions to decline (ratings, safety, rankings by race, causes) and names to ask about, in the test | 14 of 14 |
| Dev questions (used for tuning), on the live space | 54 of 54 (2026-12-13) |
| Median answer time | 13.4 seconds (929 answers; 95th percentile 19.4 s) |
| Data-quality rules passing | 162 of 162 (bronze 20, silver 95, gold 47), plus 7 daily monitoring rules |
| Statewide totals against the states' own counts | Maryland within 28 students every year (MSDE); Virginia within 0.6% (VDOE); DC within about 0.7% by sector (OSSE, Charter Board) |
| Cost per Genie answer, at Databricks list price | about $0.004 (101 answers on 2026-12-13; Free Edition charges nothing) |

v1 (Virginia only) scored 17 of 19 and, on a fresh benchmark, 21 of 24; those numbers stay as published, and the v1 space is archived. How everything was measured, and its limits (the test sets are small): [evaluation report](docs/evaluation_report.md) and [metrics](docs/metrics.md).

## What the data says

Across the 1,437 ZIP areas of the three states, higher home values and incomes go with fewer students in poverty in the local schools (Spearman ρ −0.62 to −0.84 in every scope and both periods), and students' racial makeup closely mirrors the residents around their schools. The pairs that should agree do (Census and Zillow home values: ρ 0.96 to 0.99), which is a check on the data. Every pair was chosen before any number was computed, and none of it is about causes: [findings](docs/findings.md).

## How it works

```mermaid
flowchart LR
    U["Urban Institute API<br/>(CCD, MEPS, SAIPE)"] -->|pull_urban.py| RAW["Raw files<br/>+ a manifest per source<br/>(Volume)"]
    C["Census Bureau API<br/>(ACS, geography)"] -->|pull_census.py| RAW
    H["HRSA ZIP crosswalk"] -->|pull_hrsa.py| RAW
    Z["Zillow ZHVI<br/>(downloaded by hand)"] -->|register_download.py| RAW
    RAW -->|load as delivered| B[Bronze<br/>19 tables]
    B -->|clean, type, quarantine| S[Silver]
    S -->|model| G[Gold<br/>13 tables]
    G --> GE[Genie space]
    GE --> APP[Streamlit app<br/>with a map]
    G --> AN[Findings<br/>fixed analysis plan]
    B -. check .-> DQ{{162 data-quality<br/>rules}}
    S -. check .-> DQ
    G -. check .-> DQ
    DQ --> OPS[(ops: run log,<br/>rule results,<br/>app events)]
    APP -. event files .-> OPS
    MAINT[Daily ops-maintenance:<br/>retention, backups,<br/>monitor rules] --> OPS
```

1. **Pull.** Schools come from the Urban Institute's Education Data Portal: the NCES Common Core of Data (directories, enrollment by grade and by race), MEPS student-poverty estimates, SAIPE child poverty and each school's census tract (the Census geocoder for the 22 schools new in 2024-25), for 2015-16 to 2024-25. Neighborhoods come from the Census Bureau (ACS 5-year estimates for 2015-2019 and 2020-2024, and the geography files to convert 2010 ZIP areas to 2020 ones), Zillow home values and an HRSA ZIP crosswalk. 234 raw files and 4,086,872 rows, each file recorded with its checksum in a manifest.
2. **Bronze → silver → gold.** A Databricks job (defined as an Asset Bundle) loads the raw files as delivered, then cleans them. Bad rows go to a quarantine table with a reason, never silently dropped. The result is 13 gold tables with one grain each and a comment on every column: enrollment by state, district, school, grade and race; school measures; ZIP-area profiles with margins of error and reliability flags; tract poverty around each school; and the 23 jurisdictions of the DMV region.
3. **Quality gates.** After each layer, data-quality rules check reconciliation, keys, IDs, coverage and plausibility. A failed rule stops the job before the next layer and sends an email. Gold is built and checked in a staging schema, and published only when every rule passes. A load ledger catches source files that change after publication.
4. **Genie.** The space is defined in the repo ([`genie/`](genie/)): 12 gold tables, instructions and 22 example SQL pairs. It was tuned one change at a time against a benchmark it never sees.
5. **App.** A Streamlit app on Databricks Apps shows the answer, a chart, a map (schools at their coordinates, ZIP areas at their centers), a table and the SQL. A picker limits questions to one state or the DMV region. It asks back when a name is ambiguous, blocks out-of-scope topics at once, and logs questions and feedback. It runs with read-only access to gold.

## What is in the data

Public schools in **Virginia, Maryland and DC, school years 2015-16 to 2024-25**: total enrollment for the three states, their 216 school districts (DC's charter schools are districts of their own) and about 3,800 operating schools, by grade and by race and ethnicity, including race by grade. Also school openings and closings, charter status, locale, Title I eligibility (to 2021-22), teachers and students per teacher by district, estimated student poverty by school (MEPS, to 2022-23) and child poverty by district area (SAIPE).

**Neighborhoods:** for every ZIP area of the three states, two periods (2015-2019 and 2020-2024): median household income, rent and home values in 2024 dollars, poverty, owners and renters, and residents' race, each with its margin of error and a reliability flag; Zillow home values; the poverty of the census tract around each school; and which ZIP areas are in the DMV region.

There are no test scores, staff other than teachers, spending, attendance, crime or forecasts, and the app says so rather than guessing. It describes places and does not rate them.

## Engineering choices worth a look

- **Everything is code.** Pipeline, job, app, Genie space and grants all live in the repo. For v1, a teardown-and-rebuild from the runbook alone gave identical tables (D-028).
- **Honest evaluation.** Each benchmark and its gold SQL were written and approved before Genie saw them. The test splits were held out and asked once. A check blocks benchmark text from the space. Scorer fixes were applied to every stored run, in the open ([changelog](docs/eval/changelog.md)).
- **A switch-over with a way back.** v2 replaced v1 in four stages, each with a check and a rollback: v1 archived first (tables cloned and proved identical row by row), then v2 loaded, a new app tested beside the old one, and only then the old app retired ([runbook](docs/switchover_v2.md)).
- **Statistics shown with their uncertainty.** Census estimates carry their margins of error and reliability flags into gold, Genie gives them with the value, and unreliable values are left out of comparisons. Neighborhood correlations follow an analysis plan fixed in advance, with confidence intervals ([findings](docs/findings.md)).
- **Abuse limits.** Rate limits per user and for the whole app, a cap on Genie calls in flight, and a shared one-hour cache for repeated questions. Rows are shown only when the SQL Genie wrote reads the published tables (an allow-list). That check runs after Genie has run the query, so the real boundary is the app's Unity Catalog grants (D-031, D-034).
- **Least privilege.** The app's identity can read the published tables (granted one by one) and write sealed event files it cannot open. A daily drift check fails on any missing **or extra** grant on the schemas, tables and volumes it inspects. The jobs run as a service principal that owns only the project's schemas, not as a person (D-026, D-032).
- **Privacy and operations.** Emails, phone numbers, ID numbers and street addresses are removed before a question reaches Genie (names are not), and questions are kept 90 days, both in the app's log and in Genie's conversations. A daily job loads app events, applies the retention, takes weekly backups and runs monitoring rules that email on failure (D-032). On the 1st of each month the job checks the Urban Institute for a new or revised school year (D-039).
- **Tested failure paths.** Corrupted files were fed to the job on purpose. Each was caught at the right layer, and the job stopped and emailed.
- **CI** on GitHub Actions (Python 3.12): ruff, sqlfluff, 608 unit tests, pip-audit, and gitleaks over the whole history, with actions pinned to commit SHAs. No cloud credentials are stored in GitHub.
- **Decisions are written down:** 50 numbered decisions in [docs/decision_log.md](docs/decision_log.md), each with the evidence behind it.

## Repository layout

```
scripts/      pulls, run SQL, build a layer, data-quality rules, load ledger, grant and smoke checks
sql/          bronze, silver, gold, ops tables, governance (grants), the v2 switch-over
jobs/         the pipeline and maintenance jobs (Asset Bundle)    resources/   the app (Asset Bundle)
genie/        the Genie space: tables, instructions, example SQL
app/          the Streamlit app
analysis/     the neighborhood correlations and their figures
eval/         the benchmarks, their validator, the evaluation harness and the regression baseline
tests/        unit tests; tests/integration/ needs a workspace and is run by hand
docs/         runbook, evaluation report, findings, metrics, decision log, data dictionary, build plans
databricks.yml  bundle settings
```

## Run it yourself

You need a Databricks workspace (Free Edition works), the Databricks CLI, Python 3.12, and a free Census API key.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows Git Bash: .venv/Scripts/activate
pip install -r requirements-dev.txt
pytest                                                   # 608 unit tests, no workspace needed
databricks auth login --profile <your-profile>
```

Then follow **"Rebuilding from nothing"** in the [runbook](docs/runbook.md). In short:
1. create the schemas and Volume, the `education-pipeline` service principal, and the Census key as a Databricks secret; set the alert email in a local settings file
2. download the Zillow file by hand and register it (Zillow's terms allow no script)
3. `databricks bundle deploy`, then run the pipeline with `pull=true` (`databricks bundle run education_pipeline --params pull=true`): it pulls Urban, Census, geocoder and HRSA data, then builds and checks every layer
4. create the Genie space (`python scripts/genie_space.py deploy`)
5. deploy the app (`databricks bundle run dmv_explorer`) and apply its grants
6. check everything with `python scripts/smoke_test.py`

The workspace comes from your CLI profile (`export DATABRICKS_CONFIG_PROFILE=<profile>`); no host is stored in the repo. Free Edition stops apps 24 hours after they start; restart with `databricks bundle run dmv_explorer`.

## Known limits and deliberate choices

**What this is:** production practices shown on a free platform, not a production service. Databricks Free Edition is meant for learning and non-commercial use. It has no uptime guarantee or support, it stops the app 24 hours after each start (once, it stopped the app for "workspace or account status" and dropped its deployment), and it can delete accounts that sit unused for a long time. Everything is code, so the system can be rebuilt.

Choices made on purpose, and what was given up:
- **No fine-tuning.** Genie offers none, and Free Edition has no GPU serving. Genie is improved through its instructions, example SQL and the design of the gold tables, each change measured on dev questions.
- **Custom data-quality rules, not Lakeflow expectations.** The 162 rules in `scripts/dq.py` reconcile across layers (bronze rows = silver rows + quarantined), compare with the manifests and check plausibility. They record pass, warn or fail in a table, and stop the job between layers.
- **Plain SQL files and a small Python runner, not dbt.** Fewer tools on a free tier. Tests, column documentation and lineage are covered without it.
- **One development target, no production target.** A real production setup needs a paid workspace: a `prod` target deployed by a service principal. The jobs already run as a service principal.
- **The answers vary between runs, so accuracy is a range.** 38 of 42 held out means roughly 78% to 96%, and both test splits are now used. A regression baseline (`eval/baseline.json`) catches drops beyond normal variation.
- **Known gaps:**
  - Zillow's file is downloaded by hand (its terms allow no script); every other source is pulled by the job.
  - ZIP areas are not school attendance zones: "the schools of a ZIP area" means the schools located in it, not the schools its children attend.
  - Census figures are 5-year estimates for two periods; MEPS ends with 2022-23 and Title I with 2021-22. Zillow values are not adjusted for prices.
  - About 1 school list in 10 comes back without coordinates, so the app shows the table without a map.
  - A v2 rebuild from nothing takes about 83 minutes, mostly the pulls (Urban's API alone takes about 46), against a 30-minute target; rehearsed into fresh schemas on 2026-12-18 with identical results.
  - Rate limits and the answer cache live in one app process. Nothing outside Databricks watches the daily job.
  - MLflow tracing is off in the app: on Free Edition the app cannot reach the cloud storage MLflow uploads trace contents to (D-038).

Goals with current measurements: [targets](docs/targets.md). What went wrong and what changed because of it: [postmortems](docs/postmortems/).

## Documentation

| Document | For |
|---|---|
| [Evaluation report](docs/evaluation_report.md) | How accuracy was measured, every failure, the limits of the evidence |
| [Findings](docs/findings.md) | How neighborhoods and their schools go together, with the analysis plan fixed in advance |
| [Runbook](docs/runbook.md) | Operating it: restart, refresh data, deploy changes, what to do when the job fails |
| [Switch-over runbook](docs/switchover_v2.md) | How v2 replaced v1, stage by stage, with every check |
| [Metrics](docs/metrics.md) | Every number in this project and how it was measured |
| [Decision log](docs/decision_log.md) | Why things are the way they are (D-001 to D-050) |
| [Data dictionary](docs/data_dictionary.md) | Sources, codes, cleaning rules, gold tables, outside checks, known data issues |
| [Release notes](docs/release_notes.md) | What each version contains |
| [Targets](docs/targets.md) | Goals for accuracy, speed, data and operations, each with its current measurement |
| [Postmortems](docs/postmortems/) | Real incidents, their causes, and what changed |

## Licence

The code in this repo is under the [MIT licence](LICENSE). The data is not part of it: each source keeps its own licence and credit (next section).

## Data sources and credit

- **Schools:** NCES Common Core of Data (CCD), the Model Estimates of Poverty in Schools (MEPS), SAIPE and school geocodes, via the **Urban Institute Education Data Portal**, licensed under the Open Data Commons Attribution License (ODC-By 1.0).
- **Neighborhoods:** **U.S. Census Bureau**, American Community Survey 5-year estimates and geography files. This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau.
- **Home values:** Zillow Home Value Index (ZHVI), **Zillow Research**.
- **ZIP-to-ZCTA crosswalk:** **HRSA** GeoCare Navigator (formerly UDS Mapper).

This is an independent project, not produced or endorsed by the Urban Institute, NCES, the Census Bureau, Zillow, HRSA or any state education agency. Raw data files are not stored in this repo: the pull scripts download them, and the manifests record exactly what was pulled. Genie's answers are generated by AI and can be wrong, so the app always shows the SQL.
