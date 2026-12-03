-- Gold: one row per school division, grade, race group and school year (D-033).
-- The race detail of gold.division_year_demographics, split by grade, so questions about one grade or a school
-- level ("elementary", "high school") can be answered. Individual grades only: the all-grades total row (99) is
-- left out, so rows can be summed freely.
-- grade_band groups grades the way Virginia schools usually do: Pre-K; Elementary (K-5); Middle (6-8);
-- High (9-12); Other (grade 13, adult education, ungraded, not specified). Divisions organise schools
-- differently, so a band is a grade range, not a count of students in elementary schools.
-- pct_of_grade_enrollment is the group's share (0 to 100) of the students whose race was reported in that
-- division, grade and year. Same division rule, latest-name rule and missing-total rule as
-- gold.division_year_demographics.
-- Requires the silver layer.

CREATE OR REPLACE TABLE gold.division_year_grade_demographics
COMMENT 'One row per Virginia school division, grade, race group and school year. Public school fall membership by race and ethnicity for one grade, with the grade band (Pre-K, Elementary K-5, Middle 6-8, High 9-12, Other) and each group''s percent share of that grade.'
AS
WITH divisions AS (
  SELECT leaid, year
  FROM silver.district_year
  WHERE is_school_division
),

latest AS (
  SELECT
    leaid,
    MAX_BY(lea_name, year) AS division_name
  FROM silver.district_year
  GROUP BY leaid
),

by_grade_race AS (
  SELECT
    r.leaid,
    r.year AS school_year,
    r.grade_code,
    r.grade,
    r.race_code,
    r.race,
    SUM(r.enrollment) AS enrollment,
    COUNT(r.enrollment) AS schools_reporting
  FROM silver.enrollment_race AS r
  INNER JOIN divisions AS d ON d.leaid = r.leaid AND d.year = r.year
  WHERE r.grade_code <> 99
  GROUP BY r.leaid, r.year, r.grade_code, r.grade, r.race_code, r.race
)

SELECT
  b.leaid,
  l.division_name,
  b.school_year,
  concat(CAST(b.school_year AS STRING), '-', lpad(CAST((b.school_year + 1) % 100 AS STRING), 2, '0')) AS school_year_label,
  b.grade_code,
  b.grade,
  CASE
    WHEN b.grade_code = -1 THEN 'Pre-K'
    WHEN b.grade_code BETWEEN 0 AND 5 THEN 'Elementary (K-5)'
    WHEN b.grade_code BETWEEN 6 AND 8 THEN 'Middle (6-8)'
    WHEN b.grade_code BETWEEN 9 AND 12 THEN 'High (9-12)'
    ELSE 'Other'
  END AS grade_band,
  b.race_code,
  b.race,
  b.enrollment,
  b.schools_reporting,
  ROUND(
    100.0 * b.enrollment
    / NULLIF(SUM(b.enrollment) OVER (PARTITION BY b.leaid, b.school_year, b.grade_code), 0),
    2
  ) AS pct_of_grade_enrollment
FROM by_grade_race AS b
INNER JOIN latest AS l ON l.leaid = b.leaid;
