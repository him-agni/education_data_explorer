-- Bronze: MEPS (Model Estimates of Poverty in Schools), raw as delivered by the Urban Institute (D-042).
-- One row per school per year: the modelled share of students in poverty, with its standard error. MEPS is an
-- Urban Institute estimate, not a count reported by schools. Urban has it for 2009-2022 (2022 = 2022-23).
-- Every source field is kept as a string (primitivesAsString). Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze (or run_sql.py sql/bronze/030_meps.sql --set raw_root=... --set pulled_on=...)

CREATE TABLE IF NOT EXISTS bronze.meps;

COPY INTO bronze.meps
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/meps/schools/'
)
FILEFORMAT = JSON
PATTERN = '*/*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.meps IS 'Raw, as delivered by Urban Institute (Education Data Portal, Model Estimates of Poverty in Schools), pulled on ${pulled_on}. One row per school (ncessch) per year as returned by the API. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
