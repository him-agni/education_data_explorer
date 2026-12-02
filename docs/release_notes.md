# Release notes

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
