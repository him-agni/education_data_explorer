-- Bronze: each school's 2010 census geography (tract, block group, county) from the Urban Institute's
-- schools/nhgis/census-2010 endpoint, raw as delivered (D-043). One row per school per year, 2015 to 2019 only:
-- the early period's ACS (2015-2019) uses 2010 tracts. tract is an integer there (3600 means tract 003600).
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ... (Urban) (D-043)

CREATE TABLE IF NOT EXISTS bronze.nhgis_census_2010;

COPY INTO bronze.nhgis_census_2010
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/nhgis/census-2010/'
)
FILEFORMAT = JSON
PATTERN = '*/*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.nhgis_census_2010 IS 'Raw, as delivered by Urban Institute (Education Data Portal, NHGIS school geography on 2010 census boundaries), pulled on ${pulled_on}. One row per school (ncessch) per year, 2015-2019. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
