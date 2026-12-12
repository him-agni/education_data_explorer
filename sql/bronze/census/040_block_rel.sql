-- Bronze: the Census 2010-to-2020 block relationship files for DC, MD and VA: one row per overlap of a 2010
-- block and a 2020 block, with the land and water area of the overlap (scripts/pull_census.py). Files are by
-- 2020 state, so they also hold slivers of neighboring states' 2010 blocks at the border (D-043).
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.census_block_rel;

COPY INTO bronze.census_block_rel
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/block_rel/'
)
FILEFORMAT = JSON
PATTERN = 'fips=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.census_block_rel IS 'Raw, as delivered by the U.S. Census Bureau (2010-to-2020 tabulation block relationship files), pulled on ${pulled_on}. One row per 2010 block / 2020 block overlap. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
