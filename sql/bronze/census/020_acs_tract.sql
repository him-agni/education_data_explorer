-- Bronze: ACS 5-year poverty (table B17001) by census tract in DC, MD and VA, with margins of error, for
-- 2015-2019 (2010 tracts) and 2020-2024 (2020 tracts) (scripts/pull_census.py). One row per tract per period;
-- the period is in _source_file. Replaces EDGE school neighborhood poverty (D-040).
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,census (D-043)

CREATE TABLE IF NOT EXISTS bronze.acs_tract;

COPY INTO bronze.acs_tract
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/acs_tract/'
)
FILEFORMAT = JSON
PATTERN = 'period=*/fips=*/part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.acs_tract IS 'Raw, as delivered by the U.S. Census Bureau (ACS 5-year API, poverty by tract), pulled on ${pulled_on}. One row per tract per period (in _source_file). All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
