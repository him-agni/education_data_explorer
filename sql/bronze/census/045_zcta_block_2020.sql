-- Bronze: the 2020 ZIP area (ZCTA) of every 2020 block in DC, MD and VA, from the Census 2020 ZCTA-to-block
-- relationship file. The national file is 1 GB; scripts/pull_census.py keeps the rows of DC, MD and VA blocks.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.census_zcta_block_2020;

COPY INTO bronze.census_zcta_block_2020
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/zcta_block_2020/'
)
FILEFORMAT = JSON
PATTERN = 'fips=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.census_zcta_block_2020 IS 'Raw, as delivered by the U.S. Census Bureau (2020 ZCTA to 2020 block relationship file, DC/MD/VA blocks only), pulled on ${pulled_on}. One row per 2020 block. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
