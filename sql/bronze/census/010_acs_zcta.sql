-- Bronze: ACS 5-year estimates by ZIP Code Tabulation Area (ZCTA) for every ZCTA in the US, with margins of
-- error, for 2015-2019 (2010 ZCTAs) and 2020-2024 (2020 ZCTAs): income, poverty, rent, home value, owners and
-- renters, race and Hispanic origin (scripts/pull_census.py). One row per ZCTA per period; the period is in
-- _source_file (period=2015-2019 or period=2020-2024).
-- The Census names some columns with spaces and parentheses (zip code tabulation area), so the table uses
-- Delta column mapping to keep the names as delivered: quote them in backticks.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.acs_zcta TBLPROPERTIES ('delta.columnMapping.mode' = 'name');

COPY INTO bronze.acs_zcta
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/acs_zcta/'
)
FILEFORMAT = JSON
PATTERN = 'period=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.acs_zcta IS 'Raw, as delivered by the U.S. Census Bureau (ACS 5-year API, by ZIP Code Tabulation Area), pulled on ${pulled_on}. One row per ZCTA per period (in _source_file). Estimates (E) and margins of error (M) as strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
