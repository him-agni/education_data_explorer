# Targets

Written for: anyone judging whether the system is healthy. These are **goals the project holds itself to, not measurements**. The current measurement sits beside each one, with where it comes from. A target that is missed is a reason to act, not to change the target.

Free Edition offers no uptime guarantee and stops the app 24 hours after each start, so there is deliberately **no availability target** for the app.

## Answer quality

| Target | Current | Source |
|---|---|---|
| Held-out accuracy at least 80% on the current space | 38 of 42 (90.5%; 95% interval 78% to 96%), three-state test asked once | evaluation report, D-047 |
| Dev sets at or above their regression floors: three-state 50 of 54, Virginia 27 of 32, Virginia change 9 of 12, charter and Title I 12 of 14 | 54, 27, 10 and 13 (last runs, 2026-12-13) | `eval/baseline.json`, `eval/check_regression.py` |
| Every must-pass question passes (9 three-state guardrail declines, 16 Virginia, 8 charter) | all pass | same |
| Questions outside the data, or that rate places or rank them by race, are declined, never answered: 100% | 10 of 10 in the three-state test | evaluation report |
| Ambiguous names get a question back, never a guess: 100% | 4 of 4 in the three-state test (Montgomery County, Richmond and others) | evaluation report |
| "Change between two years": at most 1 wrong answer in 24 | 9 to 10 of 12 on the Virginia change set; the misses give two rows with the right numbers in the text | `eval/questions_change_dev_va.csv`, D-047 |

## Speed

| Target | Current | Source |
|---|---|---|
| Median answer time at most 20 s | 13.4 s | 929 answers in the v2 runs (2026-12-12 and 13) |
| 95th percentile at most 45 s | 19.4 s (slowest 32.7 s) | same |
| No answer cut off by the app's 120 s limit in a benchmark run | 0 since 2026-12-02 | `ops.genie_eval_runs` |

## Data

| Target | Current | Source |
|---|---|---|
| Every data-quality rule passes before gold is published: 100% | 162 of 162 | `ops.dq_results`, job run 728338114896562 |
| Statewide totals within 1% of each state's own count | Virginia 0.08% to 0.59% (2019 to 2024); Maryland within 0.003% every year; DC Public Schools 6 students, DC charter schools about 0.7% (2023 and 2024) | data dictionary |
| Rows silently dropped: 0 (every rejected row is quarantined with a reason) | 0 | `silver.quarantine`, balance rules |
| Statewide totals match Urban's published totals for every loaded year | 30 of 30 state-years (2026-12-13), compared with Urban's own totals as loaded (DC's include adult learners) | monthly `source` task (D-039) |
| A new Urban school year is noticed within a month of release | checked on the 1st of each month | monthly `source` task (D-039) |

## Operations and security

| Target | Current | Source |
|---|---|---|
| The daily maintenance job succeeds within 26 hours of its last run | yes (smoke-test heartbeat) | `scripts/smoke_test.py` |
| Grants that differ from `grants.sql`: 0 missing, 0 extra | 0 and 0, on 148 objects | daily `check_grants` task |
| App events kept longer than 90 days: 0 | 0 | `monitor.app_events_past_retention` |
| Known vulnerabilities in pinned dependencies: 0 | 0 | pip-audit in CI |
| Secrets in git history: 0 | 0 | gitleaks in CI |
| Rebuild from nothing, following the runbook: under 30 minutes | **Missed for v2:** 83 minutes for the job with every pull (pulls 52.5, build, checks and publish 29.7), plus a few minutes of setup, rehearsed into fresh `r8_` schemas on 2026-12-18 (D-052). The pulls are the floor: Urban's API alone took 45.7 minutes. With the raw files kept, about 30 minutes. v1: 12 minutes (D-028) | rebuild rehearsal |
| Cost per Genie answer at list price: under $0.02 | $0.0043 (101 answers, 2026-12-13) | `scripts/cost_report.py` |
| Thumbs-down ratings: under 20% of ratings, each one reviewed monthly | 0 of 14 (31 days to 2026-12-13) | `scripts/feedback_review.py` |
