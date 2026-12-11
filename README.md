# Virginia School Enrollment Explorer

Ask plain-English questions about Virginia public school enrollment, and get an answer, a chart and the SQL behind it.

This repo holds a complete data product built on Databricks Free Edition:
- a tested pipeline that turns ten years of federal school data into clean tables
- a Databricks Genie space that answers questions about those tables
- a measured accuracy score
- a small web app

> **"How many students did Fairfax County have in the 2019-20 school year?"** → 188,887, with the SQL it ran.
> **"How many students are in Richmond?"** → "Do you mean Richmond City or Richmond County?"
> **"What is the average class size?"** → "The data does not include class sizes." No guess.

![A ranking question answered with a ranked bar chart of the change, the table and the SQL](docs/images/demo_ranking.png)

## Try it in two minutes, without Databricks

Demo mode runs the real app on your laptop. It replays answers recorded from Genie, so you can click through the interface (answers, charts, tables, the SQL, the scope guard) with no account:

```bash
pip install -r app/requirements.txt
DEMO_MODE=1 streamlit run app/app.py      # Windows PowerShell: $env:DEMO_MODE=1; streamlit run app/app.py
```

The recorded answers are in `app/demo_answers.json`, each checked against the gold tables before it was saved. Any other question gets a short note, except questions outside the data, which the scope guard answers offline. More screenshots: [a trend with its chart](docs/images/demo_trend_chart.png), [race by grade](docs/images/demo_elementary.png), [asking back about Richmond](docs/images/demo_clarify.png), [declining an out-of-scope question](docs/images/demo_out_of_scope.png).

## Results

| | |
|---|---|
| Accuracy on a fresh held-out benchmark (asked once, 2026-12-03, current seven-table space) | **21 of 24 (87.5%)**; by question group, 10 of 12. All three failures were "change between two years" questions, since fixed: wrong answers on new dev questions of that kind fell from 6 in 24 to 1 in 24 ([report](docs/evaluation_report.md)) |
| Accuracy on the first held-out test (asked once, 2026-12-02, six-table space) | **17 of 19 (89.5%)**; by question group, 10 of 11 |
| Accuracy on dev questions (used for tuning) | 28 of 32 (87.5%) on 2026-12-02, up from 65.6% with table comments only; 27 of 32 on the current seven-table space (2026-12-03) |
| Questions outside the data, declined instead of guessed | 9 of 9 |
| Median answer time | about 15 seconds |
| Data-quality rules passing | 53 of 53 (plus 7 daily monitoring rules) |
| Cost per Genie answer, at Databricks list price | about $0.008 (439 answers on 2026-12-03; Free Edition charges nothing) |
| Rebuild from raw files | identical tables (row-hash check); a teardown-and-rebuild rehearsal took 12 minutes |

How these were measured, and their limits (the test set is small): [evaluation report](docs/evaluation_report.md) and [metrics](docs/metrics.md).

## How it works

```mermaid
flowchart LR
    API["Urban Institute<br/>Education Data API"] -->|pull_urban.py| RAW["Raw JSON files<br/>+ manifest<br/>(Volume)"]
    RAW -->|COPY INTO| B[Bronze<br/>as delivered]
    B -->|clean, type, quarantine| S[Silver]
    S -->|model| G[Gold<br/>7 tables]
    G --> GE[Genie space]
    GE --> APP[Streamlit app]
    B -. check .-> DQ{{53 data-quality<br/>rules}}
    S -. check .-> DQ
    G -. check .-> DQ
    DQ --> OPS[(ops: run log,<br/>rule results,<br/>app events)]
    APP -. event files .-> OPS
    MAINT[Daily ops-maintenance:<br/>retention, backups,<br/>monitor rules] --> OPS
```

1. **Pull.** `scripts/pull_urban.py` downloads Virginia's school directory, district directory and enrollment (by grade, and by race for every grade) for 2015-2024: 40 files, 1,271,837 rows. A manifest records every file's checksum.
2. **Bronze → silver → gold.** A Databricks job (defined as an Asset Bundle) loads the raw files as delivered, then cleans them. Bad rows go to a quarantine table with a reason, never silently dropped. The result is seven gold tables with one grain each and a comment on every column.
3. **Quality gates.** After each layer, data-quality rules check reconciliation, keys, IDs, coverage and plausibility. A failed rule stops the job before the next layer and sends an email. Gold is built and checked in a staging schema, and published only when every rule passes. A load ledger catches source files that change after publication.
4. **Genie.** The space is defined in the repo ([`genie/`](genie/)): the gold tables, instructions and example SQL. It was tuned one change at a time against a benchmark it never sees.
5. **App.** A Streamlit app on Databricks Apps shows the answer, a chart, a table and the SQL. It asks back when a name is ambiguous, blocks out-of-scope topics instantly, and logs questions and feedback. It runs with read-only access to gold.

## What is in the data

Virginia public schools, school years **2015-16 to 2024-25**: total enrollment for the state, its 132 school divisions and about 2,150 schools, by grade and by race and ethnicity, including race by grade (so questions about elementary, middle or high school grades work). Also school openings and closings, charter status, locale, and Title I eligibility (to 2021-22).

There are no test scores, staff, spending, attendance or forecasts, and the app says so rather than guessing. Statewide totals agree with the Virginia Department of Education's own fall-membership counts to within 0.6% in every year checked (2019-2024).

## Engineering choices worth a look

- **Everything is code.** Pipeline, job, app, Genie space and grants all live in the repo. A teardown-and-rebuild from the runbook alone gave identical tables (D-028).
- **Honest evaluation.** The benchmark and its gold SQL were written before Genie existed. The test split was held out and asked once. A check blocks benchmark text from the space. Two rounds of scorer fixes (one found by an outside review) were applied to every stored run, all in the open ([changelog](docs/eval/changelog.md)).
- **Abuse limits.** Rate limits per user and for the whole app, a cap on Genie calls in flight, and a shared one-hour cache for repeated questions. Rows are shown only when the SQL Genie wrote reads the published tables (an allow-list). That check runs after Genie has run the query, so the real boundary is the app's Unity Catalog grants (D-031, D-034).
- **Least privilege.** The app's identity can read the seven published tables (granted one by one) and write sealed event files it cannot open, with no access to the event table, and a daily drift check fails on any missing **or extra** grant on the schemas, tables and volumes it inspects (not on other catalogs, functions or group memberships). The jobs run as a service principal that owns only the project's schemas, not as a person (D-026, D-032).
- **Privacy and operations.** Emails, phone numbers, ID numbers and street addresses are removed before a question reaches Genie (names are not), and questions are kept 90 days, both in the app's log and in Genie's conversations (the app deletes its own older ones). A daily job loads app events, applies the retention, takes weekly backups and runs monitoring rules that email on failure (D-032). Per-question MLflow tracing is built and tested, but switched off: Free Edition apps cannot reach the storage MLflow uploads traces to (D-038). On the 1st of each month the job checks the Urban Institute for a new or revised school year (D-039).
- **Tested failure paths.** Corrupted files were fed to the job on purpose: a truncated file and a file of bad values. Each was caught at the right layer, and the job stopped and emailed.
- **CI** on GitHub Actions (Python 3.12): ruff, sqlfluff, 409 unit tests, pip-audit, and gitleaks over the whole history, with actions pinned to commit SHAs. No cloud credentials are stored in GitHub.
- **Decisions are written down:** 39 numbered decisions in [docs/decision_log.md](docs/decision_log.md), each with the evidence behind it.

## Repository layout

```
scripts/      pull, run SQL, build a layer, data-quality rules, load ledger, grant and smoke checks
sql/          bronze, silver, gold, ops tables, governance (grants)
jobs/         the pipeline job (Asset Bundle)        resources/   the app (Asset Bundle)
genie/        the Genie space: tables, instructions, example SQL
app/          the Streamlit app
eval/         the 51-question benchmark, its validator and the evaluation harness
tests/        unit tests; tests/integration/ needs a workspace and is run by hand
docs/         runbook, evaluation report, metrics, decision log, data dictionary, build plan
databricks.yml  bundle settings
```

## Run it yourself

You need a Databricks workspace (Free Edition works), the Databricks CLI, and Python 3.12.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows Git Bash: .venv/Scripts/activate
pip install -r requirements-dev.txt
pytest                                                   # 409 unit tests, no workspace needed
databricks auth login --profile <your-profile>
```

Then follow **"Rebuilding from nothing"** in the [runbook](docs/runbook.md). In short:
1. create the schemas and Volume, and set the alert email in a local settings file
2. `databricks bundle deploy`
3. run the pipeline (`databricks bundle run education_pipeline --params pull=true`)
4. create the Genie space (`python scripts/genie_space.py deploy`)
5. deploy the app and apply its grants
6. check everything with `python scripts/smoke_test.py`

The workspace comes from your CLI profile (`export DATABRICKS_CONFIG_PROFILE=<profile>`); no host is stored in the repo. Create the `education-pipeline` service principal first (runbook step 1b). Free Edition stops apps 24 hours after they start; restart with `databricks bundle run explorer`.

## Known limits and deliberate choices

**What this is:** production practices shown on a free platform, not a production service. Databricks Free Edition is meant for learning and non-commercial use. It has no uptime guarantee or support, it stops the app 24 hours after each start, and it can delete accounts that sit unused for a long time. Everything is code, so the whole system can be rebuilt in about 12 minutes (D-028).

Choices made on purpose, and what was given up:
- **No fine-tuning.** Genie offers none, and Free Edition has no GPU serving. Genie is improved through its instructions, example SQL and the design of the gold tables, each change measured on the dev split. Fine-tuning would only make sense with a custom text-to-SQL layer, and only once prompt changes stopped improving the scores.
- **Custom data-quality rules, not Lakeflow expectations.** The 53 rules in `scripts/dq.py` reconcile across layers (bronze rows = silver rows + quarantined), compare with the manifest and check plausibility. They record pass, warn or fail in a table, and stop the job between layers. Expectations check rows within one table. With a team, or with incremental loads, I would move the row-level checks to Lakeflow expectations.
- **Plain SQL files and a small Python runner, not dbt.** Fewer tools on a free tier. Tests, column documentation and lineage are covered without it.
- **One development target, no production target.** A real production setup needs a paid workspace: a `prod` target deployed by a service principal. The jobs already run as a service principal.
- **The answers vary between runs, so accuracy is a range.** 21 of 24 held out means roughly 69% to 96%. A regression baseline (`eval/baseline.json`) catches drops beyond normal variation.
- **Known gaps:**
  - Gold is published table by table, not in one transaction.
  - Nothing outside Databricks watches the daily job.
  - Rate limits and the answer cache live in one app process.
  - MLflow tracing is off in the app: on Free Edition the app cannot reach the cloud storage MLflow uploads trace contents to. The app's event log records each question's SQL, outcome and timing instead.

Goals with current measurements: [targets](docs/targets.md). What went wrong and what changed because of it: [postmortems](docs/postmortems/).

## Documentation

| Document | For |
|---|---|
| [Evaluation report](docs/evaluation_report.md) | How accuracy was measured, every failure, the limits of the evidence |
| [Runbook](docs/runbook.md) | Operating it: restart, refresh data, deploy changes, what to do when the job fails |
| [Metrics](docs/metrics.md) | Every number in this project and how it was measured |
| [Decision log](docs/decision_log.md) | Why things are the way they are (D-001 to D-039) |
| [Data dictionary](docs/data_dictionary.md) | Source fields, codes, cleaning rules, gold tables, known data issues |
| [Release notes](docs/release_notes.md) | What each version contains |
| [Targets](docs/targets.md) | Goals for accuracy, speed, data and operations, each with its current measurement |
| [Postmortems](docs/postmortems/) | Real incidents, their causes, and what changed |

## Licence

The code in this repo is under the [MIT licence](LICENSE). The data is not part of it: it keeps its own licence and credit (next section).

## Data source and credit

Data: **NCES Common Core of Data (CCD)**, via the **Urban Institute Education Data Portal**, licensed under the Open Data Commons Attribution License (ODC-By 1.0). This is an independent project, not produced or endorsed by the Urban Institute, NCES or the Virginia Department of Education. Raw data files are not stored in this repo: `scripts/pull_urban.py` downloads them, and `manifests/urban_manifest.json` records exactly what was pulled. Genie's answers are generated by AI and can be wrong, so the app always shows the SQL.
