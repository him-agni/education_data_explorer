-- Silver: the two poverty sources of v2 (D-042).
--   silver.school_meps            one row per school per year: MEPS, the Urban Institute's modelled share of
--                                 students in poverty, with its standard error. 2015-2022 (2022 = 2022-23).
--   silver.district_saipe         one row per SAIPE area per year: the Census estimate of children aged 5-17
--                                 living in the area and how many of them are in poverty. 2015-2024.
--   silver.saipe_area_district    which school district serves each SAIPE area, where the two differ.
-- Cleaning: trim and zero-pad ncessch to 12 digits and leaid to 7, try_cast every number, keep the latest-ingested
-- row per key. Urban's missing codes (-1, -2, -3) become NULL. Rejected rows go to silver.quarantine.
-- Units: MEPS arrives as a percent (25.6) and SAIPE as a fraction (0.288). Both are stored as percents here, and
-- the SAIPE percent is recomputed from the two counts so that combined areas can be recomputed the same way.
-- SAIPE's year is the calendar year of the Census estimate (DC 2015 is the July 2015 population); it is stored
-- against the school year that starts that fall, as Urban does.
-- MEPS lists schools with no students with an empty estimate; those rows are kept, with NULL values.
-- Requires: sql/silver/005_quarantine.sql and 020_district_year.sql.

CREATE OR REPLACE VIEW silver.v_school_meps_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.ncessch) RLIKE '^[0-9]{1,12}$' THEN lpad(trim(b.ncessch), 12, '0') ELSE NULLIF(trim(b.ncessch), '') END AS ncessch,
    CASE WHEN trim(b.leaid) RLIKE '^[0-9]{1,7}$' THEN lpad(trim(b.leaid), 7, '0') ELSE NULLIF(trim(b.leaid), '') END AS leaid,
    try_cast(b.year AS INT) AS year,
    try_cast(b.fips AS INT) AS state_fips,
    try_cast(b.meps_poverty_pct AS DOUBLE) AS meps_poverty_pct_raw,
    try_cast(b.meps_poverty_se AS DOUBLE) AS meps_poverty_se_raw,
    CAST(try_cast(b.meps_poverty_ptl AS DOUBLE) AS INT) AS meps_poverty_ptl_raw,
    try_cast(b.meps_mod_poverty_pct AS DOUBLE) AS meps_mod_poverty_pct_raw,
    CAST(try_cast(b.meps_mod_poverty_ptl AS DOUBLE) AS INT) AS meps_mod_poverty_ptl_raw,
    b.ncessch AS ncessch_raw,
    b.leaid AS leaid_raw,
    b.year AS year_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.meps AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN ncessch IS NULL OR year IS NULL THEN 'missing_key'
      WHEN year NOT BETWEEN 2000 AND 2100 THEN 'bad_year'
      WHEN NOT (ncessch RLIKE '^[0-9]{12}$') OR leaid IS NULL OR NOT (leaid RLIKE '^[0-9]{7}$') THEN 'bad_id_format'
      WHEN
        state_fips IS NULL
        OR substr(ncessch, 1, 2) <> lpad(CAST(state_fips AS STRING), 2, '0')
        OR substr(leaid, 1, 2) <> lpad(CAST(state_fips AS STRING), 2, '0') THEN 'state_mismatch'
      WHEN meps_poverty_pct_raw > 100 OR meps_mod_poverty_pct_raw > 100 THEN 'out_of_range'
      WHEN meps_poverty_pct_raw < 0 AND meps_poverty_pct_raw NOT IN (-1, -2, -3) THEN 'out_of_range'
      WHEN meps_poverty_se_raw < 0 AND meps_poverty_se_raw NOT IN (-1, -2, -3) THEN 'out_of_range'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY ncessch, year
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.school_meps
COMMENT 'MEPS (Model Estimates of Poverty in Schools, Urban Institute): one row per school (ncessch) per year, 2015-2022. Modelled percent of students in poverty with its standard error, in percentage points. An estimate, not a count. NULL for schools with no students (D-042).'
AS
SELECT
  c.ncessch,
  c.year,
  c.state_fips,
  c.leaid,
  CASE WHEN c.meps_poverty_pct_raw >= 0 THEN c.meps_poverty_pct_raw END AS meps_poverty_pct,
  CASE WHEN c.meps_poverty_se_raw >= 0 THEN c.meps_poverty_se_raw END AS meps_poverty_se,
  CASE WHEN c.meps_poverty_ptl_raw >= 0 THEN c.meps_poverty_ptl_raw END AS meps_poverty_percentile,
  CASE WHEN c.meps_mod_poverty_pct_raw >= 0 THEN c.meps_mod_poverty_pct_raw END AS meps_mod_poverty_pct,
  CASE WHEN c.meps_mod_poverty_ptl_raw >= 0 THEN c.meps_mod_poverty_ptl_raw END AS meps_mod_poverty_percentile,
  c._source_file,
  c._ingested_at
FROM silver.v_school_meps_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.meps',
  _source_file,
  final_reason,
  ncessch_raw,
  leaid_raw,
  year_raw,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_school_meps_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_district_saipe_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.leaid) RLIKE '^[0-9]{1,7}$' THEN lpad(trim(b.leaid), 7, '0') ELSE NULLIF(trim(b.leaid), '') END AS leaid,
    try_cast(b.year AS INT) AS year,
    try_cast(b.fips AS INT) AS state_fips,
    b.district_name AS saipe_area_name,
    CAST(try_cast(b.est_population_total AS DOUBLE) AS BIGINT) AS population_total_raw,
    CAST(try_cast(b.est_population_5_17 AS DOUBLE) AS BIGINT) AS children_5_17_raw,
    CAST(try_cast(b.est_population_5_17_poverty AS DOUBLE) AS BIGINT) AS children_5_17_poverty_raw,
    b.leaid AS leaid_raw,
    b.year AS year_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.saipe AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN leaid IS NULL OR year IS NULL THEN 'missing_key'
      WHEN year NOT BETWEEN 2000 AND 2100 THEN 'bad_year'
      WHEN NOT (leaid RLIKE '^[0-9]{7}$') THEN 'bad_id_format'
      WHEN state_fips IS NULL OR substr(leaid, 1, 2) <> lpad(CAST(state_fips AS STRING), 2, '0') THEN 'state_mismatch'
      WHEN children_5_17_poverty_raw > children_5_17_raw AND children_5_17_raw >= 0 THEN 'out_of_range'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY leaid, year
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.district_saipe
COMMENT 'Census SAIPE school-district estimates: one row per SAIPE area (leaid) per year, 2015-2024. Children aged 5-17 living in the area and how many are in poverty, with the percent. year is the calendar year of the estimate. Counts children who live in the area, wherever they go to school (D-042).'
AS
SELECT
  c.leaid,
  c.year,
  c.state_fips,
  c.saipe_area_name,
  CASE WHEN c.population_total_raw >= 0 THEN c.population_total_raw END AS population_total,
  CASE WHEN c.children_5_17_raw >= 0 THEN c.children_5_17_raw END AS children_5_17,
  CASE WHEN c.children_5_17_poverty_raw >= 0 THEN c.children_5_17_poverty_raw END AS children_5_17_poverty,
  CASE
    WHEN c.children_5_17_raw > 0 AND c.children_5_17_poverty_raw >= 0
      THEN round(100.0 * c.children_5_17_poverty_raw / c.children_5_17_raw, 2)
  END AS children_5_17_poverty_pct,
  c._source_file,
  c._ingested_at
FROM silver.v_district_saipe_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.saipe',
  _source_file,
  final_reason,
  NULL,
  leaid_raw,
  year_raw,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_district_saipe_checked
WHERE final_reason IS NOT NULL;

-- SAIPE areas follow city and county lines; in Virginia a few of them are served by another area's school district.
-- Every SAIPE area not listed here is served by the district with its own leaid. served_by_leaid NULL means the
-- area's schools are not in this data. Found by joining SAIPE to the CCD districts: these are all the areas without a
-- district of their own (D-042).
CREATE OR REPLACE TABLE silver.saipe_area_district
COMMENT 'SAIPE areas served by a school district with another leaid (D-042). Areas not listed are served by the district with their own leaid. served_by_leaid NULL: the area''s schools are not in this data.'
AS
SELECT
  saipe_leaid,
  served_by_leaid,
  note
FROM
  VALUES
  ('5100036', '5104020', 'James City County: served by Williamsburg-James City County Public Schools, whose leaid is Williamsburg City''s SAIPE area'),
  ('5101190', '5101740', 'Emporia City: served by Greensville County Public Schools'),
  ('5101230', '5101260', 'Fairfax City: served by Fairfax County Public Schools'),
  ('5100022', CAST(NULL AS STRING), 'Dahlgren: Department of Defense schools, not in the CCD public school data'),
  ('5100023', CAST(NULL AS STRING), 'Quantico: Department of Defense schools, not in the CCD public school data')
    AS t (saipe_leaid, served_by_leaid, note);
