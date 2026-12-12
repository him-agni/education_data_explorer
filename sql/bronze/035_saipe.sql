-- Bronze: SAIPE (Census Small Area Income and Poverty Estimates) for school districts, raw as delivered by the
-- Urban Institute (D-042). One row per district per year: the Census estimate of children aged 5-17 living in
-- the district's boundaries and how many of them are in poverty. year is the calendar year of the estimate.
-- Only geographic districts have SAIPE: DC has one row (DC Public Schools, covering all of DC), charters none.
-- Every source field is kept as a string (primitivesAsString). Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze (or run_sql.py sql/bronze/035_saipe.sql --set raw_root=... --set pulled_on=...)

CREATE TABLE IF NOT EXISTS bronze.saipe;

COPY INTO bronze.saipe
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/saipe/districts/'
)
FILEFORMAT = JSON
PATTERN = '*/*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.saipe IS 'Raw, as delivered by Urban Institute (Education Data Portal, Census SAIPE school-district estimates), pulled on ${pulled_on}. One row per school district (leaid) per year as returned by the API. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
