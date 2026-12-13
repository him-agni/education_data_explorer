-- Gold: one row that says what the data covers and how fresh it is, for the app's "data as of" line.
-- The app reads only gold (least privilege), so freshness lives here rather than in ops.run_log.
-- ${pulled_on} is the date the raw files were fetched from the Urban Institute (latest fetch in the manifest),
-- filled in by scripts/run_step.py. _built_at is when this gold build ran; the leading underscore marks it as
-- a load-time column, so scripts/compare_tables.py leaves it out when proving two builds identical.
-- Not part of the Genie space: it describes the data, it is not data to ask about. source credits every source
-- in gold (v2 Phase 6): the same credits as the app's footer.

CREATE OR REPLACE TABLE gold.dataset_info (
  states STRING COMMENT 'States the data covers, comma-separated, for example District of Columbia, Maryland, Virginia',
  first_school_year INT COMMENT 'Earliest school year in the data (beginning year: 2015 means 2015-16)',
  first_school_year_label STRING COMMENT 'Earliest school year as text, for example 2015-16',
  latest_school_year INT COMMENT 'Most recent school year in the data (beginning year)',
  latest_school_year_label STRING COMMENT 'Most recent school year as text, for example 2024-25',
  source_pulled_on DATE COMMENT 'Date the raw files were fetched from the Urban Institute Education Data Portal',
  source STRING COMMENT 'Where the data comes from, for attribution',
  _built_at TIMESTAMP COMMENT 'When this gold build ran (load time, differs between identical rebuilds)'
)
COMMENT 'One row describing the coverage and freshness of the gold data. Used for the app''s "data as of" line.';

INSERT INTO gold.dataset_info
SELECT
  array_join(array_sort(collect_set(state_name)), ', '),
  MIN(school_year),
  MIN_BY(school_year_label, school_year),
  MAX(school_year),
  MAX_BY(school_year_label, school_year),
  DATE '${pulled_on}',
  concat(
    'NCES Common Core of Data (CCD), MEPS and SAIPE, via the Urban Institute Education Data Portal (ODC-By 1.0); ',
    'U.S. Census Bureau, ACS 5-year estimates and geography files; ',
    'Home values: Zillow Home Value Index (ZHVI), Zillow Research; ',
    'ZIP-to-ZCTA crosswalk: HRSA GeoCare Navigator (formerly UDS Mapper)'
  ),
  current_timestamp()
FROM gold.state_year_enrollment;
