-- Bronze: 2020 population of each 2020 ZIP area (ZCTA) part in DC, MD, VA and their neighbors (DE, KY, NC, PA,
-- TN, WV), from the 2020 census API (DHC, scripts/pull_census.py). Decides which state a ZIP area that crosses a
-- state line belongs to (D-043).
-- The Census names some columns with spaces and parentheses (zip code tabulation area), so the table uses
-- Delta column mapping to keep the names as delivered: quote them in backticks.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.census_zcta_state_2020 TBLPROPERTIES ('delta.columnMapping.mode' = 'name');

COPY INTO bronze.census_zcta_state_2020
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/zcta_state_2020/'
)
FILEFORMAT = JSON
PATTERN = 'fips=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.census_zcta_state_2020 IS 'Raw, as delivered by the U.S. Census Bureau (2020 census DHC API, ZCTA part by state), pulled on ${pulled_on}. One row per ZCTA part per state. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
