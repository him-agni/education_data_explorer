-- Bronze: the 2020 census tract of each school new in 2024-25, which Urban has no tract for, placed from the
-- school's coordinates by the Census geocoder (scripts/pull_geocode.py, D-043). One row per school.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.census_school_tracts_2024;

COPY INTO bronze.census_school_tracts_2024
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/school_tracts_2024/'
)
FILEFORMAT = JSON
PATTERN = 'part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.census_school_tracts_2024 IS 'Raw, as delivered by the U.S. Census Bureau geocoder (2020 tracts, Census2020_Current), pulled on ${pulled_on}. One row per school new in 2024-25 that Urban has no tract for. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
