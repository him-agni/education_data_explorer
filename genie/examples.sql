-- Example question-and-SQL pairs for the Genie space. Each pair starts with a "-- question:" line.
-- They teach patterns (latest year, two-year comparison, LIKE on names, operating schools, Title I years),
-- using divisions and years that the benchmark does not ask about. scripts/genie_space.py refuses an example
-- whose question or SQL matches a benchmark question (eval/questions.csv), so the score stays honest.

-- question: How many students were enrolled in Henrico County Public Schools in the 2020-21 school year?
SELECT division_name, school_year_label, total_enrollment
FROM gold.division_year_enrollment
WHERE division_name LIKE '%Henrico%' AND school_year = 2020;

-- question: Show Chesterfield County's enrollment for each school year with the change from the year before.
SELECT school_year_label, total_enrollment, change_from_prior_year, pct_change_from_prior_year
FROM gold.division_year_enrollment
WHERE division_name LIKE '%Chesterfield%'
ORDER BY school_year;

-- question: Which ten divisions grew the most in percent between 2016-17 and 2021-22?
WITH start_year AS (
  SELECT leaid, division_name, total_enrollment AS students FROM gold.division_year_enrollment WHERE school_year = 2016
),
end_year AS (
  SELECT leaid, total_enrollment AS students FROM gold.division_year_enrollment WHERE school_year = 2021
)
SELECT s.division_name, s.students AS students_2016_17, e.students AS students_2021_22,
  e.students - s.students AS change_in_students,
  ROUND(100.0 * (e.students - s.students) / s.students, 2) AS pct_change
FROM start_year AS s
INNER JOIN end_year AS e ON e.leaid = s.leaid
ORDER BY pct_change DESC
LIMIT 10;

-- question: How many grade 3 students did Norfolk City have in each school year?
SELECT school_year_label, enrollment
FROM gold.division_year_grade
WHERE division_name LIKE '%Norfolk%' AND grade = 'Grade 3'
ORDER BY school_year;

-- question: What percent of Henrico County students were Asian in each school year?
SELECT school_year_label, enrollment, pct_of_division_enrollment
FROM gold.division_year_demographics
WHERE division_name LIKE '%Henrico%' AND race = 'Asian'
ORDER BY school_year;

-- question: What percent of Stafford County's elementary students were Hispanic in 2022-23?
SELECT
  school_year_label,
  SUM(CASE WHEN race = 'Hispanic' THEN enrollment END) AS hispanic_students,
  SUM(enrollment) AS elementary_students,
  ROUND(100.0 * SUM(CASE WHEN race = 'Hispanic' THEN enrollment END) / SUM(enrollment), 2) AS pct_hispanic
FROM gold.division_year_grade_demographics
WHERE division_name LIKE '%Stafford%' AND grade_band = 'Elementary (K-5)' AND school_year = 2022
GROUP BY school_year_label;

-- question: How did Fauquier County's enrollment change from 2016-17 to 2020-21?
SELECT
  MAX(CASE WHEN school_year = 2016 THEN total_enrollment END) AS enrollment_2016_17,
  MAX(CASE WHEN school_year = 2020 THEN total_enrollment END) AS enrollment_2020_21,
  MAX(CASE WHEN school_year = 2020 THEN total_enrollment END)
  - MAX(CASE WHEN school_year = 2016 THEN total_enrollment END) AS change_in_students
FROM gold.division_year_enrollment
WHERE division_name LIKE '%Fauquier%' AND school_year IN (2016, 2020);

-- question: How many operating schools does each division have in the latest school year?
SELECT division_name, COUNT(*) AS operating_schools
FROM gold.school_year_profile
WHERE school_year = (SELECT MAX(school_year) FROM gold.school_year_profile)
  AND school_status IN ('Open', 'New', 'Reopened')
  AND is_regular_school_division
GROUP BY division_name
ORDER BY operating_schools DESC;

-- question: Which schools in Dickenson County closed permanently, and in which school year?
SELECT school_name, closed_school_year
FROM gold.school_openings_closings
WHERE division_name LIKE '%Dickenson%' AND closed_school_year IS NOT NULL
ORDER BY closed_school_year, school_name;

-- question: Which divisions had an enrollment swing of 15 percent or more in a single year?
SELECT division_name, school_year_label, prior_year_enrollment, total_enrollment, pct_change_from_prior_year
FROM gold.division_year_enrollment
WHERE large_swing_flag
ORDER BY school_year, division_name;

-- question: How many Title I eligible schools did Roanoke City have each year?
SELECT school_year_label, COUNT(*) AS title_i_schools
FROM gold.school_year_profile
WHERE division_name = 'Roanoke City Public Schools'
  AND is_title_i_eligible
  AND school_status IN ('Open', 'New', 'Reopened')
  AND school_year <= 2021
GROUP BY school_year, school_year_label
ORDER BY school_year;

-- question: How many students were in Virginia public schools in the latest school year?
SELECT school_year_label, total_enrollment
FROM gold.state_year_enrollment
WHERE school_year = (SELECT MAX(school_year) FROM gold.state_year_enrollment);
