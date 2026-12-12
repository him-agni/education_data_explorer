-- Gold: the poverty rate of the neighborhood (census tract) each school sits in, per period (D-043, D-044).
-- Rows: one per school and period, for every school in gold.school_year_profile in that period
--   (early 2015-2019 = school years 2015-16 to 2019-20; late 2020-2024 = 2020-21 to 2024-25).
-- Tract: the school's tract in its latest school year of the period that has one (2010 tracts for the early
--   period, 2020 tracts for the late one, as ACS uses). A school that moved has tracts_in_period above 1.
-- Poverty: ACS 5-year estimate of the tract's residents below the federal poverty line (B17001), with its 90%
--   margin of error. The rate's margin of error uses the Census Bureau's formula for a derived proportion
--   (ACS General Handbook 2018, chapter 8): MOE(p) = sqrt(MOE(below)^2 - p^2 * MOE(universe)^2) / universe,
--   with + instead of - when the term under the root is negative.
-- Reliability of a percent, by its margin of error in percentage points: reliable under 5, use_with_caution 5 to
--   10, unreliable 10 or more; no_estimate when the tract has no residents whose poverty is known. Percent
--   points rather than the coefficient of variation, which would call most low-poverty tracts unreliable (D-044).
-- This describes the school's surroundings, not its students: for students in poverty use MEPS
--   (gold.school_year_measures).
-- Requires the silver layer and gold.school_year_profile.

CREATE OR REPLACE TABLE gold.school_neighborhood_poverty
COMMENT 'One row per public school per period (2015-2019, 2020-2024) in Virginia, Maryland and DC: the census tract the school sits in and the share of the tract''s residents below the poverty line (ACS 5-year), with its margin of error and a reliability flag. Describes the school''s neighborhood, not its students (D-044).'
AS
WITH school_years AS (
  SELECT
    p.ncessch,
    p.school_year,
    CASE WHEN p.school_year <= 2019 THEN '2015-2019' ELSE '2020-2024' END AS period,
    p.school_name,
    p.leaid,
    p.district_name,
    p.state_fips,
    p.state_name
  FROM gold.school_year_profile AS p
  WHERE p.school_year BETWEEN 2015 AND 2024
),

tracts AS (
  SELECT ncessch, year, tract_geoid FROM silver.school_tract_2010 WHERE year BETWEEN 2015 AND 2019
  UNION ALL
  SELECT ncessch, year, tract_geoid FROM silver.school_tract_2020 WHERE year BETWEEN 2020 AND 2024
  UNION ALL
  SELECT ncessch, year, tract_geoid FROM silver.school_tract_2024 WHERE tract_geoid IS NOT NULL
),

periods AS (
  SELECT
    y.ncessch,
    y.period,
    MAX_BY(y.school_name, y.school_year) AS school_name,
    MAX_BY(y.leaid, y.school_year) AS leaid,
    MAX_BY(y.district_name, y.school_year) AS district_name,
    MAX(y.state_fips) AS state_fips,
    MAX(y.state_name) AS state_name,
    COUNT(*) AS school_years_in_period,
    MAX_BY(t.tract_geoid, CASE WHEN t.tract_geoid IS NOT NULL THEN y.school_year END) AS tract_geoid,
    MAX(CASE WHEN t.tract_geoid IS NOT NULL THEN y.school_year END) AS tract_school_year,
    COUNT(DISTINCT t.tract_geoid) AS tracts_in_period
  FROM school_years AS y
  LEFT JOIN tracts AS t ON t.ncessch = y.ncessch AND t.year = y.school_year
  GROUP BY y.ncessch, y.period
),

rated AS (
  SELECT
    p.*,
    a.name AS tract_name,
    a.poverty_universe,
    a.below_poverty,
    CASE WHEN a.poverty_universe > 0 THEN 100.0 * a.below_poverty / a.poverty_universe END AS pct,
    CASE
      WHEN a.poverty_universe > 0 THEN 100.0 * sqrt(abs(
        power(a.below_poverty_moe, 2)
        - CASE
            WHEN power(a.below_poverty_moe, 2)
                 >= power(a.below_poverty / a.poverty_universe, 2) * power(a.poverty_universe_moe, 2)
              THEN 1
            ELSE -1
          END * power(a.below_poverty / a.poverty_universe, 2) * power(a.poverty_universe_moe, 2)
      )) / a.poverty_universe
    END AS pct_moe
  FROM periods AS p
  LEFT JOIN silver.acs_tract AS a ON a.tract_geoid = p.tract_geoid AND a.period = p.period
)

SELECT
  ncessch,
  school_name,
  leaid,
  district_name,
  state_fips,
  state_name,
  period,
  CASE period WHEN '2015-2019' THEN '2015-16 to 2019-20' ELSE '2020-21 to 2024-25' END AS school_years_label,
  school_years_in_period,
  tract_geoid,
  substr(tract_geoid, 1, 5) AS tract_county_fips,
  tract_name,
  tract_school_year,
  tracts_in_period,
  poverty_universe AS tract_poverty_universe,
  below_poverty AS tract_below_poverty,
  round(pct, 1) AS tract_poverty_pct,
  round(pct_moe, 1) AS tract_poverty_pct_moe,
  CASE
    WHEN pct IS NULL THEN 'no_estimate'
    WHEN pct_moe < 5 THEN 'reliable'
    WHEN pct_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS tract_poverty_reliability
FROM rated;
