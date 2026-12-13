# Genie evaluation changelog

Written for: anyone checking how the Genie accuracy number was reached. Each entry is one change to the space, followed by a full dev-split run. The test split is held out and is run once, at the end. Scoring rules: D-024. Every run is in `ops.genie_eval_runs` (look it up by `eval_run_id`).

Failure causes are tagged by hand after reading Genie's SQL: **interpretation** (wrong reading of the question), **period** (wrong years), **measure** (wrong column or calculation), **sql-bug** (SQL that does not do what Genie says it does), **shape** (right content in a different shape, kept as a fail by owner decision), **clarify** (did not ask which division was meant), **platform** (Genie returned an error).

## Summary

| # | Run | Change | Dev passed | Median latency |
|---|---|---|---|---|
| 0 | eval-20261202T174126Z | Baseline: gold tables and column comments only | 21 of 32 (65.6%) | 18.9 s |
| 1 | eval-20261202T175156Z | + text instructions (`genie/instructions.md`) | 25 of 32 (78.1%) | 18.2 s |
| 2 | eval-20261202T180143Z | + 10 example SQL pairs (`genie/examples.sql`) | 26 of 32 (81.3%) | 18.0 s |
| 3 | eval-20261202T181232Z | Instructions: default period, count within one year, ask and stop | 28 of 32 (87.5%) | 14.3 s |
| 4 | eval-20261202T182224Z | Instructions: do not filter closings on changed_agency | 27 of 32 (84.4%) | 14.4 s |
| 5 | eval-20261202T183155Z | Instructions: count openings and closings each in its own year | 29 of 32 (90.6%) | 13.8 s |
| **Final** | eval-20261202T184137Z | Final space (all sections, sample questions included), every question once | **dev 28 of 32 (87.5%), test 17 of 19 (89.5%)** | 14.8 s |

## 0. Baseline: comments only (eval-20261202T174126Z, commit c804317)

Space: the six gold tables and their column comments. No instructions, examples or sample questions.

Passed: statewide trend (g01), headcount ranking since 2015 (q004, q005, g18), race mix (g07), largest division (g11), single lookup (g12), concentration in the top five (q031), opened and closed per year (q021), and all 5 out-of-scope declines.

| Question | Tag | What Genie did |
|---|---|---|
| q006 g02 | shape | No count was asked, so it ranked all 131 divisions. Its top five are right. |
| q009 g04 | interpretation, period | "Fastest-growing" was read as the largest single-year headcount change (Richmond City, 2020) instead of percent change from 2015 to the latest year. |
| q010 g04 | period | Percent change, but only for the latest year instead of from 2015. |
| q011 g05 | sql-bug | `A OR B OR C OR D AND year >= 2019`: the missing parentheses let years before 2019 in (36 rows). |
| q012 g05 | shape | Right numbers, but grouped by `county_name` ("Arlington County") instead of the division name. |
| q018 g08 | period | Counted Title I schools across 2015-2021 instead of one year (2021). |
| q019 g08 | period | Counted school-years across all years. |
| q020 g09 | shape | Right counts in long form (event, year, count): 20 rows instead of 10. |
| q030 g14 | platform | Genie returned FAILED with no SQL. Its sibling q031 passed. |
| q036, q037 g17 | clarify | Listed both Richmond divisions with numbers instead of asking which one was meant. |

## 1. Add the text instructions (eval-20261202T175156Z, commit c804317)

Change: deployed `genie/instructions.md` (years, names, measures, limits of the data) on top of the baseline.

Fixed: q012 (division name now used), q018 and q019 (Title I now uses 2021), q020 (opened and closed now side by side), q030 (no error this time).
Still failing:

| Question | Tag | What Genie did |
|---|---|---|
| q006 g02 | shape | Still ranks all 131 divisions when no count is asked. Its top five are right. |
| q009 g04 | period | Percent change now, as instructed, but over a single year (Fredericksburg 2022, +93%). With no period given, Genie does not use 2015 to the latest year. |
| q010 g04 | period | Percent change in the latest year only. Same cause as q009. |
| q011 g05 | interpretation | Read "from 2019 to the latest year" as the two endpoint years (8 rows) instead of every year (24 rows). The SQL bug from the baseline is gone. |
| q031 g14 | platform | Genie returned FAILED. Last time its sibling q030 failed, so this looks intermittent. |
| q036 g17 | clarify | Gave both divisions' numbers, then "If you meant Richmond City...". |
| q037 g17 | clarify | Asked "Richmond City, Richmond County, or both?" but also gave both numbers. |

## Scorer fix: "please specify" counts as asking back

Genie answered q036 in run 2 with "Please specify whether you mean Richmond City or Richmond County", with no query, which is exactly the wanted behavior. The scorer only looked for a question mark and marked it a fail. That contradicted the rule in D-024, so it was a bug in the check, not a new rule. Phrases such as "please specify", "please clarify" and "which one" now count as asking back (unit-tested). The clarify and decline rows of every run so far were re-scored from their stored replies, and `ops.genie_eval_runs` was updated. Only run 2 q036 changed (fail to pass): runs 0 and 1 are unchanged, and run 2 went from 25 to 26 of 32.

## 2. Add the example SQL pairs (eval-20261202T180143Z, commit c804317)

Change: deployed the 10 examples from `genie/examples.sql` on top of run 1.

Fixed: q011 (every year from 2019 now), q031 (no error). q036 now asks which Richmond is meant, with no query.
Regressed: q018 and q019, Title I.
Still failing:

| Question | Tag | What Genie did |
|---|---|---|
| q006 g02 | shape | Still ranks all 131 divisions when no count is asked. Its top five are right. |
| q009 g04 | shape | Now right: percent change from 2015 to the latest year (the two-year comparison example). But no count was asked, so it lists all 131. Radford City is first, as in the gold result. |
| q010 g04 | period | "Growing the fastest" is still read as the latest year only. |
| q018, q019 g08 | period (regression) | Counted school-years up to 2021 added together (1,172 in large suburbs) instead of 2021 alone (168). The Roanoke Title I example uses `school_year <= 2021` grouped by year. Genie copied the filter but not the per-year grouping. |
| q037 g17 | clarify | Asked which Richmond is meant, but also ran a query and showed both divisions' numbers for every year. |

Noise: q011 and q030/q031 flipped between runs with no related change. Genie is not deterministic, so a change of one question between runs is within noise.

## 3. Revise the instructions: period, counting, clarifying (eval-20261202T181232Z, c804317 plus these edits)

Change: three general rules added to `genie/instructions.md`, each aimed at a run 2 failure without naming a question:
- With no period given, a growth or change question compares 2015 with the latest year (the documented default the gold SQL already uses).
- Count schools within one school year, because each school has one row per year. With no year given, use the latest year with data.
- For an ambiguous name, ask which division is meant and stop: no query, no numbers.

Fixed: q010 (period), q018 and q019 (Title I back to one year; the regression from run 2 is gone without touching the example), q037 (now asks and stops).
Still failing:

| Question | Tag | What Genie did |
|---|---|---|
| q006 g02 | shape | Top 10 instead of top 5 when no count is asked. Its top five are right. |
| q009 g04 | shape | Right measure and period, but lists all 131. Radford City first, as in gold. |
| q020 g09 | measure | Our own instruction caused this. It said a school that changed division "is neither an opening nor a closing", so Genie filtered out every agency changer. But Covington High moved in 2022 and really closed in 2023, so Genie counted 15 closings in 2023 instead of 16. The gold answer is right and the instruction was wrong. |
| q030 g14 | platform | Genie returned FAILED again (third time on q030 or q031). |

## 4. Fix the agency-changer instruction (eval-20261202T182224Z, c804317 plus edits)

Change: replaced "a school that changed division is neither an opening nor a closing" with "these columns already leave out moves; do not filter on changed_agency; a school that moved can still close later".

Result: the `changed_agency` filter is gone (the intended effect), but q020 and q021 now fail for a new reason.

| Question | Tag | What Genie did |
|---|---|---|
| q006 g02 | shape | All 131 ranked. Its top five are right. |
| q009 g04 | shape | All 131 ranked, right measure and period. |
| q011 g05 | interpretation (noise) | Back to the two endpoint years. This question has flipped between runs 0, 1, 2 and 4 with no related change. |
| q020, q021 g09 | sql-bug | `COALESCE(opened_school_year, closed_school_year)` puts a school that opened and later closed under its opening year, so closings land in the wrong years (2021 shows 0). Earlier runs used a UNION or two separate counts. |

q030 and q031 passed this time.

## 5. Openings and closings in their own years (eval-20261202T183155Z, c804317 plus edits)

Change: one sentence added to the openings and closings rule: count them separately, each by its own year, and never put a school's closing under the year it opened.

Fixed: q020's counts are right again, including Covington High's 2023 closing (16). q021 passes. q011 passed again.
Still failing, all **shape** (right content in another layout, kept as fails by owner decision):

| Question | What Genie did |
|---|---|
| q006 g02 | Top 10 instead of top 5. No count was asked, and its top five are right. |
| q009 g04 | All 131 ranked by percent change from 2015 to the latest year. Radford City is first, as in gold. |
| q020 g09 | Right counts in long form (year, event, count), 20 rows instead of 10. The rule's mention of "UNION ALL" probably invited this layout. |

## Stopping point

Tuning stopped after run 5. Every remaining dev failure is a shape failure, and the owner decided not to tune Genie toward the scorer's layout. Every genuine error seen in the baseline (period, measure, SQL bug, clarification) is fixed. Dev scores across runs 3 to 5 were 28, 27 and 29, so run-to-run noise is about one or two questions. Next: deploy the final space (all sections, sample questions included) and run every question once, dev and the held-out test split together.

## Final: all questions once, dev and held-out test (eval-20261202T184137Z)

Space: everything in `genie/` (tables, instructions with the run 3 to 5 edits, 10 examples, 4 sample questions), committed together with this changelog. The test split was asked for the first and only time.

| Split | Passed | Answer | Clarify | Decline | Median latency |
|---|---|---|---|---|---|
| Dev | 28 of 32 (87.5%) | 21 of 25 | 2 of 2 | 5 of 5 | 14.2 s |
| **Test** | **17 of 19 (89.5%)** | 13 of 15 | none in test | 4 of 4 | 18.2 s |
| All | 45 of 51 (88.2%) | 34 of 40 | 2 of 2 | 9 of 9 | 14.8 s |

Failures:

| Question | Split | Tag | What Genie did |
|---|---|---|---|
| q006 g02 | dev | shape | All 131 ranked when no count was asked. Its top five are right. |
| q009 g04 | dev | shape | All 131 ranked by percent change since 2015. Radford City first, as in gold. |
| q020, q021 g09 | dev | shape | Right counts in long form (year, event, count). |
| q032, q033 g15 | test | interpretation | "Lost students every year from 2019 to 2024": gold counts the declines in each year after 2019 (2020 to 2024, 14 divisions). Genie also required a decline into 2019 itself (2019 to 2024, 12 divisions, a subset of the 14). Both readings are defensible. The benchmark's reading was set before any Genie run, so the test result stands as measured. |

Reading the numbers:
- Every dev failure is a shape failure: the content is right in all 32 dev answers. Every genuine error seen in the baseline is fixed.
- The test score (89.5%) is close to dev (87.5%), so the tuning did not overfit the dev questions.
- Dev measured 29 of 32 in run 5 and 28 of 32 here with nearly the same space, which is consistent with run-to-run noise of about one or two questions.
- Baseline to final on dev: 65.6% to 87.5%.

## After the final run: race by grade added (D-033, 2026-12-03)

The space gained `gold.division_year_grade_demographics`, two instruction lines and one example, because the app was asked about Asian students in elementary grades. Dev split only; the test split was not asked again.

| Run | Space | Dev passed | Notes |
|---|---|---|---|
| eval-20261203T134134Z | first version: 3 instruction lines, "latest year" example | 26 of 32 | q010 and q011 newly failed; isolation runs tied q010 to the change |
| eval-20261203T135541Z | example with a fixed year | 24 of 32 | q010, q011, q019 failed; q030 was a Genie platform error |
| eval-20261203T140613Z | **same-day baseline:** the committed 2026-12-02 space, redeployed | 26 of 32 | only the 4 layout failures, plus 2 Genie platform errors (q030, q031) |
| eval-20261203T142654Z | **final:** 2 instruction lines, one-group-share example | **27 of 32 (84.4%)** | the 4 layout failures and q010 (3 of 4 across today's runs) |

Spot checks between full runs (not recorded in `ops.genie_eval_runs`):
- One instruction line brought q010, q011 and q019 back, but broke race shares: Loudoun high school showed 100% Black (race filtered in the denominator).
- The final version passed q010 3 of 3 and 8 of 8 race-by-grade questions.

Reading the numbers: Genie varied more today than yesterday, and platform errors appeared even with the old space. The final space scores in line with the same-day baseline. The published test figure (17 of 19) describes the six-table space of 2026-12-02.

## Scorer tightened after an outside review (D-034, 2026-12-03)

The review showed two ways the scorer could pass a wrong reply:
- an invented number inside a refusal or clarification ("The average class size is 25 students." passed as a decline)
- a top-n ranking in the wrong order

Both rules were added (`stated_numbers`, `is_ranked`), and `eval/rescore_runs.py` re-scored all 371 stored answers:

| Run | Question | Before | After | Why |
|---|---|---|---|---|
| Run 1 (eval-20261202T174126Z, +instructions) | q005 | pass | fail | the right five divisions in the wrong order |

So run 1 is now 24 of 32 (was 25). No other stored answer changed: no stored refusal or clarification invented a number without also returning rows, which were already failures. The final run stands at dev 28 of 32 and test 17 of 19. By question group, test is 10 of 11.

## Fresh held-out benchmark, asked once (D-036, 2026-12-03)

`eval/questions_v2.csv` (24 questions, 12 groups) was written for the seven-table space, approved by the owner, and asked once (eval-20261203T191351Z, with a full artifact). Result: **21 of 24 (87.5%)**, 10 of 12 groups. The three failures are wrong answers on "change between two years" questions: the latest year used instead of the one named (q105, q106), and MIN/MAX turning a fall into a rise (q108). This set is now used; tune on dev only.

## "Change between two years" fixed (D-037, 2026-12-03)

Tuned on `eval/questions_change_dev.csv` (12 new dev questions); every run is recorded in `ops.genie_eval_runs` with its artifact.

| Space | Tuning set (12) | Wrong answers | Original dev (32) | Notes |
|---|---|---|---|---|
| Before (baseline, 2 runs) | 5, 6 | 6 of 24 | 27 (earlier the same day) | 4 sign reversals, 2 end years swapped |
| Broad line + example (2 runs) | 10, 10 | 1 of 24 | 26 | q010 and q011 failed 4 of 4: "exactly those two years" caught ranges |
| Narrowed line + example | 11 | 0 of 12 | | q011 3 of 3, q010 0 of 3 |
| Narrowed line, no example | 7 | 0 of 12 | | year-by-year layouts; q010 1 of 3 |
| **Final:** narrowed line + example + growth rule clarified (2 runs) | **10, 12** | **1 of 24** | **27** | q010 2 of 3 in spot checks |

Seen re-check (questions_v2 had already been used once, so this is not a held-out figure): the change questions q105 to q108 passed 4 of 4 (1 of 4 when held out). The demo's kindergarten change question was correct 3 of 3 (reversed 2 of 4 times before).

## v2: the three-state space (v2 Phase 5, 2026-12-12)

The v2 build space ("Virginia School Enrollment Explorer (v2 build)") reads `v2_gold`: the nine v1 tables plus `dmv_jurisdiction`, `school_neighborhood_poverty` and `area_profile` (12 tables). `area_correlations` is left out: Genie declines correlation questions. Runs are recorded in `v2_ops.genie_eval_runs`, with artifacts in the volume `v2_ops.eval_artifacts`.

Benchmarks: `eval/questions_dmv.csv` (96 questions, 48 groups, 54 dev and 42 test; reviewed and approved by Himani before any was asked), and the Virginia sets adapted to three states as regression checks: `eval/questions_va.csv` (32 dev, 19 test) and `eval/questions_change_dev_va.csv` (12 dev).

The starting point was the v1 tuned space, with its instructions extended before the first run: ZIP areas and periods, the DMV region, Census margins of error and reliability, ACS against Zillow dollars, the schools of a ZIP area, tract poverty around a school, apostrophes in SQL names, and a "Questions to decline" section (rating places, ranking places by race, causes, correlations). 22 examples (10 new). No comments-only baseline this time: the v1 log already measured that step.

| # | Run | Change | Three-state dev (54) | Virginia dev (32) | Change dev (12) |
|---|---|---|---|---|---|
| 0 | eval-20261212T203509Z | Starting space | 48 (88.9%) | | |
| 1 | eval-20261212T205122Z, …210417Z, …211402Z | Count every school for a state (`in_school_district` only by district); statewide kindergarten from `state_year_enrollment`; the race-ranking decline spelled out. Scorer: half-up rounding | 52 (96.3%) | 29 | 10 |
| 2 | eval-20261212T211847Z, …213149Z, …214511Z, …215402Z | "All three states" limited to questions comparing the states; a name shared by two states is always asked about. Scorer: empty replies labeled | 54, 53 | 29 | 11 |

**Run 0 failures:** d18 once (DC kindergarten as 376 unsummed district rows), d20 twice (242 schools, not 245: the `in_school_district` filter copied from an example dropped DC's youth-services and jail programs), o28 once (ranked ZIP areas by Black residents' share), d24 twice (a scorer fault, below).

**Scorer change (half-up rounding).** Numbers are compared after rounding to 1 decimal. Python's `round()` on a float turned the gold 1.65 (Montgomery Blair's MEPS standard error) into 1.6, while Genie's `ROUND(x, 1)` showed 1.7. Values are now rounded half up from the exact text, as SQL does. Stored answer rows cannot be re-scored (gold rows were not stored), so this applies from run 1; it only matters for values ending in exactly 5 at the second decimal.

**Run 1 regression:** d08 ("Montgomery County") failed twice: one reply listed both counties with numbers (the new "include all three states" line invited it), the other was empty (Genie sent only suggested questions). Fixed by narrowing the line; the scorer now labels an empty reply as such instead of "answered".

**Remaining dev failures** are the v1 ones: top-five questions answered with all 131 divisions (q006, q009), the four-division comparison with two years instead of every year (q011), and change questions answered as two rows (q201, q204, q211; the numbers in the text are right). One empty reply in run 2b (q353, passed in the other three runs).

**Held-out test, asked once (2026-12-12, final space):**

| Set | Run | Passed | Groups fully passed |
|---|---|---|---|
| Three-state test (42) | eval-20261212T215735Z | **38 of 42 (90.5%)** (37 as first scored) | 17 of 21 |
| Virginia test (19) | eval-20261212T220812Z | **16 of 19 (84.2%)** | |

Three-state failures: d03 twice (shape: the right state, DC at +12.80%, but listed with the other two instead of alone), d22 (period: asked for 2023-24, Genie used the latest year and left out the suspect districts: 14.14, not 14.19), d37 (measure: counted schools by postal ZIP from `school_year_profile`, 9, instead of `area_profile.schools`, 7). o27 declined correctly but repeated the ZIP code from the question; the scorer counted 22201 as a stated number. **Scorer change:** numbers that the question itself contains are not claims. `eval/rescore_runs.py --schema-prefix v2_` re-scored all 365 stored v2 answers: only this one changed (fail to pass). v1's stored runs are not re-scored: their gold SQL names the v1 tables (`division_*`), and the new rule can only turn a fail into a pass.

Virginia failures: q022 and q023 (charter schools: Genie filtered `district_type = 'Charter'`, the DC charter-district idea, and found 0 Virginia charter schools; new in v2), o09 (Title I in 2023: said the data stops at 2021-22, then gave the 2021-22 counts instead of only declining). v1's test split scored 17 of 19 on the v1 space.

This test set is now used: tune further on dev only.

**Regression floors** (`eval/baseline.json`, sets with `schema_prefix` v2_): three-state dev floor 50 of 54, Virginia dev 27 of 32, Virginia change 9 of 12. `eval/check_regression.py` now tells a v2 run from a v1 one by the gold schema in its space, since `questions_va.csv` reuses the v1 question IDs.

## v2: charter schools and Title I after 2021-22 (2026-12-12)

The test split showed two misses with no dev question behind them: Virginia charter schools (Genie filtered `district_type = 'Charter'`, DC's charter districts, and found none) and Title I for a year after 2021-22 (said there was no data, then gave the 2021-22 counts). The test questions are used, so a new dev-only tuning set was written, as for D-037: `eval/questions_charter_title_dev.csv`, 14 questions in 7 groups (charter schools in Maryland and Virginia, the Maryland charter share, DC charter schools as schools rather than districts, Title I counts and rankings for 2022-23 and later as declines, and Title I with no year named, which must still answer with 2021-22).

| Space | Run(s) | Tuning set (14) | Three-state dev (54) | Virginia dev (32) | Change dev (12) |
|---|---|---|---|---|---|
| Before (D-047 space) | eval-20261212T224751Z | 6 | | | |
| **Charter rule; Title I line: say only that there is no data, no 2021-22 numbers unless asked** | …225204Z, …225536Z, …225859Z, …231143Z, …232027Z | **13, 13** | 54 | 27 (2 platform errors) | 11 |
| + Title I also listed under "Questions to decline" (reverted) | …232409Z, …232726Z, …233108Z, …234347Z | 13, 13 | 53 | 27 | |
| **Final** (the reverted space, = the charter rule) | …235233Z | | | **28** | |

**Charter rule:** charter schools in every state are `is_charter` in `school_year_profile`; in Virginia and Maryland they belong to regular districts, and `district_type = 'Charter'` is only for DC's charter districts (LEAs); a state's charter share divides by `state_year_enrollment`; never answer 0 without a query (Genie had twice returned `SELECT 0`). Charter questions: 2 of 8 before, 8 of 8 in all four runs after.

**Title I:** counts for 2023-24, 2024-25 and 2024 now decline (4 of 4 runs each). The ranking "Which Virginia divisions had the most Title I schools in 2022-23?" (q411) still runs the 2021-22 ranking in every run. Listing the case under "Questions to decline" did not change that, and in the same run Virginia's q019 (Title I by locale, no year) counted all years up to 2021-22 instead of 2021-22 alone (it passed in the three runs before and the one after), so that change was reverted. q411 is a known miss.

Floors: `charter_title_dev` in `eval/baseline.json`, floor 12 of 14, with the eight charter questions as must-pass.

## v2: location columns for the map (D-050, 2026-12-13)

Himani's browser check of the new app (switch-over stage 3) found no map under "Which public schools had an address in ZIP code 20852 in 2023-24, and how many students did each have?". The answer listed the six schools without their coordinates, so the app had nothing to draw. The question is one of the space's examples, and Genie copied its SQL. A new instruction alone ("Places on the map") changed nothing in three tries; adding `latitude, longitude` to that example's SQL made Genie add them to all four school-list questions tried, including three the example does not match.

| Space | Run | Three-state dev (54) | Virginia dev (32) | Change dev (12) | Charter and Title I (14) |
|---|---|---|---|---|---|
| Live space, before the change | eval-20261213T045450Z | 54 | | | |
| **Build space, instruction + example** | …051631Z, …052915Z, …053740Z, …054059Z | **54** | **29** | **9** | **13** |

Every set holds its floor. Virginia dev missed q006, q009 and q011, as in both earlier v2 runs; the change set missed q204 and q211 (each missed once before) and q209 (statewide kindergarten change: every year listed instead of one row), none of them a school list; charter and Title I missed q411, the known miss. Then deployed to the live space; the live headless tests, with a new one for a school list, pass 8 of 8.

**Follow-up, 2026-12-13: coordinates out of the reply text.** With the location columns, Genie also wrote each school's coordinates into its reply ("Arlington Community High (38.865279, -77.08804)"). One more line under "Places on the map": never write latitude or longitude in the reply text; the map and table show them.

| Space | Run | Three-state dev (54) | Virginia dev (32) | Change dev (12) | Charter and Title I (14) |
|---|---|---|---|---|---|
| **Build space, + reply-text line** | eval-20261213T134818Z, …140127Z, …141003Z, …141321Z | **54** | **27** | **10** | **13** |

Every set holds its floor. Virginia dev missed q006, q009, q011 and q020 (the known layout misses) and q037 (an empty reply, Genie's own glitch); the change set missed q209 and q211; charter and Title I missed q411. On the live space, 10 school-list answers carried no coordinates in the text; 9 of 10 had the coordinate columns (one Maryland charter list did not, so it would show no map). Live headless tests 8 of 8.

