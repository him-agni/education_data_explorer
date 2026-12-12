-- Gold: poverty measures and lunch counts for each school and school year (D-042).
-- Rows: every school-year in gold.school_year_profile (same key).
-- MEPS (Model Estimates of Poverty in Schools, Urban Institute) is the headline school poverty measure: a modelled
-- percent of students in families below the poverty line, with its standard error (percentage points; about
-- plus or minus 2 x SE). It is an estimate, comparable across states and years. Urban has it for school years
-- 2015-16 to 2022-23 only, so 2023 and 2024 are empty. Virginia 2020-21 has no estimate for about 335 schools.
-- The lunch figures are as reported by each state: under the Community Eligibility Provision (CEP) a school can
-- give every student free meals, so free-lunch counts are not poverty counts, and many states and years report
-- none. They are kept for lookups, never for trends or comparisons.
-- Requires the silver layer.

CREATE OR REPLACE TABLE gold.school_year_measures
COMMENT 'One row per public school per school year in Virginia, Maryland and DC: MEPS estimated percent of students in poverty with its standard error (2015-16 to 2022-23), and the school lunch figures as reported (free, reduced-price, direct certification, lunch program). Same schools and years as gold.school_year_profile.'
AS
WITH latest AS (
  SELECT
    leaid,
    MAX_BY(lea_name, year) AS district_name
  FROM silver.district_year
  GROUP BY leaid
)

SELECT
  s.ncessch,
  s.school_name,
  s.leaid,
  COALESCE(l.district_name, s.lea_name) AS district_name,
  s.state_fips,
  s.state_name,
  s.year AS school_year,
  concat(CAST(s.year AS STRING), '-', lpad(CAST((s.year + 1) % 100 AS STRING), 2, '0')) AS school_year_label,
  t.total_enrollment,
  round(m.meps_poverty_pct, 1) AS meps_poverty_pct,
  round(m.meps_poverty_se, 2) AS meps_poverty_se,
  m.meps_poverty_percentile,
  s.lunch_program,
  s.free_lunch,
  s.reduced_price_lunch,
  s.free_or_reduced_price_lunch,
  s.direct_certification
FROM silver.school_year AS s
LEFT JOIN latest AS l ON l.leaid = s.leaid
LEFT JOIN silver.enrollment_total AS t ON t.ncessch = s.ncessch AND t.year = s.year
LEFT JOIN silver.school_meps AS m ON m.ncessch = s.ncessch AND m.year = s.year;
