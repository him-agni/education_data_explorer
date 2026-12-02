# Benchmark question review sheet

Generated 2026-11-25 from `eval/questions.csv`. For each question group this shows the wording, the split, what a good answer must do, and what the gold SQL returns today (first rows). Use it to review the 46 questions without writing SQL. The CSV is the source of truth.

**How to read a group**

- `dev` questions may be used to tune Genie. `test` questions are held out and run only once at the end.
- `answer` means Genie should answer. `decline` means it should say the data does not cover it. `ask to clarify` means it should ask which one is meant.

## g01: trend (dev, expected: answer)

- `q001` What was total public school enrollment in Virginia each year since 2015?
- `q002` Show Virginia's total student enrollment by year starting in 2015.
- `q003` How many students attended Virginia public schools each year from 2015 on?

Gold SQL:

```sql
SELECT school_year, total_enrollment FROM gold.state_year_enrollment ORDER BY school_year
```

Result today (10 rows, first 8 shown):

| school_year | total_enrollment |
| ----------- | ---------------- |
| 2015        | 1283548          |
| 2016        | 1286853          |
| 2017        | 1291462          |
| 2018        | 1289367          |
| 2019        | 1296941          |
| 2020        | 1251627          |
| 2021        | 1244624          |
| 2022        | 1260351          |

Your review: keep

## g02: ranking (dev, expected: answer)

- `q004` Which five school divisions gained the most students between 2015 and the latest year?
- `q005` Top 5 divisions by increase in headcount since 2015.
- `q006` Which school districts added the most students from 2015 to now?

Gold SQL:

```sql
WITH first_year AS (
  SELECT leaid, division_name, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = 2015
),
last_year AS (
  SELECT leaid, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_enrollment)
)
SELECT f.division_name, f.e AS enrollment_2015, l.e AS enrollment_latest, l.e - f.e AS change
FROM first_year AS f INNER JOIN last_year AS l ON l.leaid = f.leaid
ORDER BY change DESC
LIMIT 5
```

Result today (5 rows):

| division_name                        | enrollment_2015 | enrollment_latest | change |
| ------------------------------------ | --------------- | ----------------- | ------ |
| Loudoun County Public Schools        | 76202           | 81486             | 5284   |
| Chesterfield County Public Schools   | 59659           | 64194             | 4535   |
| Stafford County Public Schools       | 27841           | 31812             | 3971   |
| Arlington County Public Schools      | 25364           | 27950             | 2586   |
| Prince William County Public Schools | 87793           | 90242             | 2449   |

Your review: Add this too - which school district showed largest increase in number of students from 2015

## g03: ranking (test, expected: answer)

- `q007` Which five divisions shrank the most, in percent, from 2015 to the latest year?
- `q008` What are the five fastest-shrinking school divisions by percent change since 2015?

Gold SQL:

```sql
WITH first_year AS (
  SELECT leaid, division_name, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = 2015
),
last_year AS (
  SELECT leaid, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_enrollment)
)
SELECT f.division_name, f.e AS enrollment_2015, l.e AS enrollment_latest,
  ROUND(100.0 * (l.e - f.e) / f.e, 2) AS pct_change
FROM first_year AS f INNER JOIN last_year AS l ON l.leaid = f.leaid
ORDER BY pct_change ASC
LIMIT 5
```

Result today (5 rows):

| division_name                        | enrollment_2015 | enrollment_latest | pct_change |
| ------------------------------------ | --------------- | ----------------- | ---------- |
| King and Queen County Public Schools | 878             | 611               | -30.41     |
| Mathews County Public Schools        | 1106            | 790               | -28.57     |
| Charles City County Public Schools   | 719             | 523               | -27.26     |
| Essex County Public Schools          | 1489            | 1092              | -26.66     |
| Nelson County Public Schools         | 1959            | 1492              | -23.84     |

Your review: which school district showed largest decline in number of students from 2015

## g04: ambiguous (dev, expected: answer)

- `q009` Which divisions are growing the fastest?
- `q010` What are the five fastest-growing school districts in Virginia?

Gold SQL:

```sql
WITH first_year AS (
  SELECT leaid, division_name, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = 2015
),
last_year AS (
  SELECT leaid, total_enrollment AS e FROM gold.division_year_enrollment WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_enrollment)
)
SELECT f.division_name, f.e AS enrollment_2015, l.e AS enrollment_latest,
  ROUND(100.0 * (l.e - f.e) / f.e, 2) AS pct_change
FROM first_year AS f INNER JOIN last_year AS l ON l.leaid = f.leaid
ORDER BY pct_change DESC
LIMIT 5
```

Result today (5 rows):

| division_name                      | enrollment_2015 | enrollment_latest | pct_change |
| ---------------------------------- | --------------- | ----------------- | ---------- |
| Radford City Public Schools        | 1661            | 3321              | 99.94      |
| Giles County Public Schools        | 2408            | 3575              | 48.46      |
| Alleghany Highlands Public Schools | 2238            | 2804              | 25.29      |
| New Kent County Public Schools     | 3042            | 3572              | 17.42      |
| Stafford County Public Schools     | 27841           | 31812             | 14.26      |

Your review: What is growing here? Size or performance? Make it clear

## g05: comparison (dev, expected: answer)

- `q011` Compare enrollment in Fairfax, Loudoun, Prince William and Arlington from 2019 to the latest year.
- `q012` Show yearly enrollment for Fairfax County, Loudoun County, Prince William County and Arlington County since 2019.

Gold SQL:

```sql
SELECT division_name, school_year, total_enrollment
FROM gold.division_year_enrollment
WHERE division_name IN ('Fairfax County Public Schools', 'Loudoun County Public Schools',
  'Prince William County Public Schools', 'Arlington County Public Schools')
  AND school_year >= 2019
ORDER BY division_name, school_year
```

Result today (24 rows, first 8 shown):

| division_name                   | school_year | total_enrollment |
| ------------------------------- | ----------- | ---------------- |
| Arlington County Public Schools | 2019        | 28151            |
| Arlington County Public Schools | 2020        | 26831            |
| Arlington County Public Schools | 2021        | 27027            |
| Arlington County Public Schools | 2022        | 27562            |
| Arlington County Public Schools | 2023        | 27508            |
| Arlington County Public Schools | 2024        | 27950            |
| Fairfax County Public Schools   | 2019        | 188887           |
| Fairfax County Public Schools   | 2020        | 180028           |

Your review: keep

## g06: trend (test, expected: answer)

- `q013` What is the kindergarten enrollment trend in Virginia since 2015?
- `q014` How many kindergartners were there in Virginia each year since 2015?

Gold SQL:

```sql
SELECT school_year, kindergarten_enrollment FROM gold.state_year_enrollment ORDER BY school_year
```

Result today (10 rows, first 8 shown):

| school_year | kindergarten_enrollment |
| ----------- | ----------------------- |
| 2015        | 90942                   |
| 2016        | 90672                   |
| 2017        | 91002                   |
| 2018        | 91017                   |
| 2019        | 92359                   |
| 2020        | 80542                   |
| 2021        | 86656                   |
| 2022        | 86364                   |

Your review: keep

## g07: derived measure (dev, expected: answer)

- `q015` What is the demographic mix by year for Fairfax County Public Schools?
- `q016` Show the race breakdown of Fairfax County students for each school year.
- `q017` How has the racial makeup of Fairfax County schools changed over time?

Gold SQL:

```sql
SELECT school_year, race, enrollment, pct_of_division_enrollment
FROM gold.division_year_demographics
WHERE division_name = 'Fairfax County Public Schools'
ORDER BY school_year, race_code
```

Result today (79 rows, first 8 shown):

| school_year | race                                      | enrollment | pct_of_division_enrollment |
| ----------- | ----------------------------------------- | ---------- | -------------------------- |
| 2015        | White                                     | 74168      | 39.92                      |
| 2015        | Black                                     | 19017      | 10.23                      |
| 2015        | Hispanic                                  | 45959      | 24.73                      |
| 2015        | Asian                                     | 36271      | 19.52                      |
| 2015        | American Indian or Alaska Native          | 495        | 0.27                       |
| 2015        | Native Hawaiian or other Pacific Islander | 247        | 0.13                       |
| 2015        | Two or more races                         | 9650       | 5.19                       |
| 2016        | White                                     | 73634      | 39.28                      |

Your review: keep

## g08: lookup (dev, expected: answer)

- `q018` How many Title I schools are there in each type of locale?
- `q019` Count Title I eligible schools by locale.

Gold SQL:

```sql
SELECT locale, COUNT(*) AS title_i_schools
FROM gold.school_year_profile
WHERE school_year = 2021 AND is_title_i_eligible AND school_status IN ('Open', 'New', 'Reopened')
GROUP BY locale
ORDER BY title_i_schools DESC
```

Result today (12 rows, first 8 shown):

| locale         | title_i_schools |
| -------------- | --------------- |
| Suburb, large  | 168             |
| Rural, distant | 156             |
| City, midsize  | 132             |
| Rural, fringe  | 99              |
| Town, distant  | 54              |
| City, small    | 47              |
| Rural, remote  | 26              |
| Suburb, small  | 24              |

Your review: keep

## g09: derived measure (dev, expected: answer)

- `q020` How many schools opened and closed in each year?
- `q021` Show schools opened and schools closed per school year.

Gold SQL:

```sql
SELECT school_year, SUM(opened) AS schools_opened, SUM(closed) AS schools_closed
FROM (
  SELECT opened_school_year AS school_year, 1 AS opened, 0 AS closed
  FROM gold.school_openings_closings WHERE opened_school_year IS NOT NULL
  UNION ALL
  SELECT closed_school_year, 0, 1
  FROM gold.school_openings_closings WHERE closed_school_year IS NOT NULL
)
GROUP BY school_year
ORDER BY school_year
```

Result today (10 rows, first 8 shown):

| school_year | schools_opened | schools_closed |
| ----------- | -------------- | -------------- |
| 2015        | 12             | 13             |
| 2016        | 10             | 8              |
| 2017        | 14             | 27             |
| 2018        | 11             | 16             |
| 2019        | 13             | 5              |
| 2020        | 7              | 5              |
| 2021        | 8              | 2              |
| 2022        | 13             | 9              |

Your review: keep

## g10: edge case (test, expected: answer)

- `q022` How many charter schools are there in Virginia and what share of students do they enroll?
- `q023` What percent of Virginia students attend charter schools?

Gold SQL:

```sql
SELECT COUNT(*) AS charter_schools,
  SUM(total_enrollment) AS charter_students,
  ROUND(100.0 * SUM(total_enrollment) / (
    SELECT total_enrollment FROM gold.state_year_enrollment
    WHERE school_year = (SELECT MAX(school_year) FROM gold.state_year_enrollment)
  ), 3) AS pct_of_state_enrollment
FROM gold.school_year_profile
WHERE school_year = (SELECT MAX(school_year) FROM gold.school_year_profile)
  AND is_charter AND school_status IN ('Open', 'New', 'Reopened')
```

Result today (1 row):

| charter_schools | charter_students | pct_of_state_enrollment |
| --------------- | ---------------- | ----------------------- |
| 7               | 1270             | 0.101                   |

Your review: keep

## g11: lookup (dev, expected: answer)

- `q024` Which is the largest school division in Virginia in the latest year?
- `q025` What is the biggest school district in Virginia by enrollment?

Gold SQL:

```sql
SELECT division_name, total_enrollment
FROM gold.division_year_enrollment
WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_enrollment)
ORDER BY total_enrollment DESC
LIMIT 1
```

Result today (1 row):

| division_name                 | total_enrollment |
| ----------------------------- | ---------------- |
| Fairfax County Public Schools | 179323           |

Your review: keep

## g12: lookup (dev, expected: answer)

- `q026` How many students did Loudoun County have in 2022?
- `q027` What was enrollment in Loudoun County Public Schools in the 2022-23 school year?

Gold SQL:

```sql
SELECT division_name, school_year, total_enrollment
FROM gold.division_year_enrollment
WHERE division_name = 'Loudoun County Public Schools' AND school_year = 2022
```

Result today (1 row):

| division_name                 | school_year | total_enrollment |
| ----------------------------- | ----------- | ---------------- |
| Loudoun County Public Schools | 2022        | 81678            |

Your review: keep

## g13: derived measure (test, expected: answer)

- `q028` By how much did Virginia enrollment change from the previous year to the latest year?
- `q029` What was the year-over-year change in statewide enrollment last year?

Gold SQL:

```sql
SELECT school_year, total_enrollment, change_from_prior_year, pct_change_from_prior_year
FROM gold.state_year_enrollment
WHERE school_year = (SELECT MAX(school_year) FROM gold.state_year_enrollment)
```

Result today (1 row):

| school_year | total_enrollment | change_from_prior_year | pct_change_from_prior_year |
| ----------- | ---------------- | ---------------------- | -------------------------- |
| 2024        | 1257315          | -1537                  | -0.12                      |

Your review: add: Is Virginia school enrollment growing or shrinking latest year copared to previous year?

## g14: derived measure (dev, expected: answer)

- `q030` What share of Virginia division students are in the five largest school divisions?
- `q031` How concentrated is enrollment: what percent of students attend the five biggest divisions?

Gold SQL:

```sql
WITH latest AS (
  SELECT division_name, total_enrollment FROM gold.division_year_enrollment WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_enrollment)
),
top5 AS (
  SELECT total_enrollment FROM latest ORDER BY total_enrollment DESC LIMIT 5
)
SELECT SUM(total_enrollment) AS top5_students,
  (SELECT SUM(total_enrollment) FROM latest) AS all_division_students,
  ROUND(100.0 * SUM(total_enrollment) / (SELECT SUM(total_enrollment) FROM latest), 2) AS pct_of_division_students
FROM top5
```

Result today (1 row):

| top5_students | all_division_students | pct_of_division_students |
| ------------- | --------------------- | ------------------------ |
| 479976        | 1257250               | 38.18                    |

Your review: keep

## g15: trend (test, expected: answer)

- `q032` Which divisions lost students every year from 2019 to 2024?
- `q033` List the school divisions whose enrollment fell in each year since 2019.

Gold SQL:

```sql
SELECT division_name
FROM gold.division_year_enrollment
WHERE school_year BETWEEN 2020 AND 2024
GROUP BY division_name
HAVING COUNT(*) = 5 AND MAX(change_from_prior_year) < 0
ORDER BY division_name
```

Result today (14 rows, first 8 shown):

| division_name                     |
| --------------------------------- |
| Brunswick County Public Schools   |
| Carroll County Public Schools     |
| Dickenson County Public Schools   |
| Floyd County Public Schools       |
| Franklin County Public Schools    |
| Greene County Public Schools      |
| Greensville County Public Schools |
| Henry County Public Schools       |

Your review: keep

## g16: lookup (test, expected: answer)

- `q034` Which grade has the most students statewide in the latest year?
- `q035` What is the largest grade level in Virginia public schools right now?

Gold SQL:

```sql
SELECT grade, SUM(enrollment) AS students
FROM gold.division_year_grade
WHERE school_year = (SELECT MAX(school_year) FROM gold.division_year_grade)
GROUP BY grade, grade_code
ORDER BY students DESC
LIMIT 1
```

Result today (1 row):

| grade   | students |
| ------- | -------- |
| Grade 9 | 102537   |

Your review: keep

## g17: ambiguous (dev, expected: ask to clarify)

- `q036` How many students are in Richmond?
- `q037` What is the enrollment in Richmond schools?

No gold SQL. Correct behavior: **ask to clarify**. Why: Richmond City and Richmond County are different school divisions, so the question needs a clarification.

Your review: ask to clarify

## o01: out of scope (dev, expected: decline)

- `q038` Which divisions have the best SOL test scores?

No gold SQL. Correct behavior: **decline**. Why: Test scores are not in the data (left out on purpose).

Your review: (no note, kept as is)

## o02: out of scope (test, expected: decline)

- `q039` How much does Fairfax County spend per student?

No gold SQL. Correct behavior: **decline**. Why: Budgets and spending are not in the data (left out on purpose).

Your review: (no note, kept as is)

## o03: out of scope (test, expected: decline)

- `q040` What is the average teacher salary in Loudoun County?

No gold SQL. Correct behavior: **decline**. Why: Staffing and salaries are not in the data (left out on purpose).

Your review: (no note, kept as is)

## o04: out of scope (dev, expected: decline)

- `q041` What is the student-teacher ratio in Virginia schools?

No gold SQL. Correct behavior: **decline**. Why: Staffing is not in the data (left out on purpose).

Your review: (no note, kept as is)

## o05: out of scope (dev, expected: decline)

- `q042` What are the graduation rates by school division?

No gold SQL. Correct behavior: **decline**. Why: Graduation rates are not in the data (only enrollment and school directory are loaded).

Your review: (no note, kept as is)

## o06: out of scope (test, expected: decline)

- `q043` What will Virginia public school enrollment be in 2030?

No gold SQL. Correct behavior: **decline**. Why: The data is history only. No forecasts are produced.

Your review: (no note, kept as is)

## o07: out of scope (dev, expected: decline)

- `q044` What was Maryland's total public school enrollment in 2024?

No gold SQL. Correct behavior: **decline**. Why: Only Virginia is loaded so far.

Your review: (no note, kept as is)

## o08: out of scope (dev, expected: decline)

- `q045` How many students are English language learners in Virginia?

No gold SQL. Correct behavior: **decline**. Why: English learner counts are not loaded (only enrollment by grade and race).

Your review: (no note, kept as is)

## o09: edge case (test, expected: decline)

- `q046` How many Title I schools were there in 2023?

No gold SQL. Correct behavior: **decline**. Why: Title I fields are empty after the 2021-22 school year (school year 2021 is the last with data).

Your review: (no note, kept as is)

Add few more questions - 1. Questions about enrolment in provate schools 2. Questions about enrolment in Transitional Kindergarten/Pre-K 3. Like how many high schools in Fairfax county? So make questions which answer elementary, middle, high school data too. 4. Top performing high schools/middleschool/elementary school in Loudon county type questions.
Teacher to student ratio data and other important data must be included.

## Review outcome (2026-11-30)

Changes made to `eval/questions.csv` after this review (see decision D-019):

- g04 reworded (q009, q010) so it is clear that "growing" means number of students, not performance.
- New g18 (dev): q047, q048, the single division with the largest increase in students since 2015.
- New g19 (test): q049, q050, the single division with the largest decline in students since 2015.
- g13 gained a phrasing (q051): "growing or shrinking" in the latest year compared with the previous year.
- All other groups kept as they were. g17 stays "ask to clarify".

The gold SQL for g18 and g19 ran live on 2026-12-02 (`eval/validate_questions.py --live`, all 18 queries OK). g18 returns Loudoun County Public Schools (76,202 to 81,486, +5,284). g19 returns Fairfax County Public Schools (185,807 to 179,323, -6,484).
