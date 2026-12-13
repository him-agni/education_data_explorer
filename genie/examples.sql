-- Example question-and-SQL pairs for the Genie space. Each pair starts with a "-- question:" line.
-- They teach patterns (latest year, two-year comparison, LIKE on names, operating schools, Title I years,
-- state filters, ZIP areas and periods, margins of error, the DMV region), using districts, schools, ZIP codes
-- and years that the benchmarks do not ask about. scripts/genie_space.py refuses an example whose question or
-- SQL matches a benchmark question (every file in its BENCHMARKS list), so the score stays honest.

-- question: How many students were enrolled in Henrico County Public Schools in the 2020-21 school year?
SELECT district_name, school_year_label, total_enrollment
FROM gold.district_year_enrollment
WHERE district_name LIKE '%Henrico%' AND school_year = 2020;

-- question: Show Chesterfield County's enrollment for each school year with the change from the year before.
SELECT school_year_label, total_enrollment, change_from_prior_year, pct_change_from_prior_year
FROM gold.district_year_enrollment
WHERE district_name LIKE '%Chesterfield%'
ORDER BY school_year;

-- question: Which ten Virginia divisions grew the most in percent between 2016-17 and 2021-22?
WITH start_year AS (
  SELECT leaid, district_name, total_enrollment AS students FROM gold.district_year_enrollment
  WHERE state_name = 'Virginia' AND school_year = 2016
),
end_year AS (
  SELECT leaid, total_enrollment AS students FROM gold.district_year_enrollment
  WHERE state_name = 'Virginia' AND school_year = 2021
)
SELECT s.district_name, s.students AS students_2016_17, e.students AS students_2021_22,
  e.students - s.students AS change_in_students,
  ROUND(100.0 * (e.students - s.students) / s.students, 2) AS pct_change
FROM start_year AS s
INNER JOIN end_year AS e ON e.leaid = s.leaid
ORDER BY pct_change DESC
LIMIT 10;

-- question: How many grade 3 students did Norfolk City have in each school year?
SELECT school_year_label, enrollment
FROM gold.district_year_grade
WHERE district_name LIKE '%Norfolk%' AND grade = 'Grade 3'
ORDER BY school_year;

-- question: What percent of Henrico County students were Asian in each school year?
SELECT school_year_label, enrollment, pct_of_district_enrollment
FROM gold.district_year_demographics
WHERE district_name LIKE '%Henrico%' AND race = 'Asian'
ORDER BY school_year;

-- question: What percent of Stafford County's elementary students were Hispanic in 2022-23?
SELECT
  school_year_label,
  SUM(CASE WHEN race = 'Hispanic' THEN enrollment END) AS hispanic_students,
  SUM(enrollment) AS elementary_students,
  ROUND(100.0 * SUM(CASE WHEN race = 'Hispanic' THEN enrollment END) / SUM(enrollment), 2) AS pct_hispanic
FROM gold.district_year_grade_demographics
WHERE district_name LIKE '%Stafford%' AND grade_band = 'Elementary (K-5)' AND school_year = 2022
GROUP BY school_year_label;

-- question: How did Fauquier County's enrollment change from 2016-17 to 2020-21?
SELECT
  MAX(CASE WHEN school_year = 2016 THEN total_enrollment END) AS enrollment_2016_17,
  MAX(CASE WHEN school_year = 2020 THEN total_enrollment END) AS enrollment_2020_21,
  MAX(CASE WHEN school_year = 2020 THEN total_enrollment END)
  - MAX(CASE WHEN school_year = 2016 THEN total_enrollment END) AS change_in_students
FROM gold.district_year_enrollment
WHERE district_name LIKE '%Fauquier%' AND school_year IN (2016, 2020);

-- question: How many operating schools does each Virginia division have in the latest school year?
SELECT district_name, COUNT(*) AS operating_schools
FROM gold.school_year_profile
WHERE state_name = 'Virginia'
  AND school_year = (SELECT MAX(school_year) FROM gold.school_year_profile)
  AND school_status IN ('Open', 'New', 'Reopened')
  AND in_school_district
GROUP BY district_name
ORDER BY operating_schools DESC;

-- question: Which schools in Dickenson County closed permanently, and in which school year?
SELECT school_name, closed_school_year
FROM gold.school_openings_closings
WHERE district_name LIKE '%Dickenson%' AND closed_school_year IS NOT NULL
ORDER BY closed_school_year, school_name;

-- question: Which districts had an enrollment swing of 15 percent or more in a single year?
SELECT state_name, district_name, school_year_label, prior_year_enrollment, total_enrollment, pct_change_from_prior_year
FROM gold.district_year_enrollment
WHERE large_swing_flag
ORDER BY school_year, state_name, district_name;

-- question: How many Title I eligible schools did Roanoke City have each year?
SELECT school_year_label, COUNT(*) AS title_i_schools
FROM gold.school_year_profile
WHERE district_name = 'Roanoke City Public Schools'
  AND is_title_i_eligible
  AND school_status IN ('Open', 'New', 'Reopened')
  AND school_year <= 2021
GROUP BY school_year, school_year_label
ORDER BY school_year;

-- question: How many students were in Virginia public schools in the latest school year?
SELECT school_year_label, total_enrollment
FROM gold.state_year_enrollment
WHERE state_name = 'Virginia'
  AND school_year = (SELECT MAX(school_year) FROM gold.state_year_enrollment);

-- question: How many students per teacher did Howard County Public Schools in Maryland have in each school year?
SELECT school_year_label, total_enrollment, teachers_fte, students_per_teacher, students_per_teacher_suspect
FROM gold.district_year_measures
WHERE district_name LIKE '%Howard County%' AND state_name = 'Maryland'
ORDER BY school_year;

-- question: What was the estimated share of students in poverty at Annandale High School in 2021-22?
SELECT school_name, district_name, school_year_label,
  ROUND(meps_poverty_pct, 1) AS meps_poverty_pct, ROUND(meps_poverty_se, 1) AS meps_poverty_se
FROM gold.school_year_measures
WHERE school_name ILIKE '%Annandale High%' AND state_name = 'Virginia' AND school_year = 2021;

-- question: What were the median household income and the poverty rate in ZIP code 20814 in 2015-2019?
SELECT zcta, period, median_household_income, median_household_income_moe, median_household_income_reliability,
  poverty_pct, poverty_pct_moe, poverty_reliability, boundary_changed
FROM gold.area_profile
WHERE zcta = '20814' AND period = '2015-2019';

-- question: How did median gross rent in ZIP code 22314 change between the two periods?
SELECT period, median_gross_rent, median_gross_rent_moe, median_gross_rent_reliability, boundary_changed
FROM gold.area_profile
WHERE zcta = '22314'
ORDER BY period;

-- question: What was the typical home value in ZIP code 22180 recently?
SELECT zcta, period,
  median_home_value AS census_median_home_value, median_home_value_moe, median_home_value_reliability,
  zillow_home_value, zillow_status
FROM gold.area_profile
WHERE zcta = '22180' AND period = '2020-2024';

-- question: What was the poverty rate in the neighborhood around Walt Whitman High School in Bethesda in each period?
SELECT school_name, period, tract_name, tract_poverty_pct, tract_poverty_pct_moe, tract_poverty_reliability
FROM gold.school_neighborhood_poverty
WHERE school_name ILIKE '%Walt Whitman High%' AND state_name = 'Maryland'
ORDER BY period;

-- question: How many people lived in DMV-region ZIP areas in each state at the 2020 Census?
SELECT state_name, COUNT(*) AS zip_areas, SUM(population_2020) AS residents_2020
FROM gold.area_profile
WHERE in_dmv_region AND period = '2020-2024'
GROUP BY state_name
ORDER BY state_name;

-- question: How many students did the school districts of each Maryland county in the DMV region have in 2021-22?
SELECT j.jurisdiction_name, e.district_name, e.total_enrollment
FROM gold.dmv_jurisdiction AS j
INNER JOIN gold.district_year_enrollment AS e ON array_contains(j.district_leaids, e.leaid)
WHERE j.state_name = 'Maryland' AND e.school_year = 2021
ORDER BY j.jurisdiction_name;

-- question: Which public schools had an address in ZIP code 20852 in 2023-24, and how many students did each have?
SELECT school_name, district_name, school_level, total_enrollment, latitude, longitude
FROM gold.school_year_profile
WHERE zip = '20852' AND school_year = 2023 AND school_status IN ('Open', 'New', 'Reopened')
ORDER BY school_name;

-- question: In ZIP code 20784, how did the residents' race and ethnicity compare with the students' in its schools in 2020-2024?
SELECT zcta, period,
  black_nh_pct, students_black_pct, hispanic_pct, students_hispanic_pct, white_nh_pct, students_white_pct,
  asian_nh_pct, students_asian_pct, black_nh_reliability, hispanic_reliability
FROM gold.area_profile
WHERE zcta = '20784' AND period = '2020-2024';
