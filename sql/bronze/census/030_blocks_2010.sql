-- Bronze: every 2010 census block in DC, MD and VA with its population and its 2010 ZIP area (ZCTA5), from the
-- 2010 census API (scripts/pull_census.py). One side of the 2010-to-2020 ZIP area conversion (D-043).
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.census_blocks_2010;

COPY INTO bronze.census_blocks_2010
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/blocks_2010/'
)
FILEFORMAT = JSON
PATTERN = 'fips=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.census_blocks_2010 IS 'Raw, as delivered by the U.S. Census Bureau (2010 census SF1 API, by block), pulled on ${pulled_on}. One row per 2010 block. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
