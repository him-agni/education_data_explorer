-- Silver: the census tract each school sits in, for the school neighborhood poverty measure (D-043).
--   silver.school_tract_2010   one row per school per year, 2015-2019: the 2010 tract (Urban, nhgis/census-2010).
--                              ACS 2015-2019 uses 2010 tracts.
--   silver.school_tract_2020   one row per school per year, 2020-2023: the 2020 tract (Urban, nhgis/census-2020).
--                              ACS 2020-2024 uses 2020 tracts.
--   silver.school_tract_2024   one row per school new in 2024-25: the 2020 tract the Census geocoder placed it in
--                              (scripts/pull_geocode.py), because Urban's tracts end with 2023-24.
-- The tract comes from Urban's geocoded block group (geoid_block, 12 digits: state, county, tract, block group).
-- Urban's county_code is the county the school reports, which differs from the geocoded one for a few schools, so
-- it is not used. A school can sit in another state's tract (a DC school in Laurel, MD), so the tract's state is
-- not checked against the school's.
-- Bedford city (51515) became part of Bedford County (51019) in 2013 and ACS 2015-2019 names its tracts under 51019,
-- so tract_geoid uses 51019 for them; block_group_geoid keeps Urban's code.
-- Cleaning: trim and zero-pad ncessch to 12 digits and leaid to 7, keep the latest-ingested row per key. Rejected
-- rows go to silver.quarantine.
-- Requires: sql/silver/005_quarantine.sql.

CREATE OR REPLACE VIEW silver.v_school_tract_2010_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.ncessch) RLIKE '^[0-9]{1,12}$' THEN lpad(trim(b.ncessch), 12, '0') ELSE NULLIF(trim(b.ncessch), '') END AS ncessch,
    CASE WHEN trim(b.leaid) RLIKE '^[0-9]{1,7}$' THEN lpad(trim(b.leaid), 7, '0') ELSE NULLIF(trim(b.leaid), '') END AS leaid,
    try_cast(b.year AS INT) AS year,
    try_cast(b.fips AS INT) AS state_fips,
    trim(b.geoid_block) AS block_group_geoid,
    try_cast(b.geo_latitude AS DOUBLE) AS latitude,
    try_cast(b.geo_longitude AS DOUBLE) AS longitude,
    b.ncessch AS ncessch_raw,
    b.leaid AS leaid_raw,
    b.year AS year_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.nhgis_census_2010 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN ncessch IS NULL OR year IS NULL THEN 'missing_key'
      WHEN year NOT BETWEEN 2000 AND 2100 THEN 'bad_year'
      WHEN NOT (ncessch RLIKE '^[0-9]{12}$') OR NOT (coalesce(block_group_geoid, '') RLIKE '^[0-9]{12}$') THEN 'bad_id_format'
      WHEN state_fips IS NULL OR substr(ncessch, 1, 2) <> lpad(CAST(state_fips AS STRING), 2, '0') THEN 'state_mismatch'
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

CREATE OR REPLACE TABLE silver.school_tract_2010
COMMENT 'The 2010 census tract of each school per year, 2015-2019 (Urban Institute, NHGIS geocoding). tract_geoid is 11 digits (state, county, tract) and matches ACS 2015-2019 tract names (Bedford city tracts use Bedford County, 51019) (D-043).'
AS
SELECT
  c.ncessch,
  c.year,
  c.state_fips,
  c.leaid,
  CASE
    WHEN substr(c.block_group_geoid, 1, 5) = '51515' THEN concat('51019', substr(c.block_group_geoid, 6, 6))
    ELSE substr(c.block_group_geoid, 1, 11)
  END AS tract_geoid,
  c.block_group_geoid,
  c.latitude,
  c.longitude,
  c._source_file,
  c._ingested_at
FROM silver.v_school_tract_2010_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.nhgis_census_2010',
  _source_file,
  final_reason,
  ncessch_raw,
  leaid_raw,
  year_raw,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_school_tract_2010_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_school_tract_2020_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.ncessch) RLIKE '^[0-9]{1,12}$' THEN lpad(trim(b.ncessch), 12, '0') ELSE NULLIF(trim(b.ncessch), '') END AS ncessch,
    CASE WHEN trim(b.leaid) RLIKE '^[0-9]{1,7}$' THEN lpad(trim(b.leaid), 7, '0') ELSE NULLIF(trim(b.leaid), '') END AS leaid,
    try_cast(b.year AS INT) AS year,
    try_cast(b.fips AS INT) AS state_fips,
    trim(b.geoid_block) AS block_group_geoid,
    try_cast(b.geo_latitude AS DOUBLE) AS latitude,
    try_cast(b.geo_longitude AS DOUBLE) AS longitude,
    b.ncessch AS ncessch_raw,
    b.leaid AS leaid_raw,
    b.year AS year_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.nhgis_census_2020 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN ncessch IS NULL OR year IS NULL THEN 'missing_key'
      WHEN year NOT BETWEEN 2000 AND 2100 THEN 'bad_year'
      WHEN NOT (ncessch RLIKE '^[0-9]{12}$') OR NOT (coalesce(block_group_geoid, '') RLIKE '^[0-9]{12}$') THEN 'bad_id_format'
      WHEN state_fips IS NULL OR substr(ncessch, 1, 2) <> lpad(CAST(state_fips AS STRING), 2, '0') THEN 'state_mismatch'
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

CREATE OR REPLACE TABLE silver.school_tract_2020
COMMENT 'The 2020 census tract of each school per year, 2020-2023 (Urban Institute, NHGIS geocoding). tract_geoid is 11 digits (state, county, tract), as ACS 2020-2024 names tracts (D-043).'
AS
SELECT
  c.ncessch,
  c.year,
  c.state_fips,
  c.leaid,
  substr(c.block_group_geoid, 1, 11) AS tract_geoid,
  c.block_group_geoid,
  c.latitude,
  c.longitude,
  c._source_file,
  c._ingested_at
FROM silver.v_school_tract_2020_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.nhgis_census_2020',
  _source_file,
  final_reason,
  ncessch_raw,
  leaid_raw,
  year_raw,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_school_tract_2020_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_school_tract_2024_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.ncessch) RLIKE '^[0-9]{1,12}$' THEN lpad(trim(b.ncessch), 12, '0') ELSE NULLIF(trim(b.ncessch), '') END AS ncessch,
    CASE WHEN trim(b.leaid) RLIKE '^[0-9]{1,7}$' THEN lpad(trim(b.leaid), 7, '0') ELSE NULLIF(trim(b.leaid), '') END AS leaid,
    try_cast(b.year AS INT) AS year,
    NULLIF(trim(b.GEOID), '') AS tract_geoid,
    try_cast(b.latitude AS DOUBLE) AS latitude,
    try_cast(b.longitude AS DOUBLE) AS longitude,
    b.ncessch AS ncessch_raw,
    b.leaid AS leaid_raw,
    b.year AS year_raw,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_school_tracts_2024 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN ncessch IS NULL OR year IS NULL THEN 'missing_key'
      WHEN year NOT BETWEEN 2000 AND 2100 THEN 'bad_year'
      WHEN NOT (ncessch RLIKE '^[0-9]{12}$') OR NOT (coalesce(tract_geoid, '00000000000') RLIKE '^[0-9]{11}$') THEN 'bad_id_format'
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

CREATE OR REPLACE TABLE silver.school_tract_2024
COMMENT 'The 2020 census tract of each school new in 2024-25, which Urban has no tract for, placed from its CCD coordinates by the Census geocoder (Census2020_Current). tract_geoid NULL: the geocoder found no tract (D-043).'
AS
SELECT
  c.ncessch,
  c.year,
  CAST(substr(c.ncessch, 1, 2) AS INT) AS state_fips,
  c.leaid,
  c.tract_geoid,
  c.latitude,
  c.longitude,
  c._source_file,
  c._ingested_at
FROM silver.v_school_tract_2024_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.census_school_tracts_2024',
  _source_file,
  final_reason,
  ncessch_raw,
  leaid_raw,
  year_raw,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_school_tract_2024_checked
WHERE final_reason IS NOT NULL;
