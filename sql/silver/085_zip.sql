-- Silver: postal ZIP codes for the neighborhood layer (D-043).
--   silver.zip_zcta     one row per postal ZIP code in the US: the ZIP area (ZCTA) it belongs to (HRSA crosswalk).
--   silver.zillow_zip   one row per ZIP code Zillow covers: the Zillow Home Value Index averaged over each period.
-- Schools and Zillow use postal ZIP codes; the Census publishes ZIP areas. A PO-box ZIP or a large mailer has no
-- ZIP area of its own, and HRSA assigns it the one it sits in (join_type 'Spatial join to ZCTA').
-- Zillow: the typical home value (ZHVI, all homes, middle third of values, smoothed, seasonally adjusted), monthly,
-- in dollars of each month (nominal, not adjusted for prices). Each period's average uses the months of that period
-- that have a value. The 12-of-60-months rule (agreed with Himani 2026-12-11):
--   complete   all 60 months have a value                 average shown
--   partial    12 to 59 months have a value               average shown, flagged
--   too_few    1 to 11 months have a value                no average
--   none       no month has a value                       no average
-- Zillow names each month column by its last day (2015-01-31). The month columns are read generically, so a newer
-- download with more months needs no change here.
-- Requires: sql/silver/005_quarantine.sql.

CREATE OR REPLACE VIEW silver.v_zip_zcta_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.ZIP_CODE) RLIKE '^[0-9]{1,5}$' THEN lpad(trim(b.ZIP_CODE), 5, '0') ELSE NULLIF(trim(b.ZIP_CODE), '') END AS zip,
    CASE WHEN trim(b.ZCTA) RLIKE '^[0-9]{1,5}$' THEN lpad(trim(b.ZCTA), 5, '0') ELSE NULLIF(trim(b.ZCTA), '') END AS zcta,
    NULLIF(trim(b.STATE), '') AS state,
    NULLIF(trim(b.PO_NAME), '') AS po_name,
    NULLIF(trim(b.ZIP_TYPE), '') AS zip_type,
    NULLIF(trim(b.ZIP_JOIN_TYPE), '') AS join_type,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.hrsa_zip_zcta AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN zip IS NULL THEN 'missing_key'
      WHEN NOT (zip RLIKE '^[0-9]{5}$') OR NOT (coalesce(zcta, '00000') RLIKE '^[0-9]{5}$') THEN 'bad_id_format'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY zip
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.zip_zcta
COMMENT 'Postal ZIP code to ZIP area (ZCTA), one row per ZIP code in the US (HRSA GeoCare Navigator ZIP-to-ZCTA crosswalk, 2025). zcta NULL: no ZIP area (territories). join_type says whether the ZIP has its own ZIP area or was assigned one by location (D-043).'
AS
SELECT
  c.zip,
  c.zcta,
  c.state,
  c.po_name,
  c.zip_type,
  c.join_type,
  c._source_file,
  c._ingested_at
FROM silver.v_zip_zcta_checked AS c
WHERE c.final_reason IS NULL;

INSERT INTO silver.quarantine
SELECT
  'bronze.hrsa_zip_zcta',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_zip_zcta_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_zillow_zip_checked AS
WITH typed AS (
  SELECT
    CASE WHEN trim(b.RegionName) RLIKE '^[0-9]{1,5}$' THEN lpad(trim(b.RegionName), 5, '0') ELSE NULLIF(trim(b.RegionName), '') END AS zip,
    NULLIF(trim(b.RegionType), '') AS region_type,
    try_cast(b.RegionID AS BIGINT) AS region_id,
    try_cast(b.SizeRank AS INT) AS size_rank,
    NULLIF(trim(b.State), '') AS state,
    NULLIF(trim(b.City), '') AS city,
    NULLIF(trim(b.Metro), '') AS metro,
    NULLIF(trim(b.CountyName), '') AS county_name,
    -- every month column, by name; empty months are left out of the JSON
    map_filter(
      from_json(to_json(struct(b.*)), 'map<string,string>'),
      (k, v) -> k RLIKE '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
    ) AS months,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.RegionID, b.RegionName, b.RegionType, b.State, b._source_file)) AS row_json
  FROM bronze.zillow_zhvi AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN zip IS NULL THEN 'missing_key'
      WHEN NOT (zip RLIKE '^[0-9]{5}$') OR coalesce(region_type, '') <> 'zip' THEN 'bad_id_format'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY zip
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;

CREATE OR REPLACE TABLE silver.zillow_zip
COMMENT 'Zillow Home Value Index (ZHVI, typical home value, all homes) by postal ZIP code, one row per ZIP Zillow covers in the US: the average of the monthly values in each period (2015-2019, 2020-2024), in dollars of the time (nominal), with how many of the 60 months had a value and a status (complete, partial: 12-59 months, too_few: under 12, no average; none). Credit: Zillow Research (D-043).'
AS
WITH periods AS (
  SELECT
    c.*,
    map_filter(c.months, (k, v) -> k BETWEEN '2015-01-01' AND '2019-12-31' AND try_cast(v AS DOUBLE) > 0) AS early,
    map_filter(c.months, (k, v) -> k BETWEEN '2020-01-01' AND '2024-12-31' AND try_cast(v AS DOUBLE) > 0) AS late,
    map_filter(c.months, (k, v) -> try_cast(v AS DOUBLE) > 0) AS valid,
    size(map_filter(c.months, (k, v) -> NOT (try_cast(v AS DOUBLE) > 0))) AS unreadable_values
  FROM silver.v_zillow_zip_checked AS c
  WHERE c.final_reason IS NULL
),

summed AS (
  SELECT
    *,
    size(early) AS early_months,
    aggregate(map_values(early), 0D, (total, v) -> total + CAST(v AS DOUBLE)) AS early_total,
    size(late) AS late_months,
    aggregate(map_values(late), 0D, (total, v) -> total + CAST(v AS DOUBLE)) AS late_total,
    array_max(map_keys(valid)) AS latest_month
  FROM periods
)

SELECT
  zip,
  state,
  city,
  metro,
  county_name,
  region_id,
  size_rank,
  CASE WHEN early_months >= 12 THEN round(early_total / early_months) END AS zhvi_2015_2019,
  early_months AS zhvi_2015_2019_months,
  CASE
    WHEN early_months = 60 THEN 'complete'
    WHEN early_months >= 12 THEN 'partial'
    WHEN early_months > 0 THEN 'too_few'
    ELSE 'none'
  END AS zhvi_2015_2019_status,
  CASE WHEN late_months >= 12 THEN round(late_total / late_months) END AS zhvi_2020_2024,
  late_months AS zhvi_2020_2024_months,
  CASE
    WHEN late_months = 60 THEN 'complete'
    WHEN late_months >= 12 THEN 'partial'
    WHEN late_months > 0 THEN 'too_few'
    ELSE 'none'
  END AS zhvi_2020_2024_status,
  CAST(latest_month AS DATE) AS latest_month,
  round(try_cast(valid[latest_month] AS DOUBLE)) AS latest_zhvi,
  unreadable_values,
  _source_file,
  _ingested_at
FROM summed;

INSERT INTO silver.quarantine
SELECT
  'bronze.zillow_zhvi',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_zillow_zip_checked
WHERE final_reason IS NOT NULL;
