# v2 analysis plan: neighborhood and school correlations (Phase 4)

Written 2026-12-12, **before any correlation is computed**, so that the results cannot shape the questions (build plan v2, Phase 4; the same rule as the v1 benchmark). Status: **approved by Himani on 2026-12-12**, after revision with her answers (race linked to schools only; DC kept as a scope; Claude to recommend the pairs). Once approved, it changes only through a dated entry at the end of this file that gives the reason, and `docs/findings.md` reports every result listed here, including weak and null ones.

## Question

Across ZIP areas in DC, Maryland and Virginia:

1. How closely do neighborhood conditions (home values, income, poverty, renting) go together with the poverty of the public schools located there?
2. How closely does the racial and ethnic makeup of a ZIP area's residents match that of the students in its schools?

And did either change between 2015-2019 and 2020-2024?

This is description, not cause. Students attend schools by attendance zone, not by ZIP code, and neighboring ZIP areas resemble each other, so no result here says that one thing changes another or that a school is "better".

## Data

One row per 2020 ZIP area and period from `gold.area_profile` (D-044). Each ZIP area counts once.

## The pairs

| ID | Neighborhood measure (x) | School measure (y) | Why |
|---|---|---|---|
| P1 | `zillow_home_value` | `meps_poverty_pct_avg` | The build plan's example: home prices and the poverty of local schools. |
| P2 | `median_household_income` | `meps_poverty_pct_avg` | Income is the Census measure closest to home prices, with margins of error. |
| P3 | `renter_occupied_pct` | `meps_poverty_pct_avg` | Housing tenure, separate from price. |
| P4 | `poverty_pct` (ZIP area) | `meps_poverty_pct_avg` | Check pair: neighborhood poverty and school poverty should go together strongly. A weak result would point at the ZIP link, not at a finding. |
| P5 | `tract_poverty_pct_avg` | `meps_poverty_pct_avg` | Check pair: the schools' own tract poverty against their student poverty. |
| P6 | `median_home_value` (ACS) | `zillow_home_value` | Check pair: two sources for home values should agree closely. |
| P7 | `white_nh_pct` (residents) | `students_white_pct` | Do the schools' students mirror the residents around them? |
| P8 | `black_nh_pct` | `students_black_pct` | Same, Black. |
| P9 | `hispanic_pct` | `students_hispanic_pct` | Same, Hispanic or Latino. |
| P10 | `asian_nh_pct` | `students_asian_pct` | Same, Asian. |

P4 to P6 are checks of the data and are reported as such, not as findings.

**Race and ethnicity are linked to the schools' students only** (Himani, 2026-12-12): never to poverty, income or housing. Residents' shares are ACS estimates of all ages; students' shares are CCD counts of students (all grades), with the same groups (White, Black and Asian not Hispanic; Hispanic of any race). The remaining group (American Indian or Alaska Native, Pacific Islander, other, two or more) is not paired: the ACS counts "some other race" and the CCD does not, and "two or more races" is self-reported in one and school-reported in the other, so the shares do not measure the same thing.

**Considered and left out:** median rent (follows income closely, so it adds a test without a new question); owners (the mirror of renters); the change in Zillow against the change in MEPS beyond P1's change row (already covered).

## Scopes and periods

- **Scopes:** Virginia, Maryland, DC, all three states, and the DMV region (`in_dmv_region`). The state of a ZIP area is where most of its residents live.
- **Periods:** early (2015-2019), late (2020-2024), and change (late minus early).
- 10 pairs x 5 scopes x 3 periods = 150 results, all reported. DC is kept as a scope (Himani, 2026-12-12); its results may show "too few ZIP areas".

## Which ZIP areas count

A ZIP area enters a result when all of these hold:

1. both values are present;
2. each ACS value (income, poverty, renters, ACS home value) has reliability `reliable` or `use_with_caution` (D-044), so `unreliable` and `no_estimate` are left out;
3. Zillow `zillow_status` is `complete` or `partial` (12 or more months);
4. for MEPS: `students_per_year` is at least 100 and `meps_students_covered_pct` is at least 90, so that one small school or a gap does not stand for the ZIP area. Coverage counts only the school years MEPS publishes (up to 2022-23), so the late period is judged on 2020-21 to 2022-23;
5. for students' race: `students_per_year` is at least 100;
6. for change: the ZIP area passes 1-5 in both periods.

Each result reports how many ZIP areas entered and how many were left out by each condition.

**Fewest ZIP areas for a result: 20.** Below that, the result is shown as "too few ZIP areas" with its count and no correlation. DC has about 22 ZIP areas with homes, so some DC results may fall below this.

## Method

- **Spearman rank correlation** (rho). Ranks make it insensitive to skewed values such as home prices, and to the dollar adjustment within a period.
- **95% interval by bootstrap:** 2,000 resamples of ZIP areas with replacement, percentile interval, fixed seed (20261212).
- **Change:** the change in x against the change in y, both late minus early. Dollar values (income, ACS home value) are in 2024 dollars, so their change is real. Zillow is nominal, so its change is a percent change ((late - early) / early). Percents change in percentage points.
- **No p-values and no "significant".** With 150 results, some would pass any threshold by chance. The interval shows the uncertainty.
- **Words for size, fixed now:** |rho| under 0.1 "little or no relationship", 0.1 to 0.3 "weak", 0.3 to 0.5 "moderate", 0.5 or more "strong". An interval that crosses 0 is described as "no clear relationship" whatever the point value.

## Sensitivity checks, decided now

Reported beside the main results, not instead of them:

- **Boundary:** P1 to P4 and P7 to P10, all three states, early and change, leaving out ZIP areas with `boundary_changed` (their early values are converted from 2010 ZIP areas).
- **MEPS years:** the late period's MEPS covers only 2020-21 to 2022-23. Nothing to rerun; `findings.md` states it with every late and change result.

## Known limits, stated in the findings

- Neighboring ZIP areas resemble each other, so the ZIP areas are not independent and the intervals are somewhat too narrow.
- ZIP areas are not attendance zones.
- ACS values are estimates with margins of error; the reliability filter removes the worst, not all.
- 2015-2019 values for ZIP areas whose boundary changed are approximations (D-044).
- Zillow values are nominal (dollars of each month). Zillow's terms were approved on 2026-12-11 (D-040); every plot and table using them credits Zillow Research.
- MEPS is a modelled estimate (Urban Institute) with its own standard error, which is not carried into the correlation.
- Residents' race shares cover all ages; students are school-age, and families of different backgrounds use private schools and have children at different rates, so the two shares can differ in a ZIP area where schools fully mirror the neighborhood.

## Outputs

- `analysis/area_correlations.py`, with unit tests: reads `gold.area_profile`, applies the conditions above, and writes `gold.area_correlations` (one row per pair, scope and period: n, rho, interval, counts left out, the words for size) and scatter plots.
- `docs/findings.md`: method, plots, every result, the limits above. No causal language, no "good schools", no rankings of neighborhoods. Himani reviews it before it is published.
- Genie never computes these statistics.

## What the scan found before writing the pairs (2026-12-12)

Only counts of eligible ZIP areas were looked at, no correlation:

- With MEPS coverage measured over all five school years, the late period kept 0 to 2 ZIP areas per scope, because MEPS ends in 2022-23. Coverage now counts only MEPS years (condition 4); `gold.area_profile.meps_students_covered_pct` was redefined to match.
- ZIP areas eligible per pair, early / late: all three states 747-1,084 / 631-1,097, DMV region 310-367 / 301-370, Maryland 281-379 / 266-395, Virginia 432-684 / 336-680, DC 21-22 / 20-22. DC is at or just above the minimum of 20.
- Virginia's late MEPS pairs keep fewer ZIP areas (378 against 487 early): Virginia reported no free-lunch counts in 2020-21, so about 335 schools have no MEPS that year (D-042), and some ZIP areas fall under 90% coverage. Stated with the results.

## Changes after approval

None yet.
