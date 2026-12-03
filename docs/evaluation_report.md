# Evaluation report: how accurate is the Genie interface?

Written for: technical readers (data engineers, analysts, reviewers) who want to judge whether the accuracy claim can be trusted, and how it was measured. Every number here can be traced to `ops.genie_eval_runs` and `docs/eval/changelog.md`.

## Summary

Measured on 2026-12-02, on the six-table space of that day (for the current seven-table space, see the fresh benchmark below: 21 of 24). The Databricks Genie space answered **17 of 19 held-out test questions (89.5%)** about Virginia public school enrollment correctly. It answered **28 of 32 dev questions (87.5%)**, up from **65.6%** with table comments alone, over five logged tuning changes. It declined **9 of 9** questions the data cannot answer, and asked which division was meant **2 of 2** times when a name was ambiguous. The median answer took **14.8 seconds**.

The test set is small. A 95% confidence interval on 17 of 19 runs from about **69% to 97%**, so the honest claim is "high accuracy, measured carefully", not a precise rate. The 19 test questions are phrasings of 11 underlying questions, so they are not 19 independent trials: **10 of 11 groups** pass in every phrasing (62% to 98%). The scoring is strict about layout (the right numbers in another shape count as wrong). But an outside review (2026-12-03) showed it could also pass some wrong replies: an invented number inside a refusal, and a ranking in the wrong order. Those rules were tightened and all 371 stored answers re-scored. One early tuning answer changed, and the final run did not. So the figures are what this scorer measures, neither a lower nor an upper bound.

| | Passed | 95% interval (Wilson) |
|---|---|---|
| **Test (held out, asked once)** | **17 of 19 (89.5%)** | 69% to 97% |
| Dev (used for tuning), final space | 28 of 32 (87.5%) | 72% to 95% |
| All 51 questions, final space | 45 of 51 (88.2%) | 77% to 94% |
| Test, by question group (every phrasing passes) | 10 of 11 | 62% to 98% |
| Dev, by question group | 14 of 17 | 59% to 94% |

## Fresh held-out benchmark for the seven-table space (2026-12-03, D-036)

After race by grade was added (D-033), the space had changed since the 2026-12-02 measurement, and the first test split had been used. So a second benchmark was written for the current space: `eval/questions_v2.csv`, 24 questions in 12 groups.
- Each gold query was run and checked before any question was asked.
- The owner approved the set, and it was asked once.

| | Passed | 95% interval (Wilson) |
|---|---|---|
| **All 24 questions** | **21 of 24 (87.5%)** | 69% to 96% |
| By group (every phrasing passes) | 10 of 12 | 55% to 95% |
| Answer questions | 15 of 18 | 61% to 94% |
| Clarify ("Franklin") and decline (SAT scores, a forecast) | 6 of 6 | |

**Every failure was a wrong answer, and all three were "change between two years" questions:**

| Question | What Genie did |
|---|---|
| q105, q106: Henrico, "from 2016-17 to 2023-24" | Used 2024-25, the latest year, as the end year, even labelling the column 2023-24: −510 instead of −962 |
| q108: Norfolk grade 1, "from 2017-18 to 2022-23" | Took MIN and MAX of the two values as start and end, turning a fall of 363 into a rise of 363 |

The same two mistakes appeared while recording the demo: a reversed statewide kindergarten trend in 2 of 4 tries. Race by grade, the ordered top-3 ranking, the grade-band trend, counts, the clarification and the declines all passed.

**Fixed afterwards (D-037),** tuned on 12 new dev questions. Wrong answers on those questions fell from 6 in 24 to 1 in 24, and the original dev split held at 27 of 32. A seen re-check of q105 to q108 passed 4 of 4. That is evidence the fix works, not a held-out score: this set had already been used. The 21 of 24 above stays the measured held-out figure.

## What was evaluated

- **System:** one Genie space over six gold tables (Databricks Free Edition, 2X-Small serverless SQL warehouse). The space holds the tables and their column comments, text instructions, 10 example question-and-SQL pairs and 4 sample questions, all defined in the repo (`genie/`, D-023).
- **Data:** Virginia public school fall membership, 2015-16 to 2024-25, from the NCES Common Core of Data via the Urban Institute. The gold tables pass 48 data-quality rules and reconcile with VDOE's own figures to within 0.08% to 0.59% (data dictionary).
- **Interface:** the Genie Conversation API, which the app also uses. Each question is asked in a new conversation, with no follow-ups.

## The benchmark

`eval/questions.csv` holds **51 questions in 28 groups**. A group is one underlying question with 2 to 3 phrasings.
- **18 answerable groups**, each with a gold SQL query that defines the correct result. Ten come from the project's original seed questions, and eight were added to cover lookups, concentration, grade-level and multi-year patterns. They span lookup, ranking, trend, comparison, derived measures and edge cases.
- **1 "ask to clarify" group:** "Richmond" is two divisions, Richmond City and Richmond County.
- **9 "decline" groups:** test scores, spending, salaries, ratios, graduation, forecasts, another state, English learners, and Title I for a year with no Title I data.

Safeguards against an inflated number:
- **The gold SQL was written before Genie existed** (Phase 4), and the owner reviewed every group before any Genie run (D-018, D-019).
- **The split is by group**, so phrasings of one question are always on the same side: 32 dev questions and 19 test (37%). Tuning on one phrasing cannot leak into its test sibling.
- **The test split was asked once,** on the final space. The harness refuses to run it without an explicit `--final` flag.
- **No benchmark question or gold SQL is in the space.** A check in `scripts/genie_space.py` and a unit test enforce this. The examples use divisions and years the benchmark never asks about. One drafted instruction was removed because it mirrored a test question's wording.

## How answers were scored

Scoring is done by pure, unit-tested functions in `eval/run_eval.py` (rules in D-024):
- **Answer questions:** Genie's result must have the same number of rows as the gold result, and every required column must appear in it with the same values, row by row. Row order, column names and extra columns do not matter. Numbers are compared at one decimal, and the label "2019-20" equals 2019. Ranking and "which" questions require only the names, because the right set of names can only come from the right measure. Other questions require their value columns (`eval/required_columns.json`).
- **Top-n rankings** ("which five divisions…", groups g02, g03, g04) must also come in the gold order (added 2026-12-03, D-034).
- **Clarify:** passes when Genie asks a question back, returns no numbers and states none in its text (years and school-year labels aside).
- **Decline:** passes when Genie runs no SQL, or its SQL returns nothing, and its text states no numbers other than years. A returned number, such as "0 Title I schools in 2023", counts as answering, and so does "The average class size is 25 students." (D-034).
- **Strict layout (owner decision):** three baseline answers had the right content in another shape:
  - a ranked list of all 131 divisions, when no count was asked
  - county names instead of division names
  - long rows instead of wide

  The scorer was not relaxed after seeing results, and Genie was not tuned toward the scorer's layout.
- **One scorer bug was found and corrected.** "Please specify whether you mean Richmond City or Richmond County" was first scored a fail, because the check looked only for a question mark. That broke the written rule, so the check was fixed and every stored run was re-scored. One result changed: run 2, q036, fail to pass (logged in the changelog).
- **An outside review (2026-12-03) found two more gaps** and they were closed: a refusal or clarifying question could invent a number in its text, and rankings were compared without their order. `eval/rescore_runs.py` re-scored all 371 stored answers: run 1, q005 changed from pass to fail (the right five divisions in the wrong order). Nothing else changed, including the final run.

## Procedure

Tuning used the dev split only: first a baseline, then one change at a time, each followed by a full dev run.

| Run | Change | Dev passed |
|---|---|---|
| 0 | Baseline: gold tables and column comments only | 21 of 32 (65.6%) |
| 1 | + text instructions (years, names, measures, limits of the data) | 25 of 32 (78.1%) |
| 2 | + 10 example SQL pairs | 26 of 32 (81.3%) |
| 3 | Instructions: default period for growth, count schools within one year, ask about an ambiguous name and stop | 28 of 32 (87.5%) |
| 4 | Instructions: do not filter closings on division moves | 27 of 32 (84.4%) |
| 5 | Instructions: count openings and closings each in its own year | 29 of 32 (90.6%) |
| Final | All sections, sample questions included; every question asked once | dev 28 of 32, **test 17 of 19** |

Tuning stopped when every remaining dev failure was a layout difference, which the owner had ruled out tuning for (D-025). Dev scored 28, 27 and 29 in the last three runs, so run-to-run noise is about one or two questions.

## Results in detail

**By expected behaviour** (final run, all 51):

| Expected | Passed |
|---|---|
| Answer with data | 34 of 40 |
| Ask to clarify | 2 of 2 |
| Decline | 9 of 9 |

**By question category** (final run, all 51): lookup 8 of 8, out of scope 8 of 8, edge case 3 of 3, comparison 2 of 2, ranking 8 of 9, derived measure 8 of 10, trend 5 of 7, ambiguous 3 of 4. 24 of 28 groups passed in every phrasing.

**Latency** (sending the question to the finished reply, final run): median 14.8 s, 90th percentile 19.8 s, fastest 4.9 s. One answer of 51 took 152.9 s: test q007, which was answered correctly. In the app that question would have hit the two-minute limit and shown "Try again". Genie's own FAILED status appeared 3 times in the 246 questions asked across all evaluation runs, and never in the final run. The app retries once.

## Every failure in the final run

| Question | Split | Why it failed |
|---|---|---|
| q006 "Which school districts added the most students from 2015 to now?" | dev | **Layout.** No count was asked, so Genie ranked all 131 divisions. Its top five are the gold answer. |
| q009 "Which school divisions have the fastest-growing enrollment?" | dev | **Layout.** Right measure (percent change, 2015 to the latest year), all 131 ranked. Radford City is first, as in gold. |
| q020, q021 opened and closed per year | dev | **Layout.** Every count is right, given as (year, event, count) rows instead of one row per year. |
| q032, q033 "Which divisions lost students every year from 2019 to 2024?" | test | **Reading.** Gold counts a decline in each year after 2019 (2020 to 2024): 14 divisions. Genie also required a decline into 2019 itself: 12 divisions, all among the 14. Both readings are defensible. The benchmark's reading was fixed before any Genie run, so the result stands. |

So every dev answer had the right content, and the two test failures come from one ambiguous question.

## What moved the score, and lessons

- **Instructions did most of the work** (+4 questions). They fixed the Title I period, the division-versus-county naming and the layout of openings and closings.
- **Examples helped and hurt.** They taught the "compare two years" pattern (q009 became correct in content and q011 passed). But a Title I example with `school_year <= 2021` was copied without its per-year grouping, which broke two questions until a general "count within one year" rule fixed it.
- **An instruction can be confidently wrong.** "A school that changed division is neither an opening nor a closing" made Genie drop Covington High's real 2023 closing: it moved in 2022 and closed in 2023. The gold table was right. Rewriting the rule fixed it, and the same wording was later corrected in the gold column comments (D-030).
- **The scorer needs testing too.** Its one bug undercounted a correct answer. Unit tests for every scoring rule, plus re-scoring from stored replies, kept the history consistent.

## Limits of this evidence

- **Small test set.** 19 questions give a wide interval (69% to 97%). One flipped answer moves the test score by about 5 points.
- **One run per question.** Genie is not deterministic, and repeated runs would give a distribution, not a single number. The dev runs suggest noise of one or two questions in 32.
- **The builder wrote the benchmark.** The owner's review and the leak checks reduce, but do not remove, the risk that the questions favour the system's design.
- **Narrow domain.** These are questions about one state's enrollment tables. The result says nothing about open-ended analytics.
- **Measured on 2026-12-02.** Genie is a managed service, and model or platform updates can change its behaviour. The gold column comments were reworded after this measurement (D-030). The reported numbers are from the space as it was then.
- **The space changed after this measurement (D-033, 2026-12-03):** a seventh table (race by grade), two instruction lines and one example. Dev only: 27 of 32 on the new space, against 26 of 32 for the old space measured the same day. The test split was not asked again, so the test figure above belongs to the six-table space. See the changelog.

## Reproducing it

```bash
python scripts/genie_space.py check --live     # the space has no benchmark leaks; its examples run
python scripts/genie_space.py deploy           # deploy genie/ to the space
python eval/run_eval.py --label <what changed> --sections tables,instructions,examples,samples   # dev only
```

Each run writes one row per question to `ops.genie_eval_runs`: outcome, failure type, Genie's SQL, text and rows, and latency. Each row carries the git commit and the space sections it used. Since 2026-12-03 (D-035), each run also writes a full artifact (every reply with all its rows, and the deployed space as the API returns it) to `ops.eval_artifacts`. Every row records that artifact's SHA-256 and the deployed space's SHA-256. Runs before that keep 20 rows per answer. The test split has been used, so any later test run is a seen number, not a held-out one.
