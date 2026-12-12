-- Bronze: Zillow Home Value Index (ZHVI, all homes, smoothed, seasonally adjusted) by ZIP code, monthly, as
-- downloaded by hand from Zillow Research (D-040; recorded with scripts/register_download.py). One row per
-- ZIP code; one column per month (named by the month's last day, YYYY-MM-DD), in nominal dollars. A new download
-- adds columns for new months (mergeSchema). Credit: Zillow Home Value Index (ZHVI), Zillow Research.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,zillow (D-043)

CREATE TABLE IF NOT EXISTS bronze.zillow_zhvi;

COPY INTO bronze.zillow_zhvi
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/'
)
FILEFORMAT = CSV
PATTERN = 'Zip_zhvi_*_month.csv'
FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'false', 'mergeSchema' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.zillow_zhvi IS 'Raw, as delivered by Zillow Research (ZHVI by ZIP code, monthly), downloaded by hand on ${pulled_on}. One row per ZIP code, one column per month. All fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
