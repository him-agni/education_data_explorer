-- Bronze: each school's 2020 census geography (tract, block group, county) from the Urban Institute's
-- schools/nhgis/census-2020 endpoint, raw as delivered (D-043). One row per school per year, 2020 to 2023: the late
-- period's ACS (2020-2024) uses 2020 tracts. Urban has no 2024 yet; those schools are placed by coordinates in silver.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ... (Urban) (D-043)

CREATE TABLE IF NOT EXISTS bronze.nhgis_census_2020;

COPY INTO bronze.nhgis_census_2020
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/nhgis/census-2020/'
)
FILEFORMAT = JSON
PATTERN = '*/*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.nhgis_census_2020 IS 'Raw, as delivered by Urban Institute (Education Data Portal, NHGIS school geography on 2020 census boundaries), pulled on ${pulled_on}. One row per school (ncessch) per year, 2020-2023. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
