# Neighborhoods and their schools in DC, Maryland and Virginia: findings

**Status: approved by Himani with Phase 4 on 2026-12-12 (D-046).** All the numbers come from `gold.area_correlations`, computed on 2026-12-12 by `analysis/area_correlations.py`. The figures and the table at the end are written by `analysis/area_plots.py`. Every pair, scope and period below was fixed before any correlation was computed, in [`analysis_plan_v2.md`](analysis_plan_v2.md) (approved 2026-12-12, D-045). Every result is reported, including the weak and unclear ones.

This describes how things go together across ZIP areas. It is not about causes. Students attend schools by attendance zone, not by ZIP code. No result here says that one thing changes another, that a school is better or worse, or how one neighborhood ranks against another.

## In short

- **The data check out.** Pairs that should agree do agree, in both periods:
  - residents' poverty and students' poverty: ρ 0.71 to 0.80;
  - poverty around each school and its students' poverty: ρ 0.64 to 0.77, except DC in 2015-2019;
  - Census and Zillow home values: ρ 0.96 to 0.99.
- **Higher home values and incomes go with fewer students in poverty in the local schools.** This holds in every scope and in both periods:
  - Zillow home values: ρ −0.62 to −0.84;
  - household income: ρ −0.71 to −0.84.
- **More renting goes with more students in poverty.** The link is moderate in Virginia (0.33 to 0.37) and strong in Maryland, DC and the DMV region (0.54 to 0.66).
- **Students' racial and ethnic makeup closely mirrors the residents around their schools.** Across the three states, ρ is 0.93 for White, 0.90 to 0.91 for Black, 0.82 for Asian and 0.79 to 0.80 for Hispanic. DC ranges from 0.66 to 0.89, with wide intervals.
- **Change between 2015-2019 and 2020-2024 is hard to see in these data.** The changes go together weakly at most, the check pairs included (ρ 0.13 to 0.21 for the poverty checks). So a weak change result here does not show that schools did not follow their neighborhoods. Five-year estimates are too blunt to measure small changes. Where change results are clear, they are for the race pairs: weak to moderate (0.17 to 0.40 across the three states).

## What was measured

- **Unit:** the 2020 ZIP Code Tabulation Area ("ZIP area"), 1,437 of them in Virginia, Maryland and DC. Each counts once. A ZIP area belongs to the state where most of its residents live.
- **Neighborhood:** U.S. Census Bureau American Community Survey 5-year estimates for each ZIP area: median household income, median home value, renters, poverty, race and Hispanic origin. They come with margins of error. Values judged unreliable are left out (D-044). Zillow Home Value Index, averaged over each period.
- **Schools:** the public schools located in the ZIP area, from the NCES Common Core of Data:
  - students in poverty, from the Urban Institute's Model Estimates of Poverty in Schools (MEPS), weighted by students;
  - students' race and ethnicity;
  - the poverty of the census tracts the schools sit in.
- **Periods:**
  - 2015-2019: ACS 2015-2019; school years 2015-16 to 2019-20.
  - 2020-2024: ACS 2020-2024; school years 2020-21 to 2024-25. MEPS ends with 2022-23, so school poverty in this period covers 2020-21 to 2022-23 only.
  - Change: the later period minus the earlier one.
  - Values for ZIP areas whose boundaries changed in 2020 are converted from 2010 ZIP areas (D-044).
- **Scopes:** Virginia, Maryland, DC, all three states, and the DMV region: ZIP areas with most of their residents in DC or the 22 neighboring Maryland and Virginia counties and cities of `gold.dmv_jurisdiction`.
- **Which ZIP areas count in each result:**
  - both values present and reliable;
  - Zillow present for at least 12 months of the period;
  - schools with at least 100 students a year;
  - for MEPS, at least 90% of those students covered.

  The table at the end gives, for every result, how many ZIP areas were left out and why. "Missing" is mostly ZIP areas with no public school.
- **Method:**
  - Spearman's rank correlation (ρ, from −1 to +1), with a 95% interval from 2,000 bootstrap resamples of ZIP areas (seed 20261212).
  - No p-values.
  - Fixed words for size: under 0.1 "little or no relationship", 0.1 to 0.3 "weak", 0.3 to 0.5 "moderate", 0.5 or more "strong". An interval that crosses 0 is "no clear relationship".
  - A result needs at least 20 ZIP areas. DC has 20 to 22 in every result, so all have a number, but its intervals are wide.

## The check pairs first

Three pairs test the data rather than the question: P4 (residents' poverty and students' poverty), P5 (the poverty of the tracts around the schools and their students' poverty) and P6 (Census and Zillow home values). Weak results here would have pointed at the way ZIP areas and schools were matched, not at a finding.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/intervals_checks_dark.png">
  <img src="images/findings/intervals_checks.png" alt="Interval chart of the three check pairs in five scopes and three periods. Within each period, every scope sits between +0.64 and +0.99, except DC's 2015-2019 tract poverty pair, whose interval crosses zero. The change column is near zero to +0.2 for most scopes.">
</picture>

- **Within each period the checks are strong:**
  - P4: 0.71 to 0.80 in every scope.
  - P5: 0.64 to 0.77, except DC in 2015-2019. There ρ is 0.43 with an interval from −0.08 to 0.78, so "no clear relationship" with only 22 ZIP areas.
  - P6: 0.96 to 0.99.
- **For change, the checks are weak:**
  - P4: 0.13 to 0.16 where clear; no clear relationship in Maryland and DC.
  - P5: 0.15 to 0.21; no clear relationship in DC.
  - P6:
    - Overall it is little or none: Virginia 0.01, Maryland 0.14, all three states 0.07.
    - DC (0.76) and the DMV region (0.33) are the exceptions.
    - Part of the reason is how the plan defines the change. Census home values change in 2024 dollars, while Zillow, which is nominal, changes as a percent. A dollar change and a percent change rank ZIP areas differently when prices differ.

  These weak change checks matter for reading every change result below. The two periods are five-year averages, so the difference between them is small next to the noise in each estimate.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p4_scatter_dark.png">
  <img src="images/findings/p4_scatter.png" alt="Scatter plots of residents' poverty against students' poverty by ZIP area, in Virginia, Maryland and DC. Both periods show a clear upward pattern; the change panel is a loose cloud around zero.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p5_scatter_dark.png">
  <img src="images/findings/p5_scatter.png" alt="Scatter plots of poverty in the schools' census tracts against students' poverty, by ZIP area. Both periods show a clear upward pattern; the change panel is a loose cloud around zero.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p6_scatter_dark.png">
  <img src="images/findings/p6_scatter.png" alt="Scatter plots of Census median home value against Zillow home value, by ZIP area, on dollar scales. Both periods fall almost on a line; the change panel, Census dollar change against Zillow percent change, is a wide cloud.">
</picture>

## Every finding at a glance

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/intervals_findings_dark.png">
  <img src="images/findings/intervals_findings.png" alt="Interval chart of the seven finding pairs in five scopes and three periods. Home values and income sit between -0.62 and -0.84 in both periods; renting between +0.33 and +0.66; the four race pairs between +0.66 and +0.95. In the change column, home values, income and renting sit around zero, while the race pairs sit between about +0.17 and +0.51, except DC whose intervals cross zero.">
</picture>

## Home values, income and renting against school poverty (P1 to P3)

**P1, Zillow home values.**
- Within each period, ZIP areas with higher home values have fewer students in poverty in their schools:
  - all three states: −0.74 in 2015-2019 and −0.76 in 2020-2024;
  - every scope: −0.62 to −0.84, always "strong, negative". The DMV region and DC are the least strong (−0.62 to −0.70); Maryland in 2015-2019 is the strongest (−0.84).
- The change is weak or unclear:
  - all three states: −0.11, "weak, negative";
  - each state: no clear relationship;
  - DMV region: +0.17 ("weak, positive"). There, the ZIP areas whose home values rose more in percent tended slightly to see school poverty fall less. The sign is opposite to the three states together. These data cannot say why.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p1_scatter_dark.png">
  <img src="images/findings/p1_scatter.png" alt="Scatter plots of Zillow home value (dollar scale) against students in poverty, by ZIP area. In both periods poverty falls as home values rise, from around 20 to 35 percent below 100,000 dollars to under 5 percent near 1 million. The change panel is a cloud with no clear slope.">
</picture>

**P2, household income.**
- This is the strongest of the three:
  - all three states: −0.81 and −0.82;
  - every scope: −0.71 to −0.84.
- The change is "little or no relationship" (−0.08 across the three states) and unclear in each state and the region.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p2_scatter_dark.png">
  <img src="images/findings/p2_scatter.png" alt="Scatter plots of median household income (dollar scale) against students in poverty, by ZIP area. In both periods poverty falls steadily as income rises. The change panel is a cloud with no clear slope.">
</picture>

**P3, renting.**
- More renting goes with more students in poverty:
  - Virginia: moderate (0.37 and 0.33);
  - Maryland, DC and the DMV region: strong (0.54 to 0.66);
  - all three states: 0.44 and 0.48.
- Many ZIP areas leave this pair: renter shares in places with few homes often have large margins of error (353 and 396 ZIP areas unreliable across the three states).
- The change shows no clear relationship anywhere.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p3_scatter_dark.png">
  <img src="images/findings/p3_scatter.png" alt="Scatter plots of the share of homes rented against students in poverty, by ZIP area. In both periods poverty tends to rise with renting, with wide spread. The change panel is a cloud around zero.">
</picture>

## Residents and students by race and ethnicity (P7 to P10)

As the plan decided, race and ethnicity are compared only between residents and students, never with poverty, income or housing.

- **Within each period, the schools' students closely mirror the residents around them:**

  | Group (pair) | All three states, 2015-2019 / 2020-2024 | Range over the five scopes |
  |---|---|---|
  | White (P7) | 0.93 / 0.93 | 0.76 to 0.95 |
  | Black (P8) | 0.91 / 0.90 | 0.73 to 0.93 |
  | Hispanic (P9) | 0.80 / 0.79 | 0.76 to 0.89 |
  | Asian (P10) | 0.82 / 0.82 | 0.66 to 0.88 |

  The lowest value of each range is DC, apart from Hispanic in 2020-2024, where Maryland is lowest (0.76) and DC highest (0.89). With 20 to 22 ZIP areas, DC's intervals are wide (for example 0.27 to 0.93 for Asian residents and students in 2015-2019).
- The two shares are not expected to be equal: residents of all ages are compared with school-age students, and families of different backgrounds use private schools and have children at different rates. The correlation measures whether the ZIP areas rank the same way, not whether the shares match.
- **The change is the clearest change result in this study:**
  - all three states:
    - White: 0.40, moderate;
    - Black: 0.27, weak;
    - Hispanic: 0.29, weak;
    - Asian: 0.17, weak;
  - DMV region: 0.26 to 0.51, with White strong at 0.51;
  - Virginia: 0.17 to 0.34;
  - Maryland: 0.18 to 0.46;
  - DC: no clear relationship for any group.

  Where the residents' share of a group grew, the students' share tended to grow too, though far less closely than the shares themselves line up.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p7_scatter_dark.png">
  <img src="images/findings/p7_scatter.png" alt="Scatter plots of the share of residents who are White against the share of students who are White, by ZIP area. Both periods fall close to a rising line. The change panel shows a loose rising cloud.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p8_scatter_dark.png">
  <img src="images/findings/p8_scatter.png" alt="Scatter plots of the share of residents who are Black against the share of students who are Black, by ZIP area. Both periods rise closely together, with more spread above 40 percent. The change panel is a loose cloud with a slight rise.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p9_scatter_dark.png">
  <img src="images/findings/p9_scatter.png" alt="Scatter plots of the share of residents who are Hispanic against the share of students who are Hispanic, by ZIP area. Both periods rise together, with students' shares often above residents'. The change panel is a loose cloud with a slight rise.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/findings/p10_scatter_dark.png">
  <img src="images/findings/p10_scatter.png" alt="Scatter plots of the share of residents who are Asian against the share of students who are Asian, by ZIP area. Both periods rise together. The change panel is a loose cloud with a slight rise.">
</picture>

## Sensitivity checks

- **Boundary changes.** The plan reruns eight pairs for all three states without the ZIP areas whose boundary changed in 2020, whose 2015-2019 values are converted from 2010 ZIP areas. No ρ moves by more than 0.04; the largest moves are P9 in 2015-2019 (0.80 to 0.84) and P4 in 2015-2019 (0.77 to 0.80). One word changes: P9's change goes from "weak" (0.286) to "moderate" (0.310), across the 0.3 line. The conversion does not drive any result.
- **MEPS years.** School poverty in 2020-2024 covers only 2020-21 to 2022-23, and it is set against neighborhood values for all of 2020-2024.
- **Virginia and MEPS.** Virginia reported no free-lunch counts in 2020-21, so about 335 schools have no MEPS that year (D-042). Virginia's 2020-2024 school-poverty results therefore keep fewer ZIP areas (363 against 458 for P1, for example), because more fall under 90% MEPS coverage.

## Limits

- Neighboring ZIP areas resemble each other, so the ZIP areas are not independent and the intervals are somewhat too narrow.
- ZIP areas are not attendance zones. A ZIP area's schools may serve students from other ZIP areas, and its children may attend schools elsewhere.
- ACS values are estimates with margins of error. The reliability filter removes the worst of them, not all.
- 2015-2019 values for ZIP areas whose boundary changed in 2020 are approximations (D-044). The boundary check above shows they change little.
- Zillow values are nominal (the dollars of each month). Census dollar values are in 2024 dollars.
- MEPS is a modelled estimate (Urban Institute) with its own standard error, which is not carried into the correlations.
- Residents' race shares cover all ages; students are school-age. Some "two or more races" and "other" groups are not compared, because the Census and the schools count them differently.
- Change between two overlapping five-year averages is small and noisy, as the weak change checks show.

## Every result

All 150 results of the plan, in its order, then the 16 boundary checks. "Words" are the plan's fixed words. The last column counts the ZIP areas left out for each reason: a value missing; an ACS value unreliable; Zillow under 12 months; schools under 100 students a year or under 90% MEPS coverage.

<!-- RESULTS:START (written by analysis/area_plots.py) -->

| Pair | Scope | Period | ZIP areas | ρ | 95% interval | Words | Left out: missing / unreliable / Zillow months / school students |
|---|---|---|---:|---:|---|---|---|
| P1 | Virginia | 2015-2019 | 458 | −0.722 | −0.769 to −0.667 | strong, negative | 434 / 0 / 0 / 11 |
| P1 | Virginia | 2020-2024 | 363 | −0.795 | −0.830 to −0.753 | strong, negative | 426 / 0 / 0 / 114 |
| P1 | Virginia | change | 347 | −0.048 | −0.157 to +0.063 | no clear relationship | 437 / 0 / 0 / 119 |
| P1 | Maryland | 2015-2019 | 292 | −0.835 | −0.871 to −0.789 | strong, negative | 180 / 0 / 0 / 5 |
| P1 | Maryland | 2020-2024 | 294 | −0.738 | −0.793 to −0.675 | strong, negative | 178 / 0 / 0 / 5 |
| P1 | Maryland | change | 289 | −0.057 | −0.168 to +0.056 | no clear relationship | 180 / 0 / 0 / 8 |
| P1 | District of Columbia | 2015-2019 | 21 | −0.700 | −0.919 to −0.290 | strong, negative | 36 / 0 / 0 / 0 |
| P1 | District of Columbia | 2020-2024 | 21 | −0.641 | −0.907 to −0.186 | strong, negative | 36 / 0 / 0 / 0 |
| P1 | District of Columbia | change | 21 | −0.390 | −0.703 to +0.067 | no clear relationship | 36 / 0 / 0 / 0 |
| P1 | All three states | 2015-2019 | 771 | −0.742 | −0.782 to −0.703 | strong, negative | 650 / 0 / 0 / 16 |
| P1 | All three states | 2020-2024 | 678 | −0.761 | −0.796 to −0.725 | strong, negative | 640 / 0 / 0 / 119 |
| P1 | All three states | change | 657 | −0.110 | −0.186 to −0.027 | weak, negative | 653 / 0 / 0 / 127 |
| P1 | DMV region | 2015-2019 | 312 | −0.618 | −0.698 to −0.529 | strong, negative | 131 / 0 / 0 / 3 |
| P1 | DMV region | 2020-2024 | 314 | −0.668 | −0.734 to −0.590 | strong, negative | 130 / 0 / 0 / 2 |
| P1 | DMV region | change | 311 | +0.171 | +0.065 to +0.276 | weak, positive | 131 / 0 / 0 / 4 |
| P2 | Virginia | 2015-2019 | 471 | −0.783 | −0.820 to −0.741 | strong, negative | 364 / 56 / 0 / 12 |
| P2 | Virginia | 2020-2024 | 359 | −0.826 | −0.857 to −0.786 | strong, negative | 317 / 116 / 0 / 111 |
| P2 | Virginia | change | 349 | −0.032 | −0.138 to +0.071 | no clear relationship | 368 / 70 / 0 / 116 |
| P2 | Maryland | 2015-2019 | 295 | −0.835 | −0.868 to −0.796 | strong, negative | 145 / 32 / 0 / 5 |
| P2 | Maryland | 2020-2024 | 287 | −0.772 | −0.819 to −0.716 | strong, negative | 148 / 38 / 0 / 4 |
| P2 | Maryland | change | 285 | −0.106 | −0.226 to +0.010 | no clear relationship | 148 / 36 / 0 / 8 |
| P2 | District of Columbia | 2015-2019 | 22 | −0.753 | −0.923 to −0.355 | strong, negative | 35 / 0 / 0 / 0 |
| P2 | District of Columbia | 2020-2024 | 20 | −0.710 | −0.938 to −0.274 | strong, negative | 36 / 1 / 0 / 0 |
| P2 | District of Columbia | change | 20 | −0.228 | −0.603 to +0.273 | no clear relationship | 36 / 1 / 0 / 0 |
| P2 | All three states | 2015-2019 | 788 | −0.808 | −0.835 to −0.778 | strong, negative | 544 / 88 / 0 / 17 |
| P2 | All three states | 2020-2024 | 666 | −0.817 | −0.843 to −0.787 | strong, negative | 501 / 155 / 0 / 115 |
| P2 | All three states | change | 654 | −0.080 | −0.152 to −0.006 | little or no relationship, negative | 552 / 107 / 0 / 124 |
| P2 | DMV region | 2015-2019 | 315 | −0.759 | −0.805 to −0.700 | strong, negative | 117 / 11 / 0 / 3 |
| P2 | DMV region | 2020-2024 | 311 | −0.781 | −0.830 to −0.722 | strong, negative | 114 / 19 / 0 / 2 |
| P2 | DMV region | change | 309 | −0.075 | −0.179 to +0.026 | no clear relationship | 119 / 14 / 0 / 4 |
| P3 | Virginia | 2015-2019 | 438 | +0.371 | +0.286 to +0.457 | moderate, positive | 197 / 260 / 0 / 8 |
| P3 | Virginia | 2020-2024 | 336 | +0.333 | +0.229 to +0.430 | moderate, positive | 184 / 287 / 0 / 96 |
| P3 | Virginia | change | 324 | +0.019 | −0.090 to +0.134 | no clear relationship | 200 / 284 / 0 / 95 |
| P3 | Maryland | 2015-2019 | 287 | +0.538 | +0.445 to +0.619 | strong, positive | 94 / 91 / 0 / 5 |
| P3 | Maryland | 2020-2024 | 275 | +0.623 | +0.534 to +0.703 | strong, positive | 93 / 106 / 0 / 3 |
| P3 | Maryland | change | 271 | +0.084 | −0.036 to +0.203 | no clear relationship | 94 / 105 / 0 / 7 |
| P3 | District of Columbia | 2015-2019 | 22 | +0.663 | +0.306 to +0.863 | strong, positive | 33 / 2 / 0 / 0 |
| P3 | District of Columbia | 2020-2024 | 20 | +0.663 | +0.280 to +0.906 | strong, positive | 34 / 3 / 0 / 0 |
| P3 | District of Columbia | change | 20 | +0.339 | −0.115 to +0.699 | no clear relationship | 34 / 3 / 0 / 0 |
| P3 | All three states | 2015-2019 | 747 | +0.437 | +0.367 to +0.499 | moderate, positive | 324 / 353 / 0 / 13 |
| P3 | All three states | 2020-2024 | 631 | +0.476 | +0.406 to +0.543 | moderate, positive | 311 / 396 / 0 / 99 |
| P3 | All three states | change | 615 | +0.053 | −0.026 to +0.133 | no clear relationship | 328 / 392 / 0 / 102 |
| P3 | DMV region | 2015-2019 | 314 | +0.632 | +0.552 to +0.698 | strong, positive | 102 / 28 / 0 / 2 |
| P3 | DMV region | 2020-2024 | 307 | +0.611 | +0.526 to +0.689 | strong, positive | 99 / 39 / 0 / 1 |
| P3 | DMV region | change | 305 | +0.058 | −0.053 to +0.176 | no clear relationship | 103 / 36 / 0 / 2 |
| P4 | Virginia | 2015-2019 | 446 | +0.753 | +0.702 to +0.797 | strong, positive | 270 / 179 / 0 / 8 |
| P4 | Virginia | 2020-2024 | 353 | +0.713 | +0.643 to +0.771 | strong, positive | 289 / 153 / 0 / 108 |
| P4 | Virginia | change | 330 | +0.125 | +0.010 to +0.235 | weak, positive | 273 / 194 / 0 / 106 |
| P4 | Maryland | 2015-2019 | 290 | +0.742 | +0.675 to +0.798 | strong, positive | 141 / 41 / 0 / 5 |
| P4 | Maryland | 2020-2024 | 284 | +0.723 | +0.647 to +0.782 | strong, positive | 125 / 63 / 0 / 5 |
| P4 | Maryland | change | 278 | +0.106 | −0.017 to +0.233 | no clear relationship | 141 / 50 / 0 / 8 |
| P4 | District of Columbia | 2015-2019 | 21 | +0.799 | +0.449 to +0.966 | strong, positive | 31 / 5 / 0 / 0 |
| P4 | District of Columbia | 2020-2024 | 20 | +0.740 | +0.369 to +0.945 | strong, positive | 34 / 3 / 0 / 0 |
| P4 | District of Columbia | change | 20 | −0.127 | −0.576 to +0.327 | no clear relationship | 32 / 5 / 0 / 0 |
| P4 | All three states | 2015-2019 | 757 | +0.767 | +0.729 to +0.801 | strong, positive | 442 / 225 / 0 / 13 |
| P4 | All three states | 2020-2024 | 657 | +0.734 | +0.690 to +0.774 | strong, positive | 448 / 219 / 0 / 113 |
| P4 | All three states | change | 628 | +0.154 | +0.069 to +0.231 | weak, positive | 446 / 249 / 0 / 114 |
| P4 | DMV region | 2015-2019 | 313 | +0.764 | +0.707 to +0.812 | strong, positive | 118 / 12 / 0 / 3 |
| P4 | DMV region | 2020-2024 | 313 | +0.744 | +0.681 to +0.799 | strong, positive | 110 / 21 / 0 / 2 |
| P4 | DMV region | change | 310 | +0.163 | +0.049 to +0.270 | weak, positive | 119 / 13 / 0 / 4 |
| P5 | Virginia | 2015-2019 | 487 | +0.757 | +0.708 to +0.797 | strong, positive | 404 / 0 / 0 / 12 |
| P5 | Virginia | 2020-2024 | 378 | +0.725 | +0.669 to +0.774 | strong, positive | 408 / 0 / 0 / 117 |
| P5 | Virginia | change | 372 | +0.148 | +0.042 to +0.251 | weak, positive | 407 / 0 / 0 / 124 |
| P5 | Maryland | 2015-2019 | 299 | +0.731 | +0.666 to +0.785 | strong, positive | 173 / 0 / 0 / 5 |
| P5 | Maryland | 2020-2024 | 298 | +0.706 | +0.636 to +0.764 | strong, positive | 174 / 0 / 0 / 5 |
| P5 | Maryland | change | 296 | +0.148 | +0.029 to +0.261 | weak, positive | 173 / 0 / 0 / 8 |
| P5 | District of Columbia | 2015-2019 | 22 | +0.425 | −0.078 to +0.782 | no clear relationship | 35 / 0 / 0 / 0 |
| P5 | District of Columbia | 2020-2024 | 22 | +0.636 | +0.207 to +0.879 | strong, positive | 35 / 0 / 0 / 0 |
| P5 | District of Columbia | change | 22 | −0.242 | −0.607 to +0.244 | no clear relationship | 35 / 0 / 0 / 0 |
| P5 | All three states | 2015-2019 | 808 | +0.766 | +0.729 to +0.798 | strong, positive | 612 / 0 / 0 / 17 |
| P5 | All three states | 2020-2024 | 698 | +0.731 | +0.690 to +0.765 | strong, positive | 617 / 0 / 0 / 122 |
| P5 | All three states | change | 690 | +0.157 | +0.074 to +0.233 | weak, positive | 615 / 0 / 0 / 132 |
| P5 | DMV region | 2015-2019 | 315 | +0.699 | +0.629 to +0.757 | strong, positive | 128 / 0 / 0 / 3 |
| P5 | DMV region | 2020-2024 | 317 | +0.688 | +0.617 to +0.747 | strong, positive | 127 / 0 / 0 / 2 |
| P5 | DMV region | change | 314 | +0.206 | +0.088 to +0.322 | weak, positive | 128 / 0 / 0 / 4 |
| P6 | Virginia | 2015-2019 | 684 | +0.963 | +0.952 to +0.971 | strong, positive | 192 / 27 / 0 / 0 |
| P6 | Virginia | 2020-2024 | 680 | +0.964 | +0.955 to +0.971 | strong, positive | 156 / 67 / 0 / 0 |
| P6 | Virginia | change | 652 | +0.006 | −0.071 to +0.085 | no clear relationship | 202 / 49 / 0 / 0 |
| P6 | Maryland | 2015-2019 | 379 | +0.960 | +0.940 to +0.974 | strong, positive | 90 / 8 / 0 / 0 |
| P6 | Maryland | 2020-2024 | 395 | +0.957 | +0.938 to +0.970 | strong, positive | 57 / 25 / 0 / 0 |
| P6 | Maryland | change | 366 | +0.141 | +0.037 to +0.237 | weak, positive | 91 / 20 / 0 / 0 |
| P6 | District of Columbia | 2015-2019 | 21 | +0.979 | +0.902 to +0.999 | strong, positive | 36 / 0 / 0 / 0 |
| P6 | District of Columbia | 2020-2024 | 22 | +0.988 | +0.942 to +0.999 | strong, positive | 35 / 0 / 0 / 0 |
| P6 | District of Columbia | change | 21 | +0.756 | +0.475 to +0.869 | strong, positive | 36 / 0 / 0 / 0 |
| P6 | All three states | 2015-2019 | 1,084 | +0.972 | +0.966 to +0.977 | strong, positive | 318 / 35 / 0 / 0 |
| P6 | All three states | 2020-2024 | 1,097 | +0.971 | +0.965 to +0.975 | strong, positive | 248 / 92 / 0 / 0 |
| P6 | All three states | change | 1,039 | +0.073 | +0.014 to +0.131 | little or no relationship, positive | 329 / 69 / 0 / 0 |
| P6 | DMV region | 2015-2019 | 367 | +0.969 | +0.949 to +0.981 | strong, positive | 76 / 3 / 0 / 0 |
| P6 | DMV region | 2020-2024 | 370 | +0.972 | +0.961 to +0.980 | strong, positive | 69 / 7 / 0 / 0 |
| P6 | DMV region | change | 362 | +0.334 | +0.235 to +0.423 | moderate, positive | 77 / 7 / 0 / 0 |
| P7 | Virginia | 2015-2019 | 432 | +0.924 | +0.901 to +0.940 | strong, positive | 234 / 230 / 0 / 7 |
| P7 | Virginia | 2020-2024 | 442 | +0.923 | +0.905 to +0.939 | strong, positive | 211 / 243 / 0 / 7 |
| P7 | Virginia | change | 404 | +0.341 | +0.250 to +0.431 | moderate, positive | 235 / 253 / 0 / 11 |
| P7 | Maryland | 2015-2019 | 281 | +0.950 | +0.933 to +0.963 | strong, positive | 99 / 94 / 0 / 3 |
| P7 | Maryland | 2020-2024 | 266 | +0.949 | +0.929 to +0.962 | strong, positive | 86 / 122 / 0 / 3 |
| P7 | Maryland | change | 253 | +0.455 | +0.343 to +0.559 | moderate, positive | 99 / 121 / 0 / 4 |
| P7 | District of Columbia | 2015-2019 | 22 | +0.755 | +0.424 to +0.930 | strong, positive | 28 / 7 / 0 / 0 |
| P7 | District of Columbia | 2020-2024 | 21 | +0.808 | +0.512 to +0.937 | strong, positive | 29 / 6 / 0 / 1 |
| P7 | District of Columbia | change | 21 | +0.092 | −0.347 to +0.539 | no clear relationship | 28 / 8 / 0 / 0 |
| P7 | All three states | 2015-2019 | 735 | +0.934 | +0.921 to +0.945 | strong, positive | 361 / 331 / 0 / 10 |
| P7 | All three states | 2020-2024 | 729 | +0.934 | +0.921 to +0.944 | strong, positive | 326 / 371 / 0 / 11 |
| P7 | All three states | change | 678 | +0.398 | +0.327 to +0.467 | moderate, positive | 362 / 382 / 0 / 15 |
| P7 | DMV region | 2015-2019 | 310 | +0.914 | +0.887 to +0.935 | strong, positive | 96 / 39 / 0 / 1 |
| P7 | DMV region | 2020-2024 | 301 | +0.906 | +0.874 to +0.930 | strong, positive | 79 / 64 / 0 / 2 |
| P7 | DMV region | change | 293 | +0.510 | +0.408 to +0.601 | strong, positive | 96 / 56 / 0 / 1 |
| P8 | Virginia | 2015-2019 | 470 | +0.904 | +0.873 to +0.929 | strong, positive | 275 / 150 / 0 / 8 |
| P8 | Virginia | 2020-2024 | 463 | +0.894 | +0.859 to +0.924 | strong, positive | 268 / 166 / 0 / 6 |
| P8 | Virginia | change | 454 | +0.208 | +0.109 to +0.302 | weak, positive | 277 / 161 / 0 / 11 |
| P8 | Maryland | 2015-2019 | 292 | +0.925 | +0.903 to +0.942 | strong, positive | 133 / 47 / 0 / 5 |
| P8 | Maryland | 2020-2024 | 291 | +0.902 | +0.868 to +0.928 | strong, positive | 126 / 58 / 0 / 2 |
| P8 | Maryland | change | 284 | +0.343 | +0.224 to +0.450 | moderate, positive | 133 / 54 / 0 / 6 |
| P8 | District of Columbia | 2015-2019 | 22 | +0.740 | +0.455 to +0.881 | strong, positive | 30 / 5 / 0 / 0 |
| P8 | District of Columbia | 2020-2024 | 21 | +0.732 | +0.392 to +0.911 | strong, positive | 31 / 4 / 0 / 1 |
| P8 | District of Columbia | change | 21 | −0.001 | −0.446 to +0.466 | no clear relationship | 30 / 6 / 0 / 0 |
| P8 | All three states | 2015-2019 | 784 | +0.910 | +0.890 to +0.927 | strong, positive | 438 / 202 / 0 / 13 |
| P8 | All three states | 2020-2024 | 775 | +0.896 | +0.873 to +0.915 | strong, positive | 425 / 228 / 0 / 9 |
| P8 | All three states | change | 759 | +0.274 | +0.203 to +0.346 | weak, positive | 440 / 221 / 0 / 17 |
| P8 | DMV region | 2015-2019 | 315 | +0.899 | +0.865 to +0.924 | strong, positive | 110 / 19 / 0 / 2 |
| P8 | DMV region | 2020-2024 | 314 | +0.891 | +0.858 to +0.916 | strong, positive | 102 / 29 / 0 / 1 |
| P8 | DMV region | change | 309 | +0.383 | +0.274 to +0.488 | moderate, positive | 110 / 25 / 0 / 2 |
| P9 | Virginia | 2015-2019 | 482 | +0.797 | +0.751 to +0.837 | strong, positive | 360 / 54 / 0 / 7 |
| P9 | Virginia | 2020-2024 | 484 | +0.804 | +0.757 to +0.844 | strong, positive | 329 / 83 / 0 / 7 |
| P9 | Virginia | change | 473 | +0.261 | +0.167 to +0.347 | weak, positive | 362 / 57 / 0 / 11 |
| P9 | Maryland | 2015-2019 | 297 | +0.805 | +0.745 to +0.853 | strong, positive | 145 / 29 / 0 / 6 |
| P9 | Maryland | 2020-2024 | 289 | +0.755 | +0.680 to +0.812 | strong, positive | 123 / 61 / 0 / 4 |
| P9 | Maryland | change | 286 | +0.289 | +0.172 to +0.393 | weak, positive | 145 / 39 / 0 / 7 |
| P9 | District of Columbia | 2015-2019 | 22 | +0.785 | +0.464 to +0.944 | strong, positive | 30 / 5 / 0 / 0 |
| P9 | District of Columbia | 2020-2024 | 22 | +0.885 | +0.659 to +0.974 | strong, positive | 30 / 4 / 0 / 1 |
| P9 | District of Columbia | change | 22 | +0.107 | −0.341 to +0.575 | no clear relationship | 30 / 5 / 0 / 0 |
| P9 | All three states | 2015-2019 | 801 | +0.797 | +0.761 to +0.830 | strong, positive | 535 / 88 / 0 / 13 |
| P9 | All three states | 2020-2024 | 795 | +0.791 | +0.753 to +0.824 | strong, positive | 482 / 148 / 0 / 12 |
| P9 | All three states | change | 781 | +0.286 | +0.218 to +0.356 | weak, positive | 537 / 101 / 0 / 18 |
| P9 | DMV region | 2015-2019 | 315 | +0.868 | +0.823 to +0.901 | strong, positive | 113 / 15 / 0 / 3 |
| P9 | DMV region | 2020-2024 | 315 | +0.824 | +0.769 to +0.867 | strong, positive | 94 / 34 / 0 / 3 |
| P9 | DMV region | change | 310 | +0.272 | +0.167 to +0.375 | weak, positive | 113 / 20 / 0 / 3 |
| P10 | Virginia | 2015-2019 | 489 | +0.802 | +0.752 to +0.845 | strong, positive | 376 / 30 / 0 / 8 |
| P10 | Virginia | 2020-2024 | 489 | +0.815 | +0.767 to +0.855 | strong, positive | 360 / 47 / 0 / 7 |
| P10 | Virginia | change | 482 | +0.172 | +0.077 to +0.265 | weak, positive | 378 / 31 / 0 / 12 |
| P10 | Maryland | 2015-2019 | 298 | +0.816 | +0.761 to +0.859 | strong, positive | 154 / 19 / 0 / 6 |
| P10 | Maryland | 2020-2024 | 298 | +0.805 | +0.749 to +0.850 | strong, positive | 140 / 35 / 0 / 4 |
| P10 | Maryland | change | 295 | +0.183 | +0.054 to +0.306 | weak, positive | 154 / 21 / 0 / 7 |
| P10 | District of Columbia | 2015-2019 | 22 | +0.673 | +0.267 to +0.925 | strong, positive | 32 / 3 / 0 / 0 |
| P10 | District of Columbia | 2020-2024 | 21 | +0.658 | +0.253 to +0.911 | strong, positive | 29 / 6 / 0 / 1 |
| P10 | District of Columbia | change | 21 | +0.008 | −0.489 to +0.477 | no clear relationship | 32 / 4 / 0 / 0 |
| P10 | All three states | 2015-2019 | 809 | +0.817 | +0.781 to +0.848 | strong, positive | 562 / 52 / 0 / 14 |
| P10 | All three states | 2020-2024 | 808 | +0.822 | +0.790 to +0.852 | strong, positive | 529 / 88 / 0 / 12 |
| P10 | All three states | change | 798 | +0.168 | +0.096 to +0.243 | weak, positive | 564 / 56 / 0 / 19 |
| P10 | DMV region | 2015-2019 | 315 | +0.878 | +0.839 to +0.907 | strong, positive | 118 / 10 / 0 / 3 |
| P10 | DMV region | 2020-2024 | 319 | +0.867 | +0.832 to +0.894 | strong, positive | 102 / 22 / 0 / 3 |
| P10 | DMV region | change | 313 | +0.256 | +0.136 to +0.364 | weak, positive | 118 / 12 / 0 / 3 |

Boundary sensitivity check: all three states, leaving out ZIP areas whose boundary changed in 2020.

| Pair | Period | ZIP areas | ρ | 95% interval | Words | Main ρ |
|---|---|---:|---:|---|---|---:|
| P1 | 2015-2019 | 661 | −0.731 | −0.773 to −0.684 | strong, negative | −0.742 |
| P1 | change | 571 | −0.118 | −0.204 to −0.040 | weak, negative | −0.110 |
| P2 | 2015-2019 | 672 | −0.808 | −0.836 to −0.777 | strong, negative | −0.808 |
| P2 | change | 572 | −0.086 | −0.162 to −0.005 | little or no relationship, negative | −0.080 |
| P3 | 2015-2019 | 651 | +0.472 | +0.408 to +0.537 | moderate, positive | +0.437 |
| P3 | change | 549 | +0.070 | −0.014 to +0.157 | no clear relationship | +0.053 |
| P4 | 2015-2019 | 648 | +0.804 | +0.769 to +0.834 | strong, positive | +0.767 |
| P4 | change | 553 | +0.183 | +0.096 to +0.263 | weak, positive | +0.154 |
| P7 | 2015-2019 | 635 | +0.937 | +0.922 to +0.949 | strong, positive | +0.934 |
| P7 | change | 601 | +0.395 | +0.320 to +0.468 | moderate, positive | +0.398 |
| P8 | 2015-2019 | 673 | +0.910 | +0.888 to +0.928 | strong, positive | +0.910 |
| P8 | change | 663 | +0.294 | +0.210 to +0.371 | weak, positive | +0.274 |
| P9 | 2015-2019 | 679 | +0.836 | +0.805 to +0.861 | strong, positive | +0.797 |
| P9 | change | 668 | +0.310 | +0.232 to +0.383 | moderate, positive | +0.286 |
| P10 | 2015-2019 | 681 | +0.842 | +0.805 to +0.873 | strong, positive | +0.817 |
| P10 | change | 675 | +0.156 | +0.073 to +0.240 | weak, positive | +0.168 |

<!-- RESULTS:END -->

## Sources and credits

- U.S. Census Bureau: American Community Survey 5-year estimates (2015-2019, 2020-2024); 2010 and 2020 Census blocks and relationship files; Census geocoder.
- National Center for Education Statistics, Common Core of Data, and Model Estimates of Poverty in Schools (MEPS), both via the Urban Institute Education Data Portal. Schools' census tracts: Urban Institute NHGIS geocoding (ODC-By).
- HRSA ZIP-to-ZCTA crosswalk.
- Home values: Zillow Home Value Index (ZHVI), Zillow Research.

## Changes after approval of the plan

None. The analysis follows `analysis_plan_v2.md` as approved on 2026-12-12.
