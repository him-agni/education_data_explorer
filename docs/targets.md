# Targets

Written for: anyone judging whether the system is healthy. These are **goals the project holds itself to, not measurements**. The current measurement sits beside each one, with where it comes from. A target that is missed is a reason to act, not to change the target.

Free Edition offers no uptime guarantee and stops the app 24 hours after each start, so there is deliberately **no availability target** for the app.

## Answer quality

| Target | Current | Source |
|---|---|---|
| Held-out accuracy at least 80% on the current space | 21 of 24 (87.5%; 95% interval 69% to 96%) | fresh benchmark, D-036 |
| Original dev split: at least 25 of 32 (the regression floor) | 27 of 32 | `eval/baseline.json`, `eval/check_regression.py` |
| Every must-pass question passes (18 dev questions that have never failed) | 18 of 18 | same |
| Questions outside the data are declined, never answered: 100% | 13 of 13 across both benchmarks | evaluation report |
| Ambiguous names get a question back, never a guess: 100% | 4 of 4 (Richmond, Franklin) | evaluation report |
| "Change between two years": at most 1 wrong answer in 24 | 1 in 24 | `eval/questions_change_dev.csv`, D-037 |

## Speed

| Target | Current | Source |
|---|---|---|
| Median answer time at most 20 s | 14.4 s | 390 answers in the 2026-12-03 runs |
| 95th percentile at most 45 s | 20.6 s (slowest 27.0 s) | same |
| No answer cut off by the app's 120 s limit in a benchmark run | 0 since 2026-12-02 | `ops.genie_eval_runs` |

## Data

| Target | Current | Source |
|---|---|---|
| Every data-quality rule passes before gold is published: 100% | 53 of 53 | `ops.dq_results`, D-035 |
| Statewide totals within 1% of the Virginia Department of Education | 0.08% to 0.59%, 2019 to 2024 | data dictionary |
| Rows silently dropped: 0 (every rejected row is quarantined with a reason) | 0 | `silver.quarantine`, balance rules |
| Statewide totals match Urban's published totals for every loaded year | 10 of 10 (2026-12-04) | monthly `source` task (D-039) |
| A new Urban school year is noticed within a month of release | checked on the 1st of each month | monthly `source` task (D-039) |

## Operations and security

| Target | Current | Source |
|---|---|---|
| The daily maintenance job succeeds within 26 hours of its last run | yes (smoke-test heartbeat) | `scripts/smoke_test.py` |
| Grants that differ from `grants.sql`: 0 missing, 0 extra | 0 and 0, on 64 objects | daily `check_grants` task |
| App events kept longer than 90 days: 0 | 0 | `monitor.app_events_past_retention` |
| Known vulnerabilities in pinned dependencies: 0 | 0 | pip-audit in CI |
| Secrets in git history: 0 | 0 | gitleaks in CI |
| Rebuild from nothing, following the runbook: under 30 minutes | 12 minutes (D-028) | rebuild rehearsal |
| Cost per Genie answer at list price: under $0.02 | $0.008 (439 answers, 2026-12-03) | `scripts/cost_report.py` |
| Thumbs-down ratings: under 20% of ratings, each one reviewed monthly | 0 of 8 (31 days to 2026-12-04) | `scripts/feedback_review.py` |
