-- Bronze: HRSA's ZIP code to ZIP area (ZCTA) crosswalk for the whole US, the first sheet of the spreadsheet as
-- delivered (scripts/pull_hrsa.py). PO-box ZIPs and large mailers are assigned to a ZIP area by location.
-- Every source field is kept as a string. Nothing is cleaned, renamed or filtered.
-- Lineage: _source_file (the file each row came from) and _ingested_at (load time).
-- Append only. COPY INTO remembers which files it has loaded, so re-running adds zero rows.
-- Run: python scripts/run_step.py --step bronze --sources ...,hrsa (D-043)

CREATE TABLE IF NOT EXISTS bronze.hrsa_zip_zcta;

COPY INTO bronze.hrsa_zip_zcta
FROM (
  SELECT
    *,
    _metadata.file_path AS _source_file,
    current_timestamp() AS _ingested_at
  FROM '${raw_root}/zip_zcta/'
)
FILEFORMAT = JSON
PATTERN = 'part.jsonl'
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');

COMMENT ON TABLE bronze.hrsa_zip_zcta IS 'Raw, as delivered by HRSA (GeoCare Navigator ZIP Code to ZCTA crosswalk 2025), pulled on ${pulled_on}. One row per ZIP code. All source fields are strings. Not cleaned. Lineage columns: _source_file, _ingested_at.';
