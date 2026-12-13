# Data dictionary

Source: Urban Institute Education Data Portal API (`https://educationdata.urban.org/api/v1`), CCD data. Everything under "Verified" below comes from Urban's own metadata (`docs/codebook/api-variables.json`, `api-endpoints.json`) or from live API calls made on 2026-11-23. Cleaning rules are added here as each silver step is built, each with a before-and-after example.

## Endpoints used

| Dataset | Path | One row is | Years listed by Urban |
|---|---|---|---|
| School directory | `/schools/ccd/directory/{year}/` | a school in a year | 1986-2024 |
| Enrollment by grade | `/schools/ccd/enrollment/{year}/grade-{n}/` | a school and grade in a year | 1986-2024 |
| Enrollment by grade and race | `/schools/ccd/enrollment/{year}/grade-{n}/race/` | a school, grade and race in a year | 1986-2024. Every grade pulled since D-033 (2026-12-03); before that grade 99 (the total) only |
| District directory (not in v1) | `/school-districts/ccd/directory/{year}/` | a district in a year | 1986-2024 |

State filter: `?fips=51` (Virginia). Each response holds up to 10,000 records, with a `next` link.

## Year

`year` is the "Academic year (fall semester)": the year the academic year begins, so 2013 means 2013-14 (Urban's variable description). Genie instructions must say this. Virginia data exists for 2015-2024 (2025: directory returns 0 rows, enrollment returns HTTP 500).

## Missing-value codes (from the codebook, applies to the variables checked)

| Code | Meaning | Silver status |
|---|---|---|
| -1 | Missing/not reported | `missing` |
| -2 | Not applicable | `not_applicable` |
| -3 | Suppressed data | `suppressed` |

Observed in the live API for Virginia 2015-2024, grade 99: no negative enrollment codes. The API returned JSON `null` enrollment instead (1 row in 2020, 5 in 2021, 15 in 2022). Silver must treat `null` as its own case and record it as `missing`, unless the codebook or Urban says otherwise. To confirm before cleaning.

## Grade codes (`grade`)

-1 Pre-K | 0 Kindergarten | 1-13 grades 1-13 | 14 Adult education | 15 Ungraded | **99 Total (all grades)** | 999 Not specified.

The 99 row must never be summed with the individual grades.

URL spelling (tested against the live API, Virginia 2022): Pre-K is `grade-pk` (rows carry `grade = -1`; `grade--1` returns HTTP 500). Kindergarten is `grade-0` (also `grade-k`, identical). Grades 1-12 return rows. Grades 13, 14, 15 and 999 returned 0 rows for Virginia 2022, but the pull script still requests them for every year.

Row counts per grade code, Virginia 2022: -1: 1,087 | 0: 1,138 | 1: 1,139 | 2: 1,140 | 3: 1,141 | 4: 1,140 | 5: 1,125 | 6: 542 | 7: 423 | 8: 408 | 9: 353 | 10: 353 | 11: 352 | 12: 352 | 99: 1,884. Total 12,577 rows.

Reconciliation (Virginia 2022): the sum of non-null enrollment over the individual grade rows is 1,260,351, exactly equal to the sum over the grade-99 rows (1,260,351). 211 grade-level rows have `null` enrollment.

## Race codes (`race`)

1 White | 2 Black | 3 Hispanic | 4 Asian | 5 American Indian or Alaska Native | 6 Native Hawaiian or other Pacific Islander | 7 Two or more races | 8 Nonresident alien | 9 Unknown | 20 Other | **99 Total** | -1/-2/-3 as above. Urban notes that CCD used five categories through 2007 and seven since 2008.

## Sex (`sex`)

1 Male | 2 Female | 3 Gender not identified | 9 Unknown | 99 Total. The by-grade endpoint returns `race = 99` and `sex = 99` on every row.

## IDs

- `ncessch`: string, 12 characters (checked on all 2,159 Virginia schools in 2024). `ncessch_num` is the same ID as an integer.
- `leaid`: string, 7 characters. The first 2 digits are the state FIPS.
- Virginia's FIPS code is 51, so Virginia IDs start with 5 and cannot lose a leading zero. Padding matters only for states with FIPS below 10 (multi-state design), so it stays as a tested safety function.

## Directory fields available (Virginia, 2024 response)

`school_name`, `lea_name`, `leaid`, `ncessch`, `school_status`, `school_level`, `school_type`, `charter`, `virtual`, `urban_centric_locale`, `county_code`, `lowest_grade_offered`, `highest_grade_offered`, `title_i_status`, `title_i_eligible`, `title_i_schoolwide`, `magnet`, `enrollment`, `free_lunch`, `teachers_fte`, plus addresses and coordinates. Category code tables (`school_status`, `school_level`, `urban_centric_locale`, and so on) are in `api-variables.json` and are to be loaded into silver dimension tables.

## Coverage facts found in live data (Virginia, 2026-11-23)

| Fact | Detail |
|---|---|
| Title I | `title_i_status`, `title_i_eligible` populated 2015-2021 only. All empty 2022-2024. `title_i_schoolwide` follows the same pattern. `magnet` is empty in 2024. |
| Enrollment rows | Schools with a grade-99 row: about 1,860-1,880 in 2015-2017 and 2022-2024, about 2,112-2,121 in 2018-2020, 1,948 in 2021. Directory has 2,128-2,163 schools per year. |
| Total enrollment (grade 99, sum of non-null) | 2015: 1,283,548 | 2016: 1,286,853 | 2017: 1,291,462 | 2018: 1,289,367 | 2019: 1,296,941 | 2020: 1,251,627 | 2021: 1,244,624 | 2022: 1,260,351 | 2023: 1,258,852 | 2024: 1,257,315. Not yet compared with VDOE. |
| Divisions | 209 distinct `leaid` in the 2024 directory, of which 131 are regular school divisions. Resolved with the district directory, see "Divisions" below. |
| Enrollment vs directory | Every school with an enrollment row is in that year's directory. Directory schools without enrollment: 299 in 2024. |

## Cleaning rules (silver)

Built by `sql/silver/*.sql`. Every rejected row goes to `silver.quarantine` with a reason; nothing is dropped silently. The examples are real rows unless marked as a test case.

| # | Rule | Before (bronze, as delivered) | After (silver) |
|---|---|---|---|
| 1 | Trim and left-pad IDs to 12 (school) and 7 (district) digits; a blank becomes missing | Test case: `ncessch = '10000000001'` with `fips = '1'` | `ncessch = '010000000001'` |
| 2 | `try_cast` every number: a bad value becomes NULL and is caught by a rule, never a crash | `year = '2022'` (string) | `year = 2022` (INT) |
| 3 | Special values: a null or a negative code becomes NULL plus `enrollment_status` (`reported`, `missing`, `not_applicable`, `suppressed`) | School `510003802280`, grade 3, 2022: `enrollment = null` | `enrollment = NULL`, `enrollment_status = 'missing'` |
| 4 | The grade 99 "Total" row goes to its own table (`silver.enrollment_total`) and is never in `silver.enrollment` | `grade = '99'` row | Row in `enrollment_total`; 0 rows with `grade_code = 99` in `enrollment` |
| 5 | One row per key: the latest `_ingested_at` wins (ties: the later `_source_file`). Losers are quarantined as `duplicate_loser` | Test case: two rows for one school, year and grade | Newest row kept |
| 6 | State check (state-ready): the first two digits of the school and district IDs must equal `fips`, otherwise `state_mismatch` | Test case: `ncessch = '240000000001'`, `fips = '51'` | Quarantined |
| 7 | Decode categories through lookup tables built from the codebook (`dim_*`) | School `510009000030`, 2019: `school_level = '3'`, `school_status = '1'`, `urban_centric_locale = '13'`, `charter = '1'`, `title_i_status = '6'` | `High`, `Open`, `City, small`, `is_charter = true`, `School is not eligible for either Title I Targeted Assistance or Schoolwide program` |
| 8 | `is_school_division` is true when the agency is a "Regular local school district" (`agency_type` 1) in any year | Greensville County (`5101740`): type 3 in 2015-2016, type 1 after | `true` in all years |
| 9 | Quarantine rows with a missing key (`missing_key`), an impossible year (`bad_year`, outside 2000-2100), a malformed ID (`bad_id_format`), an unknown grade (`unknown_grade`), a race or sex other than the total (`unexpected_breakdown`), a non-numeric enrollment (`bad_enrollment_value`) or a value below -3 (`unknown_special_value`) | Test cases only: the real data triggers none of these | `silver.quarantine`, with the whole row as JSON |

| 10 | Race rows: when a school's race total (race 99) is missing, the race groups arrive as `0`. Those zeros are not real, so they become NULL with status `missing`. The race 99 row goes to `silver.enrollment_race_total` and is never in `silver.enrollment_race` | School `510003802280`, 2022: race 1 `0`, race 2 `0`, race 99 `null` | White `NULL`, Black `NULL`, both status `missing` |

Notes:
- Urban delivers `null`, not -1/-2/-3, for missing enrollment in 2020-2022. Silver reads null as `missing`. The codebook does not say whether those nulls mean missing or suppressed.
- Categorical codes below zero keep their meaning through the decoded label (for example `Not applicable`), so no information is lost.
- Title I is NULL for 2022-2024 because Urban delivers no values.
- Left out on purpose: test scores, budgets and staffing. No teacher or finance columns are kept.

## Gold tables now (v2, live since 2026-12-13)

The live Genie space "DMV School Explorer" and the app read these 12 tables, plus `dataset_info` for the app's "data as of" line. Virginia, Maryland and DC, school years 2015-16 to 2024-25. Every column is commented in Unity Catalog (`sql/gold/900_comments_and_keys.sql`). The sections below say how each group was built: the v1 section for the enrollment tables (renamed for three states, see "v2: Virginia, Maryland and DC"), "v2 school measures" and "v2 neighborhood layer".

| Table | One row is | Rows |
|---|---|---|
| `gold.state_year_enrollment` | a state in a year (DC counts as a state) | 30 |
| `gold.district_year_enrollment` | a school district in a year (each DC public charter school is its own district) | 2,158 |
| `gold.school_year_profile` | a school in a year, with its address, coordinates and ZIP code | 38,158 |
| `gold.district_year_grade` | a district, grade and year | 26,253 |
| `gold.school_openings_closings` | a school ID | 4,055 |
| `gold.district_year_demographics` | a district, race group and year | 17,045 |
| `gold.district_year_grade_demographics` | a district, grade, race group and year | 207,438 |
| `gold.district_year_measures` | a district in a year: teachers, students per teacher, SAIPE child poverty | 2,158 |
| `gold.school_year_measures` | a school in a year: MEPS student poverty, reported lunch counts | 38,158 |
| `gold.dmv_jurisdiction` | one of the 23 counties and cities of the DMV region | 23 |
| `gold.school_neighborhood_poverty` | a school in a period: poverty of its census tract | 7,830 |
| `gold.area_profile` | a 2020 ZIP area in a period: ACS income, rent, home value, poverty, residents' race, Zillow, and the schools located there | 2,874 |
| `gold.dataset_info` | the whole dataset (1 row); not in the Genie space | 1 |

`area_correlations` (166 rows, Phase 4) stays in `v2_gold` only: it backs `docs/findings.md` and is not in the Genie space. The v1 tables are kept unchanged in `v1_gold` for the archived v1 space.

## Gold tables in v1 (Virginia only; kept in `v1_gold`)

Designed around the benchmark questions in `eval/questions.csv`. One grain per table, plain column names, every column commented (see `sql/gold/900_comments_and_keys.sql`), informational primary keys on all seven, foreign keys from the child tables to `division_year_enrollment`. `school_year` is the year the school year begins (2023 = 2023-24); `school_year_label` shows it as text.

| Table | One row is | Rows | Answers |
|---|---|---|---|
| `gold.state_year_enrollment` | a state in a year (all agencies) | 10 | statewide trend, kindergarten trend, year-over-year change |
| `gold.division_year_enrollment` | a school division in a year | 1,317 | growth, decline, rankings, comparing named divisions |
| `gold.school_year_profile` | a school in a year | 21,485 | locale, level, charter, Title I (2015-2021), status, enrollment |
| `gold.division_year_grade` | a division, grade and year | 18,514 | kindergarten and grade-level shifts |
| `gold.school_openings_closings` | a school ID | 2,270 | schools opened and closed per year |
| `gold.division_year_demographics` | a division, race group and year | 10,404 | demographic mix and share |
| `gold.division_year_grade_demographics` | a division, grade, race group and year | 146,269 | race and ethnicity for one grade or a grade band (elementary, middle, high). Added 2026-12-03 (D-033) |
| `gold.dataset_info` | the whole dataset (1 row) | 1 | the app's "data as of" line: school years covered, pull date, source. Not in the Genie space. Added 2026-12-02 |

Gold is built in the staging schema `gold_next`, checked there by the 23 gold rules, and published to `gold` only when they all pass (D-035). `gold_next` keeps the last staged build; the app and Genie read only `gold`.

Rules built into gold:
- **Division** = a regular local school district in any year (132). `division_name` is the agency's LATEST name for every year, so one division has one name. `division_type` is County, City or Other (Other: Alleghany Highlands, Colonial Beach, West Point, whose names say neither).
- **State total** includes every agency; division totals leave out regional, specialized and state-operated agencies (0.005% to 0.024% of students).
- **Year-over-year change** compares with the previous calendar year, so a gap year gives NULL. `large_swing_flag` marks one-year changes of 15% or more (11 division-years), which can come from mergers or reporting changes.
- **Covington High also shows the limit of the `changed_agency` flag:** it moved in 2022 and then really closed in 2023, so it is both an agency changer and a permanent closing (D-025).
- **Openings and closings** come from the directory status, not from first and last appearance. A school's ID starts with its agency's ID, so a school that changes agency gets a new ID (Covington High: `510099000367` until 2021, `510015200367` from 2022, status "Changed agency"). `opened_school_year` is the first year with status New; `closed_school_year` is the last listed year only when the last status is Closed (121 permanent closings); `had_temporary_closed_status` marks 10 schools that show Closed and return; `changed_agency` marks 2 schools that moved. 72 schools first appear as "Future", which is why the first listed year is not the opening year.
- **Race shares** are percent of the students whose race was reported (0 to 100), summing to 100 per division and year. The Unknown group exists for only some schools.
- **Race by grade (D-033).** `grade_band` groups grades as Pre-K, Elementary (K-5), Middle (6-8), High (9-12) and Other (grade 13, adult education, ungraded, not specified). A band is a grade range, not the students of schools called elementary: divisions organise schools differently. `pct_of_grade_enrollment` is a share within one grade; for a band, sum the enrollment and divide (never average the shares). Race by grade matched the other sources exactly on the first load: every school-grade's race groups add up to its race total, and every grade's race total equals that grade's enrollment from the grade endpoint (0 of 106,548 school-grades differ).
- **Title I** is empty for 2022-2024. `is_title_i_eligible` is true for status codes 1 to 5 (eligible for targeted assistance or schoolwide) and false for code 6 (not eligible).
- **Benchmark caveat.** The gold SQL for "fastest-growing" uses percent change from 2015 to the latest year. Its top answer is Radford City at +99.94% (1,661 to 3,321), driven by the unexplained 2020 jump listed under known data issues. The gold SQL encodes the documented definition, not a claim about true growth.

## v2: Virginia, Maryland and DC (built 2026-12-11, D-041)

v2 was built in the `v2_` schemas (`v2_bronze`, `v2_silver`, `v2_gold_next`, `v2_gold`, `v2_ops`; raw files in the volume `v2_bronze.raw`) and moved into the live schemas at the switch-over on 2026-12-13 ([`switchover_v2.md`](switchover_v2.md)). The counts in this section and the two below are from the build; the live tables match them.

**Pull.** 120 files (4 datasets, 3 states, 2015-2024), 2,404,679 rows: Virginia 1,271,837, Maryland 972,727, DC 160,115. The 40 Virginia files are byte-identical to v1's (same SHA-256), so the source has not changed since v1. Bronze 5 of 5, silver 25 of 25 and gold 23 of 23 rules pass.

**Renamed for three states.** "Division" became "district" everywhere in gold; Virginia's word stays as a synonym in the column comments.

| v1 name | v2 name |
|---|---|
| `gold.division_year_enrollment` | `gold.district_year_enrollment` |
| `gold.division_year_grade` | `gold.district_year_grade` |
| `gold.division_year_demographics` | `gold.district_year_demographics` |
| `gold.division_year_grade_demographics` | `gold.district_year_grade_demographics` |
| `division_name`, `pct_of_division_enrollment` | `district_name`, `pct_of_district_enrollment` |
| `division_type` (County, City, Town, Other from the name) | `jurisdiction_type` (same values; empty for charter districts) |
| `school_year_profile.is_regular_school_division` | `school_year_profile.in_school_district` |
| `silver.district_year.is_school_division` | `silver.district_year.is_school_district` |
| `dataset_info.state_name` | `dataset_info.states` (for example "District of Columbia, Maryland, Virginia") |

New columns: `district_type` (Regular or Charter) on every district table and on `school_year_profile`; `state_fips` and `state_name` on the grade and race district tables; in silver, `enrollment_total.total_source`, `adult_education_enrollment`, `reported_total_enrollment` and `reported_enrollment_status`.

| v2 gold table | Rows |
|---|---|
| `state_year_enrollment` | 30 |
| `district_year_enrollment` | 2,158 |
| `school_year_profile` | 38,158 |
| `district_year_grade` | 26,253 |
| `school_openings_closings` | 4,055 |
| `district_year_demographics` | 17,045 |
| `district_year_grade_demographics` | 207,438 |
| `dataset_info` | 1 |

**Districts.** A school district is an agency that is a regular district (Urban `agency_type` 1) or a charter district (7) in any year; `district_type` comes from its latest such year.

| State | Regular | Charter | Left out (state-run and other agencies) |
|---|---|---|---|
| Virginia | 132 (131 in 2024-25) | 0 | regional, specialized and state-operated programs, at most 0.024% of students |
| Maryland | 24 | 0 | the SEED School (a state boarding school), at most 0.046% |
| DC | 1 (DCPS) | 77 (60 in 2024-25): each public charter school is its own district | youth-services, jail and other state-run programs, at most 0.182% |

DC listed four new charter schools (Washington Leadership Academy, Breakthrough Montessori, Goodwill Excel Center and Rocketship DC) as *regular* districts in 2015-16, the year before they opened, and one more (Sustainable Futures) in 2016-17. Taking the type from the latest year makes them Charter. Maryland's 50 charter schools are run within county districts, so they are not districts of their own. Title I status is filled for 2015-2021 in all three states, as in v1.

**Total enrollment = every grade except adult education (D-041).** Urban's grade 99 total for DC is inconsistent: in 2015-16 it leaves out adult education (4,368) and ungraded students (393), and from 2016-17 it includes them. DC's race breakdown never includes adult learners. So silver computes each school's total as the sum of its grades without adult education (grade 14) whenever the school has grade detail, and keeps Urban's total otherwise. Virginia and Maryland report no adult education, and their grade 99 totals equal their grade sums school by school, so **their totals are unchanged**: Virginia's 10 statewide totals equal v1's exactly. For DC, 2015-16 gains its 393 ungraded students and later years lose 400 to 620 adult learners a year. DC's adult-only schools (for example Carlos Rosario) show 0. The gold grade tables leave out adult education too.

| DC | v2 total (this project) | Urban grade 99 total |
|---|---|---|
| 2015-16 | 83,011 | 82,618 |
| 2016-17 | 84,970 | 85,593 |
| 2019-20 | 89,055 | 89,524 |
| 2023-24 | 92,657 | 93,112 |
| 2024-25 | 93,638 | 94,038 |

**Known DC source quirks, left as delivered and counted by the rules (a new case fails):**
- 2019-20: in 8 schools, 9 students in Urban's race data have "grade not specified" (999) and no grade row, so race groups exceed the total by 1 or 2. In gold this is 3 district-years: DCPS (by 7), Paul PCS and Stokes PCS (by 1 each).
- The Next Step PCS 2015-16: its total is "not applicable", so 4 all-grades race groups are empty while the same groups by grade are 0.
- DC's charter districts swing by 15% or more in a year often (105 district-years), because they are small and open, grow and close. The large-swing warning counts regular districts only; Virginia's 11 known swings are unchanged and Maryland has none.

**Benchmark after the rename.** Every distinct gold query in the three Virginia benchmark files (33) was run old (v1 SQL on `gold`) and new (renamed SQL on `v2_gold`, with every gold table limited to Virginia): all 33 return identical rows. The question wording is unchanged. Several Virginia questions do not name the state (for example "Which five school divisions gained the most students…"); with three states in gold they become ambiguous, which is decided in Phase 5.

### Outside check: Maryland and DC (2026-12-11)

**Maryland** against MSDE's September 30 enrollment (MSDE, Table 12 of its January 2025 enrollment report, as quoted in a search summary; 2023 also in an MSDE Board presentation):

| Urban year | This project | MSDE | Difference |
|---|---|---|---|
| 2015 | 879,587 | 879,601 | -14 |
| 2016 | 886,215 | 886,221 | -6 |
| 2017 | 893,684 | 893,689 | -5 |
| 2018 | 896,827 | 896,837 | -10 |
| 2019 | 909,404 | 909,414 | -10 |
| 2020 | 882,527 | 882,538 | -11 |
| 2021 | 881,461 | 881,471 | -10 |
| 2022 | 889,960 | 889,971 | -11 |
| 2023 | 890,122 | 890,137 | -15 |
| 2024 | 891,525 | 891,553 | -28 |

Within 28 students (0.003%) every year.

**DC** against OSSE and the DC Public Charter School Board. DC's own counts include adult learners and come from DC's audited October count, so they are compared by sector, with adult learners taken out:
- **DCPS 2024-25:** OSSE's preliminary count is 52,036. This project has 51,635 without adult education, plus 395 DCPS adult learners = 52,030 (6 fewer).
- **Charter schools:** the Charter Board reports 47,566 (2023-24) and 47,861 (2024-25), of which 5,551 and 5,724 are adult learners. Without them: 42,015 and 42,137. This project has 41,741 and 41,833, about 0.7% lower, plausibly the difference between CCD's October 1 count and DC's audited count.

Sources: [MSDE enrollment publications](https://msde.maryland.gov/staff-and-students-publications), [OSSE enrollment audit](https://osse.dc.gov/page/2024-25-school-year-enrollment-audit-report-and-data), [OSSE 2024 enrollment release](https://osse.dc.gov/release/mayor-bowser-highlights-continued-growth-public-school-enrollment-ahead-2024-edfest), [DC PCSB data](http://dcpcsb.org/data/).

## v2 school measures (built 2026-12-11, D-042)

Teachers, students per teacher, MEPS school poverty and SAIPE child poverty for Virginia, Maryland and DC. Decisions: D-042.

### Sources pulled

| Source | Urban endpoint | Years | Rows (3 states) | Raw folder |
|---|---|---|---|---|
| MEPS, Model Estimates of Poverty in Schools (Urban Institute) | `schools/meps/{year}/` | 2015-2022 (2022 = 2022-23) | 28,083 | `meps/schools/` |
| SAIPE, Small Area Income and Poverty Estimates (Census) | `school-districts/saipe/{year}/` | 2015-2024 | 1,617 | `saipe/districts/` |

SAIPE areas per year: Virginia 137 (136 from 2022, after Covington merged into Alleghany Highlands), Maryland 24, DC 1 (DC Public Schools, covering all of DC).

### Fields brought back from the directories

| Silver column | Source field | Notes |
|---|---|---|
| `school_year.teachers_fte` | `teachers_fte` | School teacher FTE. Kept for the cross-check only; Virginia has about 150 schools a year without it. |
| `school_year.free_lunch`, `reduced_price_lunch`, `free_or_reduced_price_lunch`, `direct_certification` | same | As reported; -1/-2/-3 become NULL. |
| `school_year.lunch_program_code`, `lunch_program` | `lunch_program` | Decoded through `dim_lunch_program` (2 = CEP). |
| `school_year.zip` | `zip_location` | First 5 digits. Every school has one. |
| `school_year.latitude`, `longitude` | same | 7 school-years have none (schools listed the year before they opened); all others are inside the three states. |
| `district_year.teachers_fte` | `teachers_total_fte` | The denominator of students per teacher. |

### Reported lunch figures by state (schools reporting / schools)

| | Free lunch | Direct certification |
|---|---|---|
| Virginia | about 1,830 of 2,150 every year except 2020 (none) | 2022 on only (about 1,830) |
| Maryland | all years except 2016 (2 schools) | none in 2015, about 220 schools 2016-2018, nearly all from 2019 |
| DC | 2015 only | 2016 on, nearly all schools |

### Gold

| Table | Rows | Grain |
|---|---|---|
| `district_year_measures` | 2,158 | district, school year (same rows as `district_year_enrollment`) |
| `school_year_measures` | 38,158 | school, school year (same rows as `school_year_profile`) |

Students per teacher, all districts combined (summed students / summed teachers, 2015-2024): Virginia 14.3, Maryland 14.5, DC Public Schools 11.6, DC charter districts 11.9. 12 district-years are flagged as suspect (outside 5-30), 26 have students but no teacher count.

SAIPE child poverty, examples: DC Public Schools (all of DC) 28.8% in 2015, 24.6% in 2024; Montgomery County 8.4% and Prince George's County 11.9% in 2024; Fairfax County with Fairfax City 6.9% in 2015.

MEPS, share of students in schools with an estimate, 2015-2022: Virginia 99.2-100% except 2020-21 (87.7%), Maryland 99.7-100%, DC 98.5-99.8%. Statewide MEPS weighted by students: Virginia 11.3-14.1%, Maryland 10.6-13.6%, DC 17.0-25.2%. Rows without an estimate are schools with no students.

### SAIPE areas served by another district (`silver.saipe_area_district`)

| SAIPE area | Served by |
|---|---|
| James City County (5100036) | Williamsburg-James City County Public Schools (5104020, which is Williamsburg City's area) |
| Emporia City (5101190) | Greensville County Public Schools (5101740) |
| Fairfax City (5101230) | Fairfax County Public Schools (5101260) |
| Dahlgren (5100022), Quantico (5100023) | Department of Defense schools, not in the data |

### Outside checks (2026-12-11)

- **Teachers vs NCES** (Digest table 208.40, state totals, which also count state agencies). The district-file sums are 0.1-0.4% below NCES:

  | | 2015 | 2017 | 2018 | 2019 |
  |---|---|---|---|---|
  | Virginia (ours / NCES) | 90,110 / 90,255 | 85,830 / 85,936 | 86,851 / 86,974 | 87,107 / 87,147 |
  | Maryland | 59,364 / 59,414 | 60,124 / 60,175 | 60,644 / 60,699 | 61,429 / 61,485 |
  | DC | 6,765 / 6,789 | 6,641 / 6,659 | 7,290 / 7,312 | 7,386 / 7,409 |

  Virginia's drop between 2015 and 2017 is in NCES's figures too. Virginia 2022 (92,577, up from 86,898) could not be checked against a published total yet.
- **SAIPE vs the Census SAIPE API** (`timeseries/poverty/saipe/schdist`): identical for DC Public Schools 2015 and 2024, the six Virginia areas in the mapping (2015), and Montgomery and Prince George's 2024.


## v2 neighborhood layer (built 2026-12-12, D-043, D-044)

Census income, poverty, housing and race by ZIP area, Zillow home values, and the poverty of each school's census tract, for all of DC, MD and VA in two periods. Decisions: D-043 (raw to silver), D-044 (gold).

### Sources

| Source | What | Raw folder | Credit |
|---|---|---|---|
| ACS 5-year 2015-2019 and 2020-2024 (Census API) | by ZIP area (ZCTA): income, rent, home value medians; poverty; owners and renters; race and Hispanic origin; with 90% margins of error. By tract: poverty (B17001) | `census/acs_zcta/`, `census/acs_tract/` | U.S. Census Bureau |
| 2010 and 2020 Census blocks and relationship files | block populations, block ZIP areas, 2010-to-2020 block overlaps, ZIP-area parts by state | `census/` | U.S. Census Bureau |
| Census geocoder | the 2020 tract of the 22 schools new in 2024-25 | `census/school_tracts_2024/` | U.S. Census Bureau |
| Urban Institute NHGIS geocoding | each school's 2010 and 2020 tract, 2015-2023 | `urban/nhgis/` | Urban Institute (ODC-By) |
| HRSA ZIP-to-ZCTA crosswalk (2025) | the ZIP area of every postal ZIP code | `hrsa/` | HRSA |
| Zillow Home Value Index (ZHVI, all homes, middle third, smoothed, seasonally adjusted), by ZIP, monthly | downloaded by hand | `zillow/` | Zillow Research |

### Silver

| Table | Grain |
|---|---|
| `acs_zcta` | ZIP area, period (2010 ZIP areas for 2015-2019, 2020 ones for 2020-2024); dollars as published and in 2024 dollars |
| `acs_tract` | tract, period |
| `cpi_u_rs` | year (2019, 2024): the R-CPI-U-RS annual averages; factor 1.2307 |
| `school_tract_2010`, `school_tract_2020`, `school_tract_2024` | school, school year |
| `census_block_2010`, `census_block_2020`, `census_block_zcta_2020`, `census_block_rel`, `zcta_state_2010`, `zcta_state_2020` | blocks, block overlaps and ZIP-area parts by state |
| `zcta_crosswalk_2010_2020` | pair of 2010 and 2020 ZIP areas: residents shared, `share_of_2010`, `share_of_2020` |
| `zcta_2020_geography` | 2020 ZIP area: state and county where most residents live, `in_study`, `boundary_changed` |
| `zip_zcta` | postal ZIP code |
| `zillow_zip` | postal ZIP code: average ZHVI per period with months and status |

### Gold

| Table | Rows | Grain |
|---|---|---|
| `dmv_jurisdiction` | 23 | county or independent city (DC counts as one) |
| `school_neighborhood_poverty` | 7,830 (3,936 early, 3,894 late) | school, period |
| `area_profile` | 2,874 | 2020 ZIP area, period |
| `area_correlations` | 166 (150 main, 16 boundary checks) | pair, scope, period, variant (written by `analysis/area_correlations.py`, outside the gold_next and publish flow; D-045) |

The two periods: `2015-2019` (ACS 2015-2019, Zillow 2015-2019, school years 2015-16 to 2019-20) and `2020-2024` (ACS 2020-2024, Zillow 2020-2024, school years 2020-21 to 2024-25).

**How 2015-2019 reaches 2020 ZIP areas.** ACS published 2015-2019 on 2010 ZIP areas. Counts are spread over 2020 ZIP areas by where the 2010 ZIP area's 2020 residents live; medians are averaged, weighted by where the 2020 ZIP area's residents came from, and shown only when the 2010 ZIP areas with a value hold 80% of the residents and the converted households number at least 50. `acs_converted_from_2010` is true on these rows. Where the boundary did not change, the converted values match the published ones closely (income within 0.15% at the median).

**Reliability flags** (`_reliability`): `reliable`, `use_with_caution`, `unreliable`, `no_estimate`.

| Kind | reliable | use_with_caution | unreliable |
|---|---|---|---|
| Dollars (CV = MOE / 1.645 / value) | under 15% | 15-30%, or no margin published (top- or bottom-coded) | 30% or more |
| Percents (margin of error) | under 5 points | 5-10 points | 10 points or more |

| | ZIP areas with income, early / late | Unreliable estimates, early / late |
|---|---|---|
| ZIP areas (income, rent, home value, poverty) | 1,259 / 1,247 of 1,437 | 8.1% / 11.4% |
| School tract poverty | every school-period has a tract | 7.1% / 12.1% |

ZIP areas without an income are mostly PO-box, government and very small ones (276 of the 1,437 have under 500 residents in 2020-2024).

**DMV region.** `in_dmv_region` is true for 446 ZIP areas (DC 57, MD 270, VA 119): more than half their 2020 residents live in the 23 jurisdictions.

**Zillow.** `zillow_home_value` is nominal (dollars of each month), unlike the ACS dollars. ZIP areas with a value hold 98.0-99.3% of each state's residents in each period; DC has 22 ZIP areas with a value, the rest are PO-box and government ZIP areas (`not_covered`).

**Students by race and ethnicity** (`students_*_pct`, D-045): the CCD all-grades counts of the ZIP area's schools over the period, beside the residents' ACS shares. **MEPS coverage** (`meps_students_covered_pct`) counts only the school years MEPS publishes (up to 2022-23).

**Schools in a ZIP area** are matched by their address ZIP code: 99.8% of school-years with students match (Virginia 34 and Maryland 2 do not). Students attend schools by attendance zone, so a ZIP area's schools are not the schools its children attend.

**Correlations** (`area_correlations`, Phase 4): Spearman's ρ between a neighborhood and a school column of `area_profile`, with a 95% bootstrap interval, the ZIP areas counted and left out by reason, and the plan's fixed words. Everything is fixed in `docs/analysis_plan_v2.md`; results and figures are in `docs/findings.md`. Genie does not compute or rank with it.

**Examples** (2015-2019 / 2020-2024, income in 2024 dollars):

| ZIP area | Median household income | Poverty | Zillow (nominal) | Schools, students | Average MEPS | Average tract poverty |
|---|---|---|---|---|---|---|
| 20001 (DC) | $142,575 / $138,059 | 14.9% / 13.5% | $678,464 / $680,727 | 16, 4,868 / 18, 5,510 | 21.0 / 19.2 | 13.0 / 13.2 |
| 22201 (Arlington) | $155,464 / $145,000 | 6.2% / 7.3% | $593,395 / $670,836 | 5, 4,632 / 5, 4,234 | 8.2 / 4.3 | 7.3 / 5.7 |


## Divisions (resolved 2026-11-25)

Virginia's 2024 directory lists 209 agencies, but only 131 are regular school divisions (`agency_type` 1). The rest are regional, specialized or state-operated programs (technical centers, Governor's Schools, hospitals, state-operated programs). Agency names change style across years (`ACCOMACK CO PBLC SCHS` became `Accomack County Public Schools`), so display the latest name and join on `leaid`. The district directory (`bronze.ccd_district_directory`) supplies `agency_type`. 132 agencies are regular school divisions in at least one year. Students counted outside those 132 agencies: 97 to 315 per year (0.005% to 0.024%).

## Outside check against VDOE fall membership (2026-11-25, extended 2026-12-02)

VDOE counts students enrolled in public schools on September 30 ("fall membership"). Urban `year` 2023 means the 2023-24 school year (fall 2023), so it lines up with VDOE's 2023-24 count.

**Official statewide figures.** Source: Virginia School Quality Profiles, "Commonwealth of Virginia: At-A-Glance" (https://schoolquality.virginia.gov/virginia-state-quality-profile/commonwealth-virginia-at-a-glance), table "Fall Membership by Student Group", row "All Students".

| Urban year | Urban grade-99 total | VDOE "All Students" | Difference |
|---|---|---|---|
| 2023 | 1,258,852 | 1,262,262 (confirmed on the page, 2026-11-25 and 2026-12-02) | -3,410 (-0.27%) |
| 2024 | 1,257,315 | 1,261,670 (confirmed on the page, 2026-11-25 and 2026-12-02) | -4,355 (-0.35%) |

The page now shows only 2023-24 onward, so the 2022-23 figure (1,263,605, seen in a search summary) can no longer be confirmed there.

**VDOE's own school-level files** (2026-12-02). Source: the Department of Education's "Fall Membership Statistics" datasets on the Virginia Open Data Portal (data.virginia.gov), one CSV per school year with each school's full-time, part-time and total count. Method: sum `Total Count` over all schools. Check of the method: for 2023-24 the sum is 1,261,846, against the official 1,262,262. The school files run 416 students (0.03%) below the official total, so they are a fair check but not the official figure.

| Urban year | Urban grade-99 total | VDOE school file, summed | Difference |
|---|---|---|---|
| 2019 | 1,296,941 | 1,298,012 | -1,071 (-0.08%) |
| 2020 | 1,251,627 | 1,252,752 | -1,125 (-0.09%) |
| 2021 | 1,244,624 | 1,251,970 | -7,346 (-0.59%) |
| 2022 | 1,260,351 | 1,263,342 | -2,991 (-0.24%) |
| 2023 | 1,258,852 | 1,261,846 | -2,994 (-0.24%) |

Reading:
- Urban is a little below VDOE in every year checked, by 0.08% to 0.35%. The one exception is 2021, at 0.59%: that is the year 5 schools have no reported total in the Urban data (see "Coverage facts"), which plausibly explains the wider gap. The cause of the small, steady gap is not known.
- The 2022 total is confirmed against VDOE's own data to within 0.24%, which closes the open item. It is about 0.26% below the unconfirmed official figure.
- The VDOE files were downloaded for this check only and are not committed (same policy as the raw Urban files). Years 2015-2018 were not checked.

## Known data issues (found 2026-11-25, before building gold)

These come from Urban's source data, not from silver cleaning. They change how division-level trends should be read and must reach the Genie instructions.

1. **A division merger.** Covington City Public Schools (`5100990`) has enrollment through 2021 (963 students) and none after. In 2022 its schools Covington High and Jeter-Watson Elementary appear under Alleghany's ID (`5100152`) with status "Changed agency", and Alleghany is renamed Alleghany Highlands Public Schools. Alleghany jumps from 1,911 to 2,878 students (+50.6%); 1,911 + 963 = 2,874. This is consistent with a merger. Divisions reporting enrollment fall from 132 (2015-2021) to 131 (2022-2024).
2. **Unexplained single-year swings.** 11 division-years change by 15% or more in one year (see `sql/ops/manual_checks.sql`, check 14). Examples: Fredericksburg City -45.0% in 2021 and +93.0% in 2022 with the same 5 schools reporting, Radford City +53.5% in 2020 with the same 4 schools, Giles County +53.5% in 2021. Richmond City falls 25.0% in 2021 while schools with a total drop from 54 to 47. The causes are not established. Questions about "fastest-growing" or "fastest-shrinking" divisions can surface these artifacts.
3. **Schools reporting varies by year.** Schools with an all-grades total: 1,857 (2015), 2,112 to 2,121 (2018 to 2020), 1,948 (2021), 1,860 to 1,884 (2022 to 2024). Total students stay steady, so a division's "schools reporting" count must travel with its enrollment.
4. **Missing school totals.** 1 (2020), 5 (2021) and 15 (2022) schools have no enrollment value. Division totals for those years leave those schools out.
5. **Statewide Title I.** Title I fields exist for 2015-2021 only.
