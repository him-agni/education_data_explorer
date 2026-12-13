-- Gold: one row per ZIP area (2020 ZCTA) and period across DC, Maryland and Virginia: the neighborhood profile
-- (D-043, D-044). Rows: every 2020 ZIP area where most residents live in DC, MD or VA (silver.zcta_2020_geography,
-- in_study), for both periods (2015-2019, 2020-2024).
-- Geography: state and county where most of the ZIP area's 2020 residents live. in_dmv_region: more than half its
--   2020 residents live in the 23 DMV jurisdictions (gold.dmv_jurisdiction).
-- ACS (5-year estimates, 90% margins of error):
--   2020-2024 is published on 2020 ZIP areas and is used as is.
--   2015-2019 is published on 2010 ZIP areas, so it is converted to 2020 ones with silver.zcta_crosswalk_2010_2020:
--     counts: each 2010 ZIP area's count is spread by share_of_2010 (the share of its 2020 residents in each 2020
--       ZIP area), times the share of its residents living in DC, MD or VA (3 ZIP areas cross a state line);
--       margin of error: square root of the sum of the squared spread margins.
--     medians: the average of the 2010 ZIP areas' medians weighted by share_of_2020 (the share of the 2020 ZIP
--       area's residents that came from each), over those with a value; shown only when they hold at least
--       80% of its residents, and the converted households the median describes (all households for
--       income, renters for rent, owners for home value) number at least 50: with fewer, the Census Bureau
--       itself often publishes no median, and the value would be a neighbor's. An approximation: an average of
--       medians is not a median. _note is top_coded or bottom_coded when any of them was.
--     percents are computed from the converted counts.
--   Dollars are in 2024 dollars (R-CPI-U-RS, silver.cpi_u_rs); _as_published keeps the value in
--     dollar_year_as_published dollars.
--   Percent margins of error use the Census Bureau's formula for a derived proportion (ACS General Handbook
--     2018, chapter 8).
-- Reliability (D-044): dollars by coefficient of variation (MOE / 1.645 / value): reliable under 15%,
--   use_with_caution 15 to 30% or no margin published, unreliable 30% or more. Percents by margin of error in
--   percentage points: reliable under 5, use_with_caution 5 to 10, unreliable 10 or more. no_estimate: no value.
-- Zillow: the average of the monthly home values in the period, in dollars of each month (not adjusted for
--   prices), for the postal ZIP code with the ZIP area's code (every Zillow ZIP with a value in DC, MD and VA has
--   one). zillow_status: complete, partial (12-59 months), too_few (under 12, no value), none, not_covered.
-- Schools: school-years with students whose address ZIP code belongs to the ZIP area (silver.zip_zcta). Averages
--   are weighted by students: meps_poverty_pct_avg over school-years with an MEPS estimate (up to 2022-23;
--   meps_students_covered_pct is the share of students with one in the school years MEPS publishes),
--   tract_poverty_pct_avg from gold.school_neighborhood_poverty. students_*_pct: the students of those schools by
--   race and ethnicity (CCD, all grades), summed over the period's school years, as a percent of students whose
--   race is reported (D-045).
-- Requires the silver layer and gold.school_year_profile, gold.school_year_measures, gold.dmv_jurisdiction and
-- gold.school_neighborhood_poverty.

CREATE OR REPLACE TABLE gold.area_profile
COMMENT 'One row per ZIP area (2020 ZIP Code Tabulation Area) per period (2015-2019, 2020-2024) in DC, Maryland and Virginia: state, county, DMV region flag, ACS income, rent, home value, poverty, owners and renters and race shares (each with margin of error and reliability; dollars in 2024 dollars), Zillow home value (not adjusted for prices), and the schools in the ZIP area with their average MEPS, neighborhood poverty and students by race and ethnicity. 2015-2019 ACS values are converted from 2010 ZIP areas (D-044).'
AS
WITH geo AS (
  SELECT zcta, state_fips, county_fips, population_2020, boundary_changed, same_code_share
  FROM silver.zcta_2020_geography
  WHERE in_study
),

per AS (
  SELECT v.period, v.school_years_label
  FROM (
    VALUES
    ('2015-2019', '2015-16 to 2019-20'),
    ('2020-2024', '2020-21 to 2024-25')
  ) AS v (period, school_years_label)
),

county_names AS (
  -- 2020-2024 tract names look like "Census Tract 4001; Arlington County; Virginia"
  SELECT substr(tract_geoid, 1, 5) AS county_fips, MAX(split(name, '; ')[1]) AS county_name
  FROM silver.acs_tract
  WHERE period = '2020-2024'
  GROUP BY substr(tract_geoid, 1, 5)
),

dmv AS (
  SELECT z.zcta_2020 AS zcta, SUM(b.population_2020) AS dmv_residents
  FROM silver.census_block_zcta_2020 AS z
  INNER JOIN silver.census_block_2020 AS b ON b.block_geoid = z.block_geoid
  INNER JOIN gold.dmv_jurisdiction AS j ON j.county_fips = substr(z.block_geoid, 1, 5)
  WHERE z.zcta_2020 IS NOT NULL
  GROUP BY z.zcta_2020
),

in_states_2010 AS (
  SELECT
    zcta,
    try_divide(SUM(CASE WHEN state_fips IN (11, 24, 51) THEN population ELSE 0 END), SUM(population)) AS share
  FROM silver.zcta_state_2010
  GROUP BY zcta
),

cw AS (
  SELECT
    c.zcta_2010,
    c.zcta_2020,
    c.share_of_2010 * coalesce(s.share, 1) AS count_factor,
    c.share_of_2020 AS weight
  FROM silver.zcta_crosswalk_2010_2020 AS c
  LEFT JOIN in_states_2010 AS s ON s.zcta = c.zcta_2010
),

early AS (
  SELECT
    cw.zcta_2020 AS zcta,
    round(SUM(a.population * cw.count_factor)) AS population,
    round(sqrt(SUM(power(a.population_moe * cw.count_factor, 2)))) AS population_moe,
    round(SUM(a.poverty_universe * cw.count_factor)) AS poverty_universe,
    round(sqrt(SUM(power(a.poverty_universe_moe * cw.count_factor, 2)))) AS poverty_universe_moe,
    round(SUM(a.below_poverty * cw.count_factor)) AS below_poverty,
    round(sqrt(SUM(power(a.below_poverty_moe * cw.count_factor, 2)))) AS below_poverty_moe,
    round(SUM(a.occupied_units * cw.count_factor)) AS occupied_units,
    round(sqrt(SUM(power(a.occupied_units_moe * cw.count_factor, 2)))) AS occupied_units_moe,
    round(SUM(a.owner_occupied_units * cw.count_factor)) AS owner_occupied_units,
    round(sqrt(SUM(power(a.owner_occupied_units_moe * cw.count_factor, 2)))) AS owner_occupied_units_moe,
    round(SUM(a.renter_occupied_units * cw.count_factor)) AS renter_occupied_units,
    round(sqrt(SUM(power(a.renter_occupied_units_moe * cw.count_factor, 2)))) AS renter_occupied_units_moe,
    round(SUM(a.white_nh * cw.count_factor)) AS white_nh,
    round(sqrt(SUM(power(a.white_nh_moe * cw.count_factor, 2)))) AS white_nh_moe,
    round(SUM(a.black_nh * cw.count_factor)) AS black_nh,
    round(sqrt(SUM(power(a.black_nh_moe * cw.count_factor, 2)))) AS black_nh_moe,
    round(SUM(a.asian_nh * cw.count_factor)) AS asian_nh,
    round(sqrt(SUM(power(a.asian_nh_moe * cw.count_factor, 2)))) AS asian_nh_moe,
    round(SUM(a.hispanic * cw.count_factor)) AS hispanic,
    round(sqrt(SUM(power(a.hispanic_moe * cw.count_factor, 2)))) AS hispanic_moe,
    round(SUM(a.aian_nh * cw.count_factor)) AS aian_nh,
    round(sqrt(SUM(power(a.aian_nh_moe * cw.count_factor, 2)))) AS aian_nh_moe,
    round(SUM(a.nhpi_nh * cw.count_factor)) AS nhpi_nh,
    round(sqrt(SUM(power(a.nhpi_nh_moe * cw.count_factor, 2)))) AS nhpi_nh_moe,
    round(SUM(a.other_race_nh * cw.count_factor)) AS other_race_nh,
    round(sqrt(SUM(power(a.other_race_nh_moe * cw.count_factor, 2)))) AS other_race_nh_moe,
    round(SUM(a.two_or_more_nh * cw.count_factor)) AS two_or_more_nh,
    round(sqrt(SUM(power(a.two_or_more_nh_moe * cw.count_factor, 2)))) AS two_or_more_nh_moe,
    SUM(CASE WHEN a.median_household_income IS NOT NULL THEN cw.weight END) AS median_household_income_weight,
    SUM(a.median_household_income_2024_dollars * cw.weight) AS median_household_income_sum,
    SUM(a.median_household_income * cw.weight) AS median_household_income_published_sum,
    SUM(power(a.median_household_income_moe_2024_dollars * cw.weight, 2)) AS median_household_income_moe_squares,
    MAX(CASE WHEN a.median_household_income IS NOT NULL AND a.median_household_income_moe IS NULL THEN 1 ELSE 0 END) AS median_household_income_moe_missing,
    MAX(CASE WHEN a.median_household_income_note = 'top_coded' THEN 1 ELSE 0 END) AS median_household_income_top_coded,
    MAX(CASE WHEN a.median_household_income_note = 'bottom_coded' THEN 1 ELSE 0 END) AS median_household_income_bottom_coded,
    SUM(CASE WHEN a.median_gross_rent IS NOT NULL THEN cw.weight END) AS median_gross_rent_weight,
    SUM(a.median_gross_rent_2024_dollars * cw.weight) AS median_gross_rent_sum,
    SUM(a.median_gross_rent * cw.weight) AS median_gross_rent_published_sum,
    SUM(power(a.median_gross_rent_moe_2024_dollars * cw.weight, 2)) AS median_gross_rent_moe_squares,
    MAX(CASE WHEN a.median_gross_rent IS NOT NULL AND a.median_gross_rent_moe IS NULL THEN 1 ELSE 0 END) AS median_gross_rent_moe_missing,
    MAX(CASE WHEN a.median_gross_rent_note = 'top_coded' THEN 1 ELSE 0 END) AS median_gross_rent_top_coded,
    MAX(CASE WHEN a.median_gross_rent_note = 'bottom_coded' THEN 1 ELSE 0 END) AS median_gross_rent_bottom_coded,
    SUM(CASE WHEN a.median_home_value IS NOT NULL THEN cw.weight END) AS median_home_value_weight,
    SUM(a.median_home_value_2024_dollars * cw.weight) AS median_home_value_sum,
    SUM(a.median_home_value * cw.weight) AS median_home_value_published_sum,
    SUM(power(a.median_home_value_moe_2024_dollars * cw.weight, 2)) AS median_home_value_moe_squares,
    MAX(CASE WHEN a.median_home_value IS NOT NULL AND a.median_home_value_moe IS NULL THEN 1 ELSE 0 END) AS median_home_value_moe_missing,
    MAX(CASE WHEN a.median_home_value_note = 'top_coded' THEN 1 ELSE 0 END) AS median_home_value_top_coded,
    MAX(CASE WHEN a.median_home_value_note = 'bottom_coded' THEN 1 ELSE 0 END) AS median_home_value_bottom_coded
  FROM cw
  INNER JOIN silver.acs_zcta AS a ON a.zcta = cw.zcta_2010 AND a.period = '2015-2019'
  GROUP BY cw.zcta_2020
),

acs AS (
  SELECT
    zcta,
    '2015-2019' AS period,
    2019 AS dollar_year_as_published,
    CAST(population AS BIGINT) AS population,
    CAST(population_moe AS BIGINT) AS population_moe,
    CAST(poverty_universe AS BIGINT) AS poverty_universe,
    CAST(poverty_universe_moe AS BIGINT) AS poverty_universe_moe,
    CAST(below_poverty AS BIGINT) AS below_poverty,
    CAST(below_poverty_moe AS BIGINT) AS below_poverty_moe,
    CAST(occupied_units AS BIGINT) AS occupied_units,
    CAST(occupied_units_moe AS BIGINT) AS occupied_units_moe,
    CAST(owner_occupied_units AS BIGINT) AS owner_occupied_units,
    CAST(owner_occupied_units_moe AS BIGINT) AS owner_occupied_units_moe,
    CAST(renter_occupied_units AS BIGINT) AS renter_occupied_units,
    CAST(renter_occupied_units_moe AS BIGINT) AS renter_occupied_units_moe,
    CAST(white_nh AS BIGINT) AS white_nh,
    CAST(white_nh_moe AS BIGINT) AS white_nh_moe,
    CAST(black_nh AS BIGINT) AS black_nh,
    CAST(black_nh_moe AS BIGINT) AS black_nh_moe,
    CAST(asian_nh AS BIGINT) AS asian_nh,
    CAST(asian_nh_moe AS BIGINT) AS asian_nh_moe,
    CAST(hispanic AS BIGINT) AS hispanic,
    CAST(hispanic_moe AS BIGINT) AS hispanic_moe,
    CAST(aian_nh AS BIGINT) AS aian_nh,
    CAST(aian_nh_moe AS BIGINT) AS aian_nh_moe,
    CAST(nhpi_nh AS BIGINT) AS nhpi_nh,
    CAST(nhpi_nh_moe AS BIGINT) AS nhpi_nh_moe,
    CAST(other_race_nh AS BIGINT) AS other_race_nh,
    CAST(other_race_nh_moe AS BIGINT) AS other_race_nh_moe,
    CAST(two_or_more_nh AS BIGINT) AS two_or_more_nh,
    CAST(two_or_more_nh_moe AS BIGINT) AS two_or_more_nh_moe,
    CASE WHEN median_household_income_weight >= 0.8 AND occupied_units >= 50 THEN round(median_household_income_sum / median_household_income_weight) END AS median_household_income,
    CASE WHEN median_household_income_weight >= 0.8 AND occupied_units >= 50 AND median_household_income_moe_missing = 0 THEN round(sqrt(median_household_income_moe_squares) / median_household_income_weight) END AS median_household_income_moe,
    CASE WHEN median_household_income_weight >= 0.8 AND occupied_units >= 50 THEN round(median_household_income_published_sum / median_household_income_weight) END AS median_household_income_as_published,
    CASE
      WHEN NOT coalesce(median_household_income_weight >= 0.8 AND occupied_units >= 50, false) THEN 'not_computed'
      WHEN median_household_income_top_coded = 1 THEN 'top_coded'
      WHEN median_household_income_bottom_coded = 1 THEN 'bottom_coded'
      WHEN median_household_income_moe_missing = 1 THEN 'moe_not_computed'
    END AS median_household_income_note,
    CASE WHEN median_gross_rent_weight >= 0.8 AND renter_occupied_units >= 50 THEN round(median_gross_rent_sum / median_gross_rent_weight) END AS median_gross_rent,
    CASE WHEN median_gross_rent_weight >= 0.8 AND renter_occupied_units >= 50 AND median_gross_rent_moe_missing = 0 THEN round(sqrt(median_gross_rent_moe_squares) / median_gross_rent_weight) END AS median_gross_rent_moe,
    CASE WHEN median_gross_rent_weight >= 0.8 AND renter_occupied_units >= 50 THEN round(median_gross_rent_published_sum / median_gross_rent_weight) END AS median_gross_rent_as_published,
    CASE
      WHEN NOT coalesce(median_gross_rent_weight >= 0.8 AND renter_occupied_units >= 50, false) THEN 'not_computed'
      WHEN median_gross_rent_top_coded = 1 THEN 'top_coded'
      WHEN median_gross_rent_bottom_coded = 1 THEN 'bottom_coded'
      WHEN median_gross_rent_moe_missing = 1 THEN 'moe_not_computed'
    END AS median_gross_rent_note,
    CASE WHEN median_home_value_weight >= 0.8 AND owner_occupied_units >= 50 THEN round(median_home_value_sum / median_home_value_weight) END AS median_home_value,
    CASE WHEN median_home_value_weight >= 0.8 AND owner_occupied_units >= 50 AND median_home_value_moe_missing = 0 THEN round(sqrt(median_home_value_moe_squares) / median_home_value_weight) END AS median_home_value_moe,
    CASE WHEN median_home_value_weight >= 0.8 AND owner_occupied_units >= 50 THEN round(median_home_value_published_sum / median_home_value_weight) END AS median_home_value_as_published,
    CASE
      WHEN NOT coalesce(median_home_value_weight >= 0.8 AND owner_occupied_units >= 50, false) THEN 'not_computed'
      WHEN median_home_value_top_coded = 1 THEN 'top_coded'
      WHEN median_home_value_bottom_coded = 1 THEN 'bottom_coded'
      WHEN median_home_value_moe_missing = 1 THEN 'moe_not_computed'
    END AS median_home_value_note
  FROM early
  UNION ALL
  SELECT
    a.zcta,
    a.period,
    2024 AS dollar_year_as_published,
    a.population,
    a.population_moe,
    a.poverty_universe,
    a.poverty_universe_moe,
    a.below_poverty,
    a.below_poverty_moe,
    a.occupied_units,
    a.occupied_units_moe,
    a.owner_occupied_units,
    a.owner_occupied_units_moe,
    a.renter_occupied_units,
    a.renter_occupied_units_moe,
    a.white_nh,
    a.white_nh_moe,
    a.black_nh,
    a.black_nh_moe,
    a.asian_nh,
    a.asian_nh_moe,
    a.hispanic,
    a.hispanic_moe,
    a.aian_nh,
    a.aian_nh_moe,
    a.nhpi_nh,
    a.nhpi_nh_moe,
    a.other_race_nh,
    a.other_race_nh_moe,
    a.two_or_more_nh,
    a.two_or_more_nh_moe,
    a.median_household_income_2024_dollars AS median_household_income,
    a.median_household_income_moe_2024_dollars AS median_household_income_moe,
    a.median_household_income AS median_household_income_as_published,
    a.median_household_income_note,
    a.median_gross_rent_2024_dollars AS median_gross_rent,
    a.median_gross_rent_moe_2024_dollars AS median_gross_rent_moe,
    a.median_gross_rent AS median_gross_rent_as_published,
    a.median_gross_rent_note,
    a.median_home_value_2024_dollars AS median_home_value,
    a.median_home_value_moe_2024_dollars AS median_home_value_moe,
    a.median_home_value AS median_home_value_as_published,
    a.median_home_value_note
  FROM silver.acs_zcta AS a
  WHERE a.period = '2020-2024'
),

measured AS (
  SELECT
    acs.*,
    coalesce(acs.aian_nh, 0) + coalesce(acs.nhpi_nh, 0) + coalesce(acs.other_race_nh, 0) + coalesce(acs.two_or_more_nh, 0)
      AS other_or_multiple_nh,
    round(sqrt(
      power(coalesce(acs.aian_nh_moe, 0), 2) + power(coalesce(acs.nhpi_nh_moe, 0), 2)
      + power(coalesce(acs.other_race_nh_moe, 0), 2) + power(coalesce(acs.two_or_more_nh_moe, 0), 2)
    )) AS other_or_multiple_nh_moe
  FROM acs
),

pcts AS (
  SELECT
    m.*,
    CASE WHEN m.poverty_universe > 0 THEN 100.0 * m.below_poverty / m.poverty_universe END AS poverty_p,
    CASE
      WHEN m.poverty_universe > 0 THEN 100.0 * sqrt(
        power(m.below_poverty_moe, 2)
        + CASE WHEN power(m.below_poverty_moe, 2) >= power(m.below_poverty / m.poverty_universe, 2) * power(m.poverty_universe_moe, 2) THEN -1 ELSE 1 END
        * power(m.below_poverty / m.poverty_universe, 2) * power(m.poverty_universe_moe, 2)
      ) / m.poverty_universe
    END AS poverty_p_moe,
    CASE WHEN m.occupied_units > 0 THEN 100.0 * m.owner_occupied_units / m.occupied_units END AS owner_occupied_p,
    CASE
      WHEN m.occupied_units > 0 THEN 100.0 * sqrt(
        power(m.owner_occupied_units_moe, 2)
        + CASE WHEN power(m.owner_occupied_units_moe, 2) >= power(m.owner_occupied_units / m.occupied_units, 2) * power(m.occupied_units_moe, 2) THEN -1 ELSE 1 END
        * power(m.owner_occupied_units / m.occupied_units, 2) * power(m.occupied_units_moe, 2)
      ) / m.occupied_units
    END AS owner_occupied_p_moe,
    CASE WHEN m.occupied_units > 0 THEN 100.0 * m.renter_occupied_units / m.occupied_units END AS renter_occupied_p,
    CASE
      WHEN m.occupied_units > 0 THEN 100.0 * sqrt(
        power(m.renter_occupied_units_moe, 2)
        + CASE WHEN power(m.renter_occupied_units_moe, 2) >= power(m.renter_occupied_units / m.occupied_units, 2) * power(m.occupied_units_moe, 2) THEN -1 ELSE 1 END
        * power(m.renter_occupied_units / m.occupied_units, 2) * power(m.occupied_units_moe, 2)
      ) / m.occupied_units
    END AS renter_occupied_p_moe,
    CASE WHEN m.population > 0 THEN 100.0 * m.white_nh / m.population END AS white_nh_p,
    CASE
      WHEN m.population > 0 THEN 100.0 * sqrt(
        power(m.white_nh_moe, 2)
        + CASE WHEN power(m.white_nh_moe, 2) >= power(m.white_nh / m.population, 2) * power(m.population_moe, 2) THEN -1 ELSE 1 END
        * power(m.white_nh / m.population, 2) * power(m.population_moe, 2)
      ) / m.population
    END AS white_nh_p_moe,
    CASE WHEN m.population > 0 THEN 100.0 * m.black_nh / m.population END AS black_nh_p,
    CASE
      WHEN m.population > 0 THEN 100.0 * sqrt(
        power(m.black_nh_moe, 2)
        + CASE WHEN power(m.black_nh_moe, 2) >= power(m.black_nh / m.population, 2) * power(m.population_moe, 2) THEN -1 ELSE 1 END
        * power(m.black_nh / m.population, 2) * power(m.population_moe, 2)
      ) / m.population
    END AS black_nh_p_moe,
    CASE WHEN m.population > 0 THEN 100.0 * m.asian_nh / m.population END AS asian_nh_p,
    CASE
      WHEN m.population > 0 THEN 100.0 * sqrt(
        power(m.asian_nh_moe, 2)
        + CASE WHEN power(m.asian_nh_moe, 2) >= power(m.asian_nh / m.population, 2) * power(m.population_moe, 2) THEN -1 ELSE 1 END
        * power(m.asian_nh / m.population, 2) * power(m.population_moe, 2)
      ) / m.population
    END AS asian_nh_p_moe,
    CASE WHEN m.population > 0 THEN 100.0 * m.hispanic / m.population END AS hispanic_p,
    CASE
      WHEN m.population > 0 THEN 100.0 * sqrt(
        power(m.hispanic_moe, 2)
        + CASE WHEN power(m.hispanic_moe, 2) >= power(m.hispanic / m.population, 2) * power(m.population_moe, 2) THEN -1 ELSE 1 END
        * power(m.hispanic / m.population, 2) * power(m.population_moe, 2)
      ) / m.population
    END AS hispanic_p_moe,
    CASE WHEN m.population > 0 THEN 100.0 * m.other_or_multiple_nh / m.population END AS other_or_multiple_nh_p,
    CASE
      WHEN m.population > 0 THEN 100.0 * sqrt(
        power(m.other_or_multiple_nh_moe, 2)
        + CASE WHEN power(m.other_or_multiple_nh_moe, 2) >= power(m.other_or_multiple_nh / m.population, 2) * power(m.population_moe, 2) THEN -1 ELSE 1 END
        * power(m.other_or_multiple_nh / m.population, 2) * power(m.population_moe, 2)
      ) / m.population
    END AS other_or_multiple_nh_p_moe
  FROM measured AS m
),

school_race AS (
  -- all-grades rows; race groups as CCD reports them (White, Black and Asian are not Hispanic, as in the ACS)
  SELECT
    ncessch,
    year,
    SUM(CASE WHEN race_code = 1 THEN enrollment END) AS white,
    SUM(CASE WHEN race_code = 2 THEN enrollment END) AS black,
    SUM(CASE WHEN race_code = 3 THEN enrollment END) AS hispanic,
    SUM(CASE WHEN race_code = 4 THEN enrollment END) AS asian,
    SUM(CASE WHEN race_code IN (5, 6, 7) THEN enrollment END) AS other_or_multiple,
    SUM(CASE WHEN race_code BETWEEN 1 AND 7 THEN enrollment END) AS known_race
  FROM silver.enrollment_race
  WHERE grade_code = 99
  GROUP BY ncessch, year
  HAVING SUM(CASE WHEN race_code BETWEEN 1 AND 7 THEN enrollment END) > 0
),

school_years AS (
  SELECT
    z.zcta,
    CASE WHEN p.school_year <= 2019 THEN '2015-2019' ELSE '2020-2024' END AS period,
    p.ncessch,
    p.school_year,
    p.total_enrollment,
    m.meps_poverty_pct,
    n.tract_poverty_pct,
    r.white,
    r.black,
    r.hispanic,
    r.asian,
    r.other_or_multiple,
    r.known_race
  FROM gold.school_year_profile AS p
  INNER JOIN silver.zip_zcta AS z ON z.zip = p.zip
  LEFT JOIN gold.school_year_measures AS m ON m.ncessch = p.ncessch AND m.school_year = p.school_year
  LEFT JOIN gold.school_neighborhood_poverty AS n
    ON n.ncessch = p.ncessch AND n.period = CASE WHEN p.school_year <= 2019 THEN '2015-2019' ELSE '2020-2024' END
  LEFT JOIN school_race AS r ON r.ncessch = p.ncessch AND r.year = p.school_year
  WHERE p.total_enrollment > 0 AND p.school_year BETWEEN 2015 AND 2024
),

period_years AS (
  SELECT period, COUNT(DISTINCT school_year) AS years FROM school_years GROUP BY period
),

meps_span AS (
  -- the last school year MEPS publishes (2022-23 when built)
  SELECT MAX(CASE WHEN meps_poverty_pct IS NOT NULL THEN school_year END) AS last_year FROM school_years
),

schools AS (
  SELECT
    y.zcta,
    y.period,
    COUNT(DISTINCT y.ncessch) AS schools,
    round(SUM(y.total_enrollment) / MAX(py.years)) AS students_per_year,
    round(
      SUM(y.meps_poverty_pct * y.total_enrollment)
      / SUM(CASE WHEN y.meps_poverty_pct IS NOT NULL THEN y.total_enrollment END), 1
    ) AS meps_poverty_pct_avg,
    round(
      100.0 * coalesce(SUM(CASE WHEN y.meps_poverty_pct IS NOT NULL THEN y.total_enrollment END), 0)
      / SUM(CASE WHEN y.school_year <= ms.last_year THEN y.total_enrollment END), 1
    ) AS meps_students_covered_pct,
    MIN(CASE WHEN y.meps_poverty_pct IS NOT NULL THEN y.school_year END) AS meps_first_school_year,
    MAX(CASE WHEN y.meps_poverty_pct IS NOT NULL THEN y.school_year END) AS meps_last_school_year,
    round(
      SUM(y.tract_poverty_pct * y.total_enrollment)
      / SUM(CASE WHEN y.tract_poverty_pct IS NOT NULL THEN y.total_enrollment END), 1
    ) AS tract_poverty_pct_avg,
    round(100.0 * SUM(y.white) / SUM(y.known_race), 1) AS students_white_pct,
    round(100.0 * SUM(y.black) / SUM(y.known_race), 1) AS students_black_pct,
    round(100.0 * SUM(y.hispanic) / SUM(y.known_race), 1) AS students_hispanic_pct,
    round(100.0 * SUM(y.asian) / SUM(y.known_race), 1) AS students_asian_pct,
    round(100.0 * SUM(y.other_or_multiple) / SUM(y.known_race), 1) AS students_other_or_multiple_pct
  FROM school_years AS y
  INNER JOIN period_years AS py ON py.period = y.period
  CROSS JOIN meps_span AS ms
  GROUP BY y.zcta, y.period
)

SELECT
  g.zcta,
  per.period,
  per.school_years_label,
  g.state_fips,
  CASE g.state_fips WHEN 11 THEN 'District of Columbia' WHEN 24 THEN 'Maryland' WHEN 51 THEN 'Virginia' END AS state_name,
  g.county_fips,
  cn.county_name,
  CASE
    WHEN g.population_2020 > 0 THEN coalesce(d.dmv_residents, 0) / g.population_2020 > 0.5
    ELSE g.county_fips IN (SELECT dj.county_fips FROM gold.dmv_jurisdiction AS dj)
  END AS in_dmv_region,
  CASE WHEN g.population_2020 > 0 THEN round(coalesce(d.dmv_residents, 0) / g.population_2020, 4) END AS dmv_resident_share,
  g.population_2020,
  g.boundary_changed,
  g.same_code_share,
  per.period = '2015-2019' AS acs_converted_from_2010,
  p.population AS acs_population,
  p.population_moe AS acs_population_moe,
  p.median_household_income,
  p.median_household_income_moe,
  CASE
    WHEN p.median_household_income IS NULL THEN 'no_estimate'
    WHEN p.median_household_income_moe IS NULL THEN 'use_with_caution'
    WHEN p.median_household_income_moe / 1.645 / p.median_household_income < 0.15 THEN 'reliable'
    WHEN p.median_household_income_moe / 1.645 / p.median_household_income < 0.30 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS median_household_income_reliability,
  p.median_household_income_note,
  p.median_household_income_as_published,
  p.median_gross_rent,
  p.median_gross_rent_moe,
  CASE
    WHEN p.median_gross_rent IS NULL THEN 'no_estimate'
    WHEN p.median_gross_rent_moe IS NULL THEN 'use_with_caution'
    WHEN p.median_gross_rent_moe / 1.645 / p.median_gross_rent < 0.15 THEN 'reliable'
    WHEN p.median_gross_rent_moe / 1.645 / p.median_gross_rent < 0.30 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS median_gross_rent_reliability,
  p.median_gross_rent_note,
  p.median_gross_rent_as_published,
  p.median_home_value,
  p.median_home_value_moe,
  CASE
    WHEN p.median_home_value IS NULL THEN 'no_estimate'
    WHEN p.median_home_value_moe IS NULL THEN 'use_with_caution'
    WHEN p.median_home_value_moe / 1.645 / p.median_home_value < 0.15 THEN 'reliable'
    WHEN p.median_home_value_moe / 1.645 / p.median_home_value < 0.30 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS median_home_value_reliability,
  p.median_home_value_note,
  p.median_home_value_as_published,
  p.dollar_year_as_published,
  p.poverty_universe,
  round(p.poverty_p, 1) AS poverty_pct,
  round(p.poverty_p_moe, 1) AS poverty_pct_moe,
  CASE
    WHEN p.poverty_p IS NULL THEN 'no_estimate'
    WHEN p.poverty_p_moe < 5 THEN 'reliable'
    WHEN p.poverty_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS poverty_reliability,
  p.occupied_units,
  round(p.owner_occupied_p, 1) AS owner_occupied_pct,
  round(p.owner_occupied_p_moe, 1) AS owner_occupied_pct_moe,
  CASE
    WHEN p.owner_occupied_p IS NULL THEN 'no_estimate'
    WHEN p.owner_occupied_p_moe < 5 THEN 'reliable'
    WHEN p.owner_occupied_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS owner_occupied_reliability,
  round(p.renter_occupied_p, 1) AS renter_occupied_pct,
  round(p.renter_occupied_p_moe, 1) AS renter_occupied_pct_moe,
  CASE
    WHEN p.renter_occupied_p IS NULL THEN 'no_estimate'
    WHEN p.renter_occupied_p_moe < 5 THEN 'reliable'
    WHEN p.renter_occupied_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS renter_occupied_reliability,
  round(p.white_nh_p, 1) AS white_nh_pct,
  round(p.white_nh_p_moe, 1) AS white_nh_pct_moe,
  CASE
    WHEN p.white_nh_p IS NULL THEN 'no_estimate'
    WHEN p.white_nh_p_moe < 5 THEN 'reliable'
    WHEN p.white_nh_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS white_nh_reliability,
  round(p.black_nh_p, 1) AS black_nh_pct,
  round(p.black_nh_p_moe, 1) AS black_nh_pct_moe,
  CASE
    WHEN p.black_nh_p IS NULL THEN 'no_estimate'
    WHEN p.black_nh_p_moe < 5 THEN 'reliable'
    WHEN p.black_nh_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS black_nh_reliability,
  round(p.asian_nh_p, 1) AS asian_nh_pct,
  round(p.asian_nh_p_moe, 1) AS asian_nh_pct_moe,
  CASE
    WHEN p.asian_nh_p IS NULL THEN 'no_estimate'
    WHEN p.asian_nh_p_moe < 5 THEN 'reliable'
    WHEN p.asian_nh_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS asian_nh_reliability,
  round(p.hispanic_p, 1) AS hispanic_pct,
  round(p.hispanic_p_moe, 1) AS hispanic_pct_moe,
  CASE
    WHEN p.hispanic_p IS NULL THEN 'no_estimate'
    WHEN p.hispanic_p_moe < 5 THEN 'reliable'
    WHEN p.hispanic_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS hispanic_reliability,
  round(p.other_or_multiple_nh_p, 1) AS other_or_multiple_nh_pct,
  round(p.other_or_multiple_nh_p_moe, 1) AS other_or_multiple_nh_pct_moe,
  CASE
    WHEN p.other_or_multiple_nh_p IS NULL THEN 'no_estimate'
    WHEN p.other_or_multiple_nh_p_moe < 5 THEN 'reliable'
    WHEN p.other_or_multiple_nh_p_moe < 10 THEN 'use_with_caution'
    ELSE 'unreliable'
  END AS other_or_multiple_nh_reliability,
  CASE per.period WHEN '2015-2019' THEN w.zhvi_2015_2019 ELSE w.zhvi_2020_2024 END AS zillow_home_value,
  coalesce(CASE per.period WHEN '2015-2019' THEN w.zhvi_2015_2019_months ELSE w.zhvi_2020_2024_months END, 0)
    AS zillow_months,
  coalesce(
    CASE per.period WHEN '2015-2019' THEN w.zhvi_2015_2019_status ELSE w.zhvi_2020_2024_status END,
    'not_covered'
  ) AS zillow_status,
  coalesce(s.schools, 0) AS schools,
  coalesce(s.students_per_year, 0) AS students_per_year,
  s.meps_poverty_pct_avg,
  s.meps_students_covered_pct,
  s.meps_first_school_year,
  s.meps_last_school_year,
  s.tract_poverty_pct_avg,
  s.students_white_pct,
  s.students_black_pct,
  s.students_hispanic_pct,
  s.students_asian_pct,
  s.students_other_or_multiple_pct
FROM geo AS g
CROSS JOIN per
LEFT JOIN county_names AS cn ON cn.county_fips = g.county_fips
LEFT JOIN dmv AS d ON d.zcta = g.zcta
LEFT JOIN pcts AS p ON p.zcta = g.zcta AND p.period = per.period
LEFT JOIN silver.zillow_zip AS w ON w.zip = g.zcta
LEFT JOIN schools AS s ON s.zcta = g.zcta AND s.period = per.period;
