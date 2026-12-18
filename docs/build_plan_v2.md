# Build plan v2: DMV School Explorer

Written for: Himani (project owner and sole builder). Approved on 2026-12-11.

This file is the v2 plan. The v1 plan stays in [`build_plan.md`](build_plan.md). For current status, open items and the next step, see [`handoff.md`](handoff.md). Where the build changes this plan, the change is noted inline as **Update** and points to the decision in [`decision_log.md`](decision_log.md).

## Status

| Phase | Status |
|---|---|
| 0. Feasibility and terms | Done 2026-12-11, approved by Himani. Gate met. Results in [`feasibility_v2.md`](feasibility_v2.md), decisions in D-040. |
| 1. Three states | Done 2026-12-11, approved by Himani. All rules pass (bronze 5, silver 25, gold 23), benchmark answers identical, outside checks done (D-041). |
| 2. School measures | Done 2026-12-11, approved by Himani. All rules pass (bronze 7, silver 36, gold 32), outside checks done (D-042). |
| 3. Neighborhood layer | Done and approved 2026-12-12, merged into main: step 1 (raw pulls) and step 2 (bronze, 20 rules pass with the geocoded schools) done 2026-12-11; step 3 (silver, 95 rules pass) done 2026-12-12 (D-043); step 4 (gold, 47 rules pass) done 2026-12-12 (D-044). |
| 4. Correlations and findings | Done (D-046), merged into main 2026-12-12: analysis plan (pairs chosen in advance) in `analysis_plan_v2.md`, approved by Himani 2026-12-12 (D-045); correlation script and `gold.area_correlations` (166 results), figures (`analysis/area_plots.py`, 24 PNGs in `docs/images/findings/`) and the `findings.md` draft done 2026-12-12. Approved by Himani 2026-12-12. |
| 5. Genie and evaluation | Done (D-047, D-048), approved by Himani and merged into main 2026-12-12. Benchmark approved by Himani before any question was asked: `eval/questions_dmv.csv` (96 questions) and the Virginia sets adapted to three states. Separate build space over `v2_gold` (live space and app untouched): 12 tables, neighborhood instructions and declines, 22 examples. Dev 48 to 54/53 of 54 over two changes; test asked once: three-state 38 of 42 (90.5%), Virginia 16 of 19. New floors in `eval/baseline.json`. Charter schools and Title I after 2021-22 tuned on a new dev-only set (D-048). |
| 6. App | Done (D-049, D-050), approved by Himani 2026-12-13. Part A 2026-12-12: rename, State/DMV picker, map, scope guard, credits. Part B, the switch-over (`docs/switchover_v2.md`), done 2026-12-12/13: v1 archived to `v1_gold`, v2 loaded into the live schemas, app `dmv-school-explorer` on the "DMV School Explorer" space, `enrollment-explorer` deleted. Smoke test, live headless tests 8 of 8, dev eval 54 of 54, Himani's browser check of the map. |
| 7. Docs, demo and v2.0.0 | Done and approved by Himani 2026-12-13, merged into main; the tag waits for the demo video (D-051): README, evaluation report v2, runbook, data dictionary, metrics, targets, demo (8 answers checked against gold, 7 screenshots), release notes. Fixed on the way: CI's SQL lint, the monthly Urban check for three states, two chart bugs. The tag now follows Phase 8 and the video. |
| 8. Polish and production | In progress (asked by Himani 2026-12-13, D-052). **A done:** sidebar, how-it-works strip, welcome with example questions in topic tabs, sources under every answer, a note on unreliable Census values. **B:** 24 recorded answers checked against gold and the public entry point `app/demo_app.py` done; approved by Himani and merged 2026-12-13; public demo live at https://educationdataexplorer.streamlit.app/. Three chart fixes found in the new answers. **C:** items 1-3 (reply-number check, gold published in one transaction, Census/geocoder/HRSA pulls in the job) approved by Himani and merged 2026-12-17; item 4, the rebuild rehearsal, done 2026-12-18 (83 minutes with every pull, tables identical to live; found and fixed published comments naming `gold_next`), approved by Himani and merged 2026-12-18; the Dependabot batch after `v2.0.0`. Then the video and the `v2.0.0` tag. |

### Phase 8: Polish and production (added 2026-12-13)

Asked by Himani after Phase 7, before the video and the `v2.0.0` tag:
- **A. A clearer app.** A layout a new visitor understands without help, like a guided chat: a sidebar saying what the app is, what it can answer and where the data comes from, with the scope picker and "About the data"; a "how it works" strip; a welcome message; example questions grouped by topic, including a question it asks back about and one it declines. Every answer names its sources (from the tables its SQL read), and Census values flagged "use with caution" or "unreliable" get a visible note.
- **B. A public demo link.** About 20-25 recorded answers (questions approved by Himani, each checked against gold), demo mode hosted publicly (Streamlit Community Cloud, deployed by Himani from GitHub), clearly labeled as recorded answers.
- **C. Production items.** The Census, geocoder and HRSA pulls inside the job; a check that numbers in Genie's reply text appear in its result; the v2 rebuild from nothing rehearsed; gold published in one step; the Dependabot updates as one batch.
- **Not planned:** row-level roles (the data is public, so they would be for show); a live public Genie endpoint (cost and abuse); a new front end.

## What v2 adds

v1 answers questions about Virginia school enrollment. v2 extends that to Maryland and DC, adds school measures (students per teacher, poverty), and adds a neighborhood layer (Census income, poverty, housing costs and race, Zillow home values) for every ZIP in the three states. It compares an early period with a late one. The app is renamed DMV School Explorer and gains a state/DMV picker and a map.

## Your decisions

Decided in the interview on 2026-12-10 and revised on 2026-12-11 (housing scope and analysis period).

| Topic | Decision |
|---|---|
| School data | All of VA, MD and DC, school years 2015-16 to 2024-25 |
| Housing data | All of VA, MD and DC, every ZIP. **Changed 2026-12-11** from the 23 DMV jurisdictions only. |
| DMV region | The 23 jurisdictions listed below, named in the README. They are a tag (`in_dmv_region`) used by the app's DMV option and by the DMV-only findings. They do not limit what is pulled. A ZIP is in the DMV region when most of its residents live in one of the 23. |
| Analysis period | 2015-16 to 2024-25, split into two periods that don't overlap. **Changed 2026-12-11** from one 2018-2022 snapshot. See the table below. |
| Audience and pace | Portfolio for DC-area jobs; 10-12 hours a week; no deadline |
| School poverty | Three measures with separate roles: MEPS is the main measure at school level; SAIPE is the full-decade trend for districts; tract poverty describes each school's neighborhood in both periods. Urban's MEPS data ends in 2022. **Update:** that is the 2022-23 school year, so the late period has MEPS for 3 of 5 school years (D-040). Lunch counts and direct certification are kept "as reported", with the CEP caveat, and never used for trends or correlations. |
| Teachers | Students per teacher, at district level only; never called "class size" |
| Neighborhood link | ZIP only |
| Census (ACS) fields | Income and poverty, housing costs, race and ethnicity, all with margins of error. Plus school neighborhood poverty: the ACS poverty rate of the census tract each school sits in, for each period. **Update:** this replaces NCES EDGE, which ended in 2021-22 (D-040). |
| Guardrails | Neutral facts. Decline "best neighborhood", "where to buy or live" and "safest" questions. |
| Districts | DC charter schools count as districts, with a `district_type` column. "Division" becomes "district", and "division" stays as a synonym in the column comments. |
| Genie | One space, with accuracy measured. Splitting it into two needs evidence. |
| Benchmark | About 80-100 questions, with a held-out test asked once. The Virginia sets become regression checks. |
| Findings | `docs/findings.md` |
| App | Renamed DMV School Explorer; a state/DMV picker; a map view; the demo re-recorded at the end |
| Git | One branch per phase, merged after your review. Commits by him-agni with no trailers. |

**The two periods:**

| Period | ACS 5-year | Zillow | School years |
|---|---|---|---|
| Early | 2015-2019 | average of monthly values, 2015-2019 | 2015-16 to 2019-20 |
| Late | 2020-2024 | average of monthly values, 2020-2024 | 2020-21 to 2024-25 |

ACS publishes ZIP-level figures only as 5-year estimates, and the Census Bureau advises against comparing 5-year periods that overlap. Two separate periods cover the whole decade and allow a fair "early against late" comparison.

**The 23 DMV jurisdictions:**
- **DC**
- **Maryland:** Montgomery, Prince George's, Frederick, Charles, Howard, Anne Arundel, Calvert, Baltimore County, Baltimore City
- **Virginia:** Arlington, Alexandria, Fairfax County, Fairfax City, Falls Church, Loudoun, Prince William, Manassas, Manassas Park, Stafford, Fauquier, Spotsylvania, Fredericksburg

## Traps found while planning

1. **County names repeat across states.** Montgomery, Washington and Frederick counties exist in both MD and VA. Prince George's County (MD) and Prince George County (VA) differ by one letter. Charles County (MD) is not Charles City County (VA). Genie must ask which state, the way it asks about Richmond now. These cases go into the benchmark.
2. **A ZIP code is not the same as a Census ZIP area.** Schools and Zillow use postal ZIPs, but the Census publishes ZIP Code Tabulation Areas (ZCTAs). PO-box ZIPs have no ZCTA. So we need a ZIP-to-ZCTA crosswalk. **Update:** from HRSA (UDS Mapper closed); 99.5% of school ZIPs match directly (D-040).
3. **ZIP areas were redrawn in 2020.** ACS 2015-2019 uses 2010 ZCTAs and ACS 2020-2024 uses 2020 ZCTAs. Comparing the periods needs the Census 2010-to-2020 ZCTA relationship file, and ZCTAs that split or merged are flagged. **Update:** the redraw is large and the relationship file has no population, so a population-weighted conversion is chosen in Phase 3 (D-040).
4. **ACS dollars are in each period's final-year dollars** (2019 dollars, 2024 dollars). Before comparing income or rent across periods, the early period is converted to 2024 dollars, as the Census Bureau advises. Zillow values are nominal and are labelled as such.
5. **The Census marks missing values with sentinel numbers** such as `-666666666`. Silver must turn them into NULL with a status, as it does with Urban's codes now.
6. **Rural ZIPs have few residents,** so their ACS margins of error are wide. Every estimate carries a reliability flag, and unreliable ones are left out of correlations.
7. **Zillow has gaps in rural ZIPs.** Rules measure the gaps per state, and the findings say which ZIPs are missing.
8. **Some ZIPs cross state lines** (VA/WV, MD/PA, MD/DE). Each is assigned to the state where most of its residents live. ZIPs with most residents outside VA, MD and DC are left out.
9. **MEPS ends in 2022,** so the late period has MEPS for only part of its school years. Phase 0 confirms which school year Urban's "2022" means, and the findings state the coverage.
10. **SAIPE covers only geographic districts.** DC charter districts will have no SAIPE poverty figure, and the app must say so rather than show a blank.
11. **Fairfax City's schools are run by Fairfax County Public Schools.** Jurisdictions and school districts don't match one to one. The DMV list maps jurisdictions to districts explicitly.
12. **Genie finds the space by its title.** Renaming the space would create a second space unless the rename is handled deliberately.
13. **A new app name means a new app identity.** Grants have to be applied again; that's a runbook step and gets checked.

## Phases

The week counts are estimates at 10-12 hours a week; v1 finished well ahead of its estimates. Phase 3 is a week longer than in the first draft because of the larger housing area and the second period.

### Phase 0: Feasibility and terms (week 1), branch `v2/phase-0`

- **You:**
  - Sign up for a Census API key (free) at https://api.census.gov/data/key_signup.html and click the activation link in the email.
  - Open Zillow's research data terms in a browser; Zillow blocked my automated read. **Update:** done; Zillow approved on 2026-12-11, downloaded by hand (D-040).
- **Me:**
  - Put the Census key in a Databricks secret scope and a local environment variable, never in git.
  - Write up the Census, Zillow and EDGE terms and the credit wording for your approval.
  - Test each of these and record the results in `docs/feasibility_v2.md`:
    - one year of MD and DC through the Urban API
    - whether Databricks can reach the Census API and Zillow's files, or they have to be downloaded on your laptop
    - that ACS 5-year 2015-2019 and 2020-2024 are both published for ZCTAs, with the fields we need
    - the 2010-to-2020 ZCTA relationship file and the ZIP-to-ZCTA crosswalk sources
    - where to get EDGE school neighborhood poverty, and which years it covers
    - which school year Urban's last MEPS year is
    - whether the deployed app can load map tiles
    - how many tables a Genie space allows
- **Gate:** we know where each pull runs, both ACS periods are available, and there's a fallback for the map if tiles are blocked.

### Phase 1: Three states through the existing pipeline (weeks 2-3), branch `v2/phase-1-states`

- **Update (D-041): built into separate `v2_` schemas** (`v2_bronze`, `v2_silver`, `v2_gold_next`, `v2_gold`, `v2_ops`, raw files in the volume `v2_bronze.raw`), run from the laptop with `--schema-prefix v2_`, so the live v1 app, Genie space and deployed job are untouched until the Phase 6 switch-over. The bundle is not redeployed from v2 branches before then.
- **Pull** VA, MD and DC (`states=51,24,11`).
- **Remove the Virginia-specific parts:**
  - Change the district rule to regular districts plus charter districts, with a type. **Update (D-041):** the type comes from each district's latest year as regular or charter, because DC listed four new charter schools as regular districts in the year before they opened.
  - Take the district type from the district directory instead of from name patterns. **Update (D-041):** the County/City/Town column read from names stays, renamed `jurisdiction_type` (empty for charters); `district_type` is Regular or Charter.
  - Remove text such as "Virginia has 132".
  - Rename "division" to "district" across gold, Genie and the gold SQL in the Virginia benchmark (a mechanical change, logged).
- **Data quality rules:** set limits for each state from the real data, and add a coverage rule for each state. **Update (D-041):** the district-to-state gap has a limit per state (Maryland's SEED School and DC's state-run programs sit outside districts), and gold checks every state-year.
- **Outside check:** compare statewide totals with Maryland's and DC's own published enrollment counts, as was done with VDOE for Virginia.

### Phase 2: School measures (weeks 3-4)

- **Bring back fields that silver dropped:** teachers FTE, lunch counts, direct certification, ZIP, latitude and longitude. This reverses part of D-013 and gets a decision-log entry.
- **New Urban pulls:** MEPS (school level) and SAIPE (district level).
- **Gold:** students per teacher and SAIPE poverty for each district and year; MEPS with its standard error, plus the reported lunch counts, for each school and year.
- **Data quality rules:** a plausible range for students per teacher, a check that SAIPE joins to districts, and a check of MEPS coverage.
- **Update (D-042):** students per teacher uses the district file's teacher FTE, with implausible ratios kept and flagged. SAIPE covers all 10 years; three Virginia SAIPE areas are served by another district and are added to it. MEPS and the measures go in two new gold tables (`district_year_measures`, `school_year_measures`). Lunch counts are missing for many states and years and stay "as reported".
- **Scope guard and Genie instructions:**
  - Teachers and students per teacher become answerable.
  - Class size, salaries, spending and test scores are still declined. A class-size question is pointed to students per teacher instead.

### Phase 3: Neighborhood layer (weeks 5-8)

- **Sources, for all of VA, MD and DC:**
  - ACS 5-year 2015-2019 and 2020-2024 by ZCTA, with margins of error
  - Zillow home values by ZIP, monthly, averaged within each period
  - ~~EDGE school neighborhood poverty~~ **Update:** replaced (D-040). EDGE ended in 2021-22. Instead:
    - each school's census tract from Urban (`schools/nhgis/census-2010` for the early period, `census-2020` for the late one; Urban has 2015 to 2023, and schools new in 2024-25 are placed from their coordinates with the Census geocoder)
    - ACS 5-year poverty by tract (`B17001`) for 2015-2019 and 2020-2024, with margins of error
  - the ZIP-to-ZCTA crosswalk
  - the Census ZCTA-to-county files (2010 and 2020)
  - the Census 2010-to-2020 ZCTA relationship file
- **Same pattern as v1:** each source gets raw files with a manifest, plus bronze, silver and rules.
- **Gold:**
  - `gold.school_neighborhood_poverty`: one row per school and period, with its tract, the tract's ACS poverty rate, margin of error and reliability flag.
  - `gold.dmv_jurisdiction`: 23 rows, each with the districts that jurisdiction maps to.
  - `gold.area_profile`: one row per ZIP and period across the three states, holding:
    - state, county and `in_dmv_region`
    - home value
    - ACS income, poverty, rent, the share of owners and renters, and race shares, each with its margin of error and a reliability flag (dollars in 2024 dollars for both periods, with the original value kept)
    - the number of schools and their enrollment in that period
    - the average MEPS (with the years it covers) and the average tract poverty of the schools in that ZIP
    - a flag for ZIP areas whose boundaries changed in 2020
- **Data quality rules:** how many schools match a ZIP area per state, how many ZIPs have a Zillow value per state and period, value ranges, how many estimates are unreliable, and how many ZIP areas changed boundaries.

### Phase 4: Correlations and findings (week 9)

- **Pairs chosen in advance.** Before computing anything, I write down which pairs we'll test (for example, home value against MEPS school poverty), so we can't go looking for results that look good. This follows the same rule as the v1 benchmark.
- **Reported for each area and period, decided in advance:** all three states and the DMV region, for the early period, the late period, and the change between them. Urban and rural areas behave differently, so the DMV region is reported on its own.
- **The script** is `analysis/area_correlations.py`, which has tests (not an untested notebook). It writes `gold.area_correlations` and scatter plots.
  - It uses rank correlation with bootstrap intervals.
  - Each ZIP counts as one data point, and the write-up notes that neighboring ZIPs tend to resemble each other.
  - It reports no headline p-values.
- **`docs/findings.md`** covers method, plots, margins of error and limits (including MEPS coverage in the late period and the 2020 boundary changes). It has no causal language, no "good schools" claims and no neighborhood rankings. You review it before it's published, and Zillow numbers wait until you approve the terms.
- **Genie never computes these statistics.**

### Phase 5: Genie and evaluation (weeks 10-12)

- **One space with about 10 tables.** The instructions are rewritten for three states, the county names shared across states, the poverty caveats, the two periods and the neighborhood guardrails. New examples are checked against every benchmark file so that no answer leaks in.
- **A benchmark of about 80-100 questions,** each written with its gold SQL before any tuning. It covers:
  - MD, DC and cross-state questions
  - students per teacher and poverty
  - neighborhoods, inside and outside the DMV region, and early against late period
  - names that are ambiguous within a state or across states
  - questions Genie should decline, including ones that steer toward rankings
- **You review the questions** before any are asked. Tuning uses only the dev split, and the test split is asked once.
- **The Virginia sets become regression checks,** with new minimum scores in `baseline.json`.

### Phase 6: App (weeks 12-13)

- **Rename** to DMV School Explorer. That covers the new app identity, its grants, the Genie space title and the allow-list.
- **State/DMV picker:** VA, MD, DC, all three, or the DMV region. The chosen scope is sent to Genie and included in the answer-cache key.
- **Map view** for answers that include coordinates or ZIPs, using the Phase 0 fallback if tiles are blocked.
- **Scope guard:** adds the new decline topics.
- **Footer credits:** the Census notice ("This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau."), Zillow, and the HRSA ZIP crosswalk.
- **Tests:** unit tests, plus the live headless tests.

### Phase 7: Docs, demo and v2.0.0 (week 14)

- **Docs:** the README (with the DMV list, sources and credits, and known limits), the data dictionary, evaluation report v2, the runbook, and metrics and targets.
- **Demo:** re-recorded with DMV questions, each answer checked against gold, plus new screenshots.
- **Release:** release notes and the `v2.0.0` tag.
- **Unchanged:** the published v1 Virginia numbers stay as they are, labeled as the v1 space.
