-- Silver: ACS 5-year estimates for the neighborhood layer, and the price index that puts dollars in 2024 terms
-- (D-043).
--   silver.cpi_u_rs    R-CPI-U-RS annual averages, the index the Census Bureau uses to compare ACS dollars.
--   silver.acs_zcta    one row per ZIP area (ZCTA) per period, every ZIP area in the US: income, poverty, housing
--                      and race, each with its margin of error (90% level).
--   silver.acs_tract   one row per census tract per period, DC, MD and VA: poverty (B17001).
-- Periods: 2015-2019 (2010 ZIP areas and tracts, 2019 dollars) and 2020-2024 (2020 ones, 2024 dollars). The
-- period comes from the raw file's folder (period=...).
-- The Census marks missing values with negative codes. Here they become NULL and the median's _note says why:
--   -666666666  not_computed        too few sample cases for an estimate
--   -222222222  moe_not_computed    too few sample cases for a margin of error
--   -333333333  moe_open_interval   the median is in the lowest or highest interval, so no margin of error
--   -555555555  (counts only)       the estimate is fixed by the population controls: margin of error 0
-- Medians at the table's limit are kept as delivered and flagged top_coded (250001 means "250,000 or more") or
-- bottom_coded. Their 2024-dollar value is only a bound.
-- Medians, with their ACS field:
--   median_household_income  B19013_001  (top code 250001, bottom code 2499)
--   median_gross_rent        B25064_001  (top code 3501, bottom code 99)
--   median_home_value        B25077_001  (top code 2000001, bottom code 9999)
-- Counts, with their ACS field:
--   poverty_universe         B17001_001  People whose poverty status is known
--   below_poverty            B17001_002  People below the poverty line
--   occupied_units           B25003_001  Occupied housing units
--   owner_occupied_units     B25003_002  Owner-occupied housing units
--   renter_occupied_units    B25003_003  Renter-occupied housing units
--   population               B03002_001  Total population
--   white_nh                 B03002_003  White alone, not Hispanic or Latino
--   black_nh                 B03002_004  Black or African American alone, not Hispanic or Latino
--   aian_nh                  B03002_005  American Indian and Alaska Native alone, not Hispanic or Latino
--   asian_nh                 B03002_006  Asian alone, not Hispanic or Latino
--   nhpi_nh                  B03002_007  Native Hawaiian and Other Pacific Islander alone, not Hispanic or Latino
--   other_race_nh            B03002_008  Some other race alone, not Hispanic or Latino
--   two_or_more_nh           B03002_009  Two or more races, not Hispanic or Latino
--   hispanic                 B03002_012  Hispanic or Latino, of any race
-- Dollars: _2024_dollars = value x R-CPI-U-RS 2024 / R-CPI-U-RS of the period's last year, as the Census Bureau
-- advises for comparing ACS periods. Margins of error scale by the same factor. The original value is kept.
-- Requires: sql/silver/005_quarantine.sql.

-- R-CPI-U-RS, all items, U.S. city average, December 1977 = 100, annual averages, from BLS's
-- r-cpi-u-rs-allitems.xlsx (https://www.bls.gov/cpi/research-series/r-cpi-u-rs-home.htm), as corrected on
-- 2026-04-03 and read on 2026-12-11. BLS refuses scripted downloads, so the two values are kept here (D-043).
CREATE OR REPLACE TABLE silver.cpi_u_rs
COMMENT 'R-CPI-U-RS (BLS Consumer Price Index Retroactive Series, all items, December 1977 = 100), annual averages for the last year of each ACS period. Read from BLS r-cpi-u-rs-allitems.xlsx, corrected 2026-04-03 (D-043).'
AS
SELECT year, annual_average
FROM VALUES (2019, 375.81333333333333D), (2024, 462.51116666666667D) AS t (year, annual_average);

CREATE OR REPLACE VIEW silver.v_acs_period AS
SELECT
  p.period,
  p.dollar_year,
  latest.annual_average / own.annual_average AS to_2024_dollars
FROM (VALUES ('2015-2019', 2019), ('2020-2024', 2024)) AS p (period, dollar_year)
INNER JOIN silver.cpi_u_rs AS own ON own.year = p.dollar_year
INNER JOIN silver.cpi_u_rs AS latest ON latest.year = 2024;

CREATE OR REPLACE VIEW silver.v_acs_zcta_checked AS
WITH typed AS (
  SELECT
    trim(b.`zip code tabulation area`) AS zcta,
    NULLIF(regexp_extract(b._source_file, 'period=([0-9]{4}-[0-9]{4})/', 1), '') AS period,
    -- the source column NAME, renamed in lower case
    b.NAME AS name,  -- noqa: AL09
    try_cast(b.B19013_001E AS DOUBLE) AS median_household_income_e,
    try_cast(b.B19013_001M AS DOUBLE) AS median_household_income_m,
    try_cast(b.B25064_001E AS DOUBLE) AS median_gross_rent_e,
    try_cast(b.B25064_001M AS DOUBLE) AS median_gross_rent_m,
    try_cast(b.B25077_001E AS DOUBLE) AS median_home_value_e,
    try_cast(b.B25077_001M AS DOUBLE) AS median_home_value_m,
    try_cast(b.B17001_001E AS DOUBLE) AS poverty_universe_e,
    try_cast(b.B17001_001M AS DOUBLE) AS poverty_universe_m,
    try_cast(b.B17001_002E AS DOUBLE) AS below_poverty_e,
    try_cast(b.B17001_002M AS DOUBLE) AS below_poverty_m,
    try_cast(b.B25003_001E AS DOUBLE) AS occupied_units_e,
    try_cast(b.B25003_001M AS DOUBLE) AS occupied_units_m,
    try_cast(b.B25003_002E AS DOUBLE) AS owner_occupied_units_e,
    try_cast(b.B25003_002M AS DOUBLE) AS owner_occupied_units_m,
    try_cast(b.B25003_003E AS DOUBLE) AS renter_occupied_units_e,
    try_cast(b.B25003_003M AS DOUBLE) AS renter_occupied_units_m,
    try_cast(b.B03002_001E AS DOUBLE) AS population_e,
    try_cast(b.B03002_001M AS DOUBLE) AS population_m,
    try_cast(b.B03002_003E AS DOUBLE) AS white_nh_e,
    try_cast(b.B03002_003M AS DOUBLE) AS white_nh_m,
    try_cast(b.B03002_004E AS DOUBLE) AS black_nh_e,
    try_cast(b.B03002_004M AS DOUBLE) AS black_nh_m,
    try_cast(b.B03002_005E AS DOUBLE) AS aian_nh_e,
    try_cast(b.B03002_005M AS DOUBLE) AS aian_nh_m,
    try_cast(b.B03002_006E AS DOUBLE) AS asian_nh_e,
    try_cast(b.B03002_006M AS DOUBLE) AS asian_nh_m,
    try_cast(b.B03002_007E AS DOUBLE) AS nhpi_nh_e,
    try_cast(b.B03002_007M AS DOUBLE) AS nhpi_nh_m,
    try_cast(b.B03002_008E AS DOUBLE) AS other_race_nh_e,
    try_cast(b.B03002_008M AS DOUBLE) AS other_race_nh_m,
    try_cast(b.B03002_009E AS DOUBLE) AS two_or_more_nh_e,
    try_cast(b.B03002_009M AS DOUBLE) AS two_or_more_nh_m,
    try_cast(b.B03002_012E AS DOUBLE) AS hispanic_e,
    try_cast(b.B03002_012M AS DOUBLE) AS hispanic_m,
    b.`zip code tabulation area` AS zcta_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.acs_zcta AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN zcta IS NULL OR period IS NULL THEN 'missing_key'
      WHEN period NOT IN ('2015-2019', '2020-2024') THEN 'bad_year'
      WHEN NOT (zcta RLIKE '^[0-9]{5}$') THEN 'bad_id_format'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY zcta, period
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.acs_zcta
COMMENT 'ACS 5-year estimates by ZIP Code Tabulation Area (ZCTA), one row per ZIP area per period (2015-2019 on 2010 ZIP areas, 2020-2024 on 2020 ones), every ZIP area in the US. Each value has its 90% margin of error (_moe). Dollars are in the period''s last-year dollars, with _2024_dollars columns added (R-CPI-U-RS). Census missing codes are NULL; a median''s _note says why (D-043).'
AS
SELECT
  c.zcta,
  c.period,
  p.dollar_year,
  CASE WHEN c.median_household_income_e >= 0 THEN c.median_household_income_e END AS median_household_income,
  CASE WHEN c.median_household_income_m >= 0 THEN c.median_household_income_m END AS median_household_income_moe,
  CASE
    WHEN c.median_household_income_e IS NULL OR c.median_household_income_e < 0 THEN 'not_computed'
    WHEN c.median_household_income_e = 250001 THEN 'top_coded'
    WHEN c.median_household_income_e = 2499 THEN 'bottom_coded'
    WHEN c.median_household_income_m = -333333333 THEN 'moe_open_interval'
    WHEN c.median_household_income_m IS NULL OR c.median_household_income_m < 0 THEN 'moe_not_computed'
  END AS median_household_income_note,
  round(CASE WHEN c.median_household_income_e >= 0 THEN c.median_household_income_e END * p.to_2024_dollars) AS median_household_income_2024_dollars,
  round(CASE WHEN c.median_household_income_m >= 0 THEN c.median_household_income_m END * p.to_2024_dollars) AS median_household_income_moe_2024_dollars,
  CASE WHEN c.median_gross_rent_e >= 0 THEN c.median_gross_rent_e END AS median_gross_rent,
  CASE WHEN c.median_gross_rent_m >= 0 THEN c.median_gross_rent_m END AS median_gross_rent_moe,
  CASE
    WHEN c.median_gross_rent_e IS NULL OR c.median_gross_rent_e < 0 THEN 'not_computed'
    WHEN c.median_gross_rent_e = 3501 THEN 'top_coded'
    WHEN c.median_gross_rent_e = 99 THEN 'bottom_coded'
    WHEN c.median_gross_rent_m = -333333333 THEN 'moe_open_interval'
    WHEN c.median_gross_rent_m IS NULL OR c.median_gross_rent_m < 0 THEN 'moe_not_computed'
  END AS median_gross_rent_note,
  round(CASE WHEN c.median_gross_rent_e >= 0 THEN c.median_gross_rent_e END * p.to_2024_dollars) AS median_gross_rent_2024_dollars,
  round(CASE WHEN c.median_gross_rent_m >= 0 THEN c.median_gross_rent_m END * p.to_2024_dollars) AS median_gross_rent_moe_2024_dollars,
  CASE WHEN c.median_home_value_e >= 0 THEN c.median_home_value_e END AS median_home_value,
  CASE WHEN c.median_home_value_m >= 0 THEN c.median_home_value_m END AS median_home_value_moe,
  CASE
    WHEN c.median_home_value_e IS NULL OR c.median_home_value_e < 0 THEN 'not_computed'
    WHEN c.median_home_value_e = 2000001 THEN 'top_coded'
    WHEN c.median_home_value_e = 9999 THEN 'bottom_coded'
    WHEN c.median_home_value_m = -333333333 THEN 'moe_open_interval'
    WHEN c.median_home_value_m IS NULL OR c.median_home_value_m < 0 THEN 'moe_not_computed'
  END AS median_home_value_note,
  round(CASE WHEN c.median_home_value_e >= 0 THEN c.median_home_value_e END * p.to_2024_dollars) AS median_home_value_2024_dollars,
  round(CASE WHEN c.median_home_value_m >= 0 THEN c.median_home_value_m END * p.to_2024_dollars) AS median_home_value_moe_2024_dollars,
  CAST(CASE WHEN c.poverty_universe_e >= 0 THEN c.poverty_universe_e END AS BIGINT) AS poverty_universe,
  CAST(CASE WHEN c.poverty_universe_m >= 0 THEN c.poverty_universe_m WHEN c.poverty_universe_m = -555555555 THEN 0 END AS BIGINT) AS poverty_universe_moe,
  CAST(CASE WHEN c.below_poverty_e >= 0 THEN c.below_poverty_e END AS BIGINT) AS below_poverty,
  CAST(CASE WHEN c.below_poverty_m >= 0 THEN c.below_poverty_m WHEN c.below_poverty_m = -555555555 THEN 0 END AS BIGINT) AS below_poverty_moe,
  CAST(CASE WHEN c.occupied_units_e >= 0 THEN c.occupied_units_e END AS BIGINT) AS occupied_units,
  CAST(CASE WHEN c.occupied_units_m >= 0 THEN c.occupied_units_m WHEN c.occupied_units_m = -555555555 THEN 0 END AS BIGINT) AS occupied_units_moe,
  CAST(CASE WHEN c.owner_occupied_units_e >= 0 THEN c.owner_occupied_units_e END AS BIGINT) AS owner_occupied_units,
  CAST(CASE WHEN c.owner_occupied_units_m >= 0 THEN c.owner_occupied_units_m WHEN c.owner_occupied_units_m = -555555555 THEN 0 END AS BIGINT) AS owner_occupied_units_moe,
  CAST(CASE WHEN c.renter_occupied_units_e >= 0 THEN c.renter_occupied_units_e END AS BIGINT) AS renter_occupied_units,
  CAST(CASE WHEN c.renter_occupied_units_m >= 0 THEN c.renter_occupied_units_m WHEN c.renter_occupied_units_m = -555555555 THEN 0 END AS BIGINT) AS renter_occupied_units_moe,
  CAST(CASE WHEN c.population_e >= 0 THEN c.population_e END AS BIGINT) AS population,
  CAST(CASE WHEN c.population_m >= 0 THEN c.population_m WHEN c.population_m = -555555555 THEN 0 END AS BIGINT) AS population_moe,
  CAST(CASE WHEN c.white_nh_e >= 0 THEN c.white_nh_e END AS BIGINT) AS white_nh,
  CAST(CASE WHEN c.white_nh_m >= 0 THEN c.white_nh_m WHEN c.white_nh_m = -555555555 THEN 0 END AS BIGINT) AS white_nh_moe,
  CAST(CASE WHEN c.black_nh_e >= 0 THEN c.black_nh_e END AS BIGINT) AS black_nh,
  CAST(CASE WHEN c.black_nh_m >= 0 THEN c.black_nh_m WHEN c.black_nh_m = -555555555 THEN 0 END AS BIGINT) AS black_nh_moe,
  CAST(CASE WHEN c.aian_nh_e >= 0 THEN c.aian_nh_e END AS BIGINT) AS aian_nh,
  CAST(CASE WHEN c.aian_nh_m >= 0 THEN c.aian_nh_m WHEN c.aian_nh_m = -555555555 THEN 0 END AS BIGINT) AS aian_nh_moe,
  CAST(CASE WHEN c.asian_nh_e >= 0 THEN c.asian_nh_e END AS BIGINT) AS asian_nh,
  CAST(CASE WHEN c.asian_nh_m >= 0 THEN c.asian_nh_m WHEN c.asian_nh_m = -555555555 THEN 0 END AS BIGINT) AS asian_nh_moe,
  CAST(CASE WHEN c.nhpi_nh_e >= 0 THEN c.nhpi_nh_e END AS BIGINT) AS nhpi_nh,
  CAST(CASE WHEN c.nhpi_nh_m >= 0 THEN c.nhpi_nh_m WHEN c.nhpi_nh_m = -555555555 THEN 0 END AS BIGINT) AS nhpi_nh_moe,
  CAST(CASE WHEN c.other_race_nh_e >= 0 THEN c.other_race_nh_e END AS BIGINT) AS other_race_nh,
  CAST(CASE WHEN c.other_race_nh_m >= 0 THEN c.other_race_nh_m WHEN c.other_race_nh_m = -555555555 THEN 0 END AS BIGINT) AS other_race_nh_moe,
  CAST(CASE WHEN c.two_or_more_nh_e >= 0 THEN c.two_or_more_nh_e END AS BIGINT) AS two_or_more_nh,
  CAST(CASE WHEN c.two_or_more_nh_m >= 0 THEN c.two_or_more_nh_m WHEN c.two_or_more_nh_m = -555555555 THEN 0 END AS BIGINT) AS two_or_more_nh_moe,
  CAST(CASE WHEN c.hispanic_e >= 0 THEN c.hispanic_e END AS BIGINT) AS hispanic,
  CAST(CASE WHEN c.hispanic_m >= 0 THEN c.hispanic_m WHEN c.hispanic_m = -555555555 THEN 0 END AS BIGINT) AS hispanic_moe,
  c._source_file,
  c._ingested_at
FROM silver.v_acs_zcta_checked AS c
INNER JOIN silver.v_acs_period AS p ON p.period = c.period
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.acs_zcta',
  _source_file,
  final_reason,
  NULL,
  NULL,
  period,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_acs_zcta_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_acs_tract_checked AS
WITH typed AS (
  SELECT
    concat(trim(b.state), trim(b.county), trim(b.tract)) AS tract_geoid,
    NULLIF(regexp_extract(b._source_file, 'period=([0-9]{4}-[0-9]{4})/', 1), '') AS period,
    try_cast(b.state AS INT) AS state_fips,
    -- the source column NAME, renamed in lower case
    b.NAME AS name,  -- noqa: AL09
    try_cast(b.B17001_001E AS DOUBLE) AS poverty_universe_e,
    try_cast(b.B17001_001M AS DOUBLE) AS poverty_universe_m,
    try_cast(b.B17001_002E AS DOUBLE) AS below_poverty_e,
    try_cast(b.B17001_002M AS DOUBLE) AS below_poverty_m,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.acs_tract AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN tract_geoid IS NULL OR period IS NULL THEN 'missing_key'
      WHEN period NOT IN ('2015-2019', '2020-2024') THEN 'bad_year'
      WHEN NOT (tract_geoid RLIKE '^[0-9]{11}$') THEN 'bad_id_format'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY tract_geoid, period
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.acs_tract
COMMENT 'ACS 5-year poverty (B17001) by census tract in DC, MD and VA, one row per tract per period: 2015-2019 on 2010 tracts, 2020-2024 on 2020 tracts. tract_geoid is 11 digits (state, county, tract). Counts with 90% margins of error; poverty_pct is below_poverty / poverty_universe (D-043).'
AS
SELECT
  c.tract_geoid,
  c.period,
  c.state_fips,
  c.name,
  CAST(CASE WHEN c.poverty_universe_e >= 0 THEN c.poverty_universe_e END AS BIGINT) AS poverty_universe,
  CAST(CASE WHEN c.poverty_universe_m >= 0 THEN c.poverty_universe_m WHEN c.poverty_universe_m = -555555555 THEN 0 END AS BIGINT) AS poverty_universe_moe,
  CAST(CASE WHEN c.below_poverty_e >= 0 THEN c.below_poverty_e END AS BIGINT) AS below_poverty,
  CAST(CASE WHEN c.below_poverty_m >= 0 THEN c.below_poverty_m WHEN c.below_poverty_m = -555555555 THEN 0 END AS BIGINT) AS below_poverty_moe,
  CASE
    WHEN c.poverty_universe_e > 0 AND c.below_poverty_e >= 0 THEN round(100.0 * c.below_poverty_e / c.poverty_universe_e, 2)
  END AS poverty_pct,
  c._source_file,
  c._ingested_at
FROM silver.v_acs_tract_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.acs_tract',
  _source_file,
  final_reason,
  NULL,
  NULL,
  period,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_acs_tract_checked
WHERE final_reason IS NOT NULL;
