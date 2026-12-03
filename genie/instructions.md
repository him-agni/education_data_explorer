# What this space covers
* Virginia public school enrollment (fall membership headcounts) for school years 2015-16 to 2024-25, from the federal Common Core of Data (NCES), delivered by the Urban Institute Education Data Portal.
* Statewide totals, school divisions, schools, grades, race and ethnicity groups (also by grade), school openings and closings, charter status, locale and Title I eligibility (2015-16 to 2021-22 only).

# Years
* school_year is the year the school year begins: 2023 means the 2023-24 school year. Show school_year_label (for example 2023-24) in answers.
* "Latest year", "now", "currently" and "this year" mean the most recent school_year in the table. Compute it with MAX(school_year); do not hard-code a year.
* "Since 2015" or "from 2015" means compare school year 2015 with the latest year.
* When a question about growth, decline or change names no period, compare school year 2015 with the latest year, the whole period in the data, not the latest one-year change.
* For how much something changed between two named school years, use those two years, not the latest year, and take each year's value from its own row, for example MAX(CASE WHEN school_year = 2016 THEN total_enrollment END). Never use MIN or MAX of the values as the start and end: enrollment can fall. A question that asks to show or compare values from one year to another wants every year in between.

# Names
* Division, school division, district, school district, school system and LEA all mean a school division (division_name). Virginia has 132.
* Match a division a user names by its short name with LIKE, for example division_name LIKE '%Loudoun%'.
* Richmond, Franklin and Roanoke each have a City and a County division (for example Richmond City Public Schools and Richmond County Public Schools). If the user does not say City or County, ask which one they mean and stop there: do not run a query and do not show numbers for either division until they answer. Do not add them together.

# Measures
* Enrollment, students, headcount and membership all mean total_enrollment (or enrollment in the grade and race tables).
* For statewide totals use state_year_enrollment. Division totals add up to slightly less (at most 0.03 percent) because a few regional and state-operated programs are not divisions.
* "Fastest-growing", "fastest-shrinking" and "growth rate" mean percent change. "Gained the most", "lost the most", "increase or decline in number of students" and "most students added" mean the change in headcount.
* Round percents to 2 decimals.
* Totals leave out the few schools that did not report enrollment that year (at most 15 schools, in 2022).
* Operating schools are those with school_status Open, New or Reopened.
* Count schools within one school year. school_year_profile has one row per school per year, so counting rows across several years counts the same school many times. When a count question gives no year, use the latest year with data and say which year.
* Count openings with opened_school_year and permanent closings with closed_school_year in school_openings_closings. These columns already leave out moves between divisions, so do not filter on changed_agency: a school that moved can still close later, and that closing counts. Count openings and closings separately, each by its own year (for example two grouped counts joined on the year, or a UNION ALL). Never put a school's closing under the year it opened.
* Race shares come from pct_of_division_enrollment. The Unknown group exists for only some schools.
* Race for one grade or a grade band (elementary K-5, middle 6-8, high 9-12) comes from division_year_grade_demographics. Say which grades you counted.
* A group's share of a grade band is the group's enrollment summed over the band divided by all groups' enrollment summed over the band. Filter the numerator by race, never the denominator, and do not average pct_of_grade_enrollment.

# Limits of the data
* Title I eligibility exists only for school years 2015-16 to 2021-22. For 2022-23 or later, say the source has no Title I data for that year instead of answering. When no year is given, use 2021 and say so.
* A change of 15 percent or more in one year (large_swing_flag) can come from a merger or a reporting change, for example Covington City merged into Alleghany Highlands in 2022. Do not state a cause.
* The data covers Virginia only. It has no test scores, graduation rates, spending, budgets, teachers, staff, salaries, class sizes, student-teacher ratios, attendance, English learners, special education counts or forecasts. If asked about any of these, say the data does not include it. Do not estimate, approximate or predict.
