-- Silver: census blocks, and the two tables built from them for the neighborhood layer (D-043).
--   silver.census_block_2010       one row per 2010 block in DC, MD and VA: its 2010 ZIP area and 2010 population.
--   silver.census_block_2020       one row per 2020 block in DC, MD and VA: its 2020 population.
--   silver.census_block_zcta_2020  one row per 2020 block in DC, MD and VA: its 2020 ZIP area and land area.
--   silver.census_block_rel        one row per overlap of a 2010 block and a 2020 block (2020 blocks in DC, MD and
--                                  VA), with the overlap's land and water area in square meters.
--   silver.zcta_state_2010/2020    one row per ZIP area and state: the residents of the ZIP area's part in that
--                                  state (DC, MD, VA and their neighbors DE, KY, NC, PA, TN, WV).
-- Built from those:
--   silver.zcta_crosswalk_2010_2020  how the residents of each 2010 ZIP area are spread over the 2020 ZIP areas.
--   silver.zcta_2020_geography       each 2020 ZIP area that touches DC, MD or VA: the state and the county where
--                                    most of its residents live, and how much its boundary changed in 2020.
-- The conversion (option a, agreed with Himani 2026-12-11): each 2020 block's 2020 population is split over the
-- 2010 blocks it overlaps by land area (water area when it has no land, equal parts when it has neither). Each
-- piece belongs to the 2010 ZIP area of its 2010 block and the 2020 ZIP area of its 2020 block. Summing the
-- pieces gives the residents shared by each pair of ZIP areas. share_of_2010 spreads a 2010 ZIP area's counts over
-- 2020 ZIP areas; share_of_2020 weights 2010 ZIP areas' medians and rates into a 2020 ZIP area.
-- Limits: only blocks in DC, MD and VA are used, so a ZIP area that crosses into a neighbor state is converted
-- from its DC, MD and VA part. Pieces of 2010 blocks in neighbor states (8 residents) and of 2020 blocks with no
-- ZIP area (7 residents) are left out.
-- Requires: sql/silver/005_quarantine.sql.

CREATE OR REPLACE VIEW silver.v_census_block_2010_checked AS
WITH typed AS (
  SELECT
    concat(trim(b.state), trim(b.county), trim(b.tract), trim(b.block)) AS block_geoid,
    NULLIF(trim(b.ZCTA5), '') AS zcta_2010,
    try_cast(b.P001001 AS BIGINT) AS population_2010,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_blocks_2010 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN block_geoid IS NULL OR NOT (block_geoid RLIKE '^[0-9]{15}$') THEN 'missing_key'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY block_geoid
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.census_block_2010
COMMENT '2010 census blocks in DC, MD and VA (2010 Census SF1): block_geoid (15 digits), the 2010 ZIP area the block is in (NULL when none) and its 2010 population (D-043).'
AS
SELECT
  c.block_geoid,
  CAST(substr(c.block_geoid, 1, 2) AS INT) AS state_fips,
  c.zcta_2010,
  c.population_2010,
  c._source_file,
  c._ingested_at
FROM silver.v_census_block_2010_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_blocks_2010',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_census_block_2010_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_census_block_2020_checked AS
WITH typed AS (
  SELECT
    concat(trim(b.state), trim(b.county), trim(b.tract), trim(b.block)) AS block_geoid,
    try_cast(b.P1_001N AS BIGINT) AS population_2020,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_blocks_2020 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN block_geoid IS NULL OR NOT (block_geoid RLIKE '^[0-9]{15}$') THEN 'missing_key'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY block_geoid
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.census_block_2020
COMMENT '2020 census blocks in DC, MD and VA (2020 Census redistricting data): block_geoid (15 digits) and its 2020 population (D-043).'
AS
SELECT
  c.block_geoid,
  CAST(substr(c.block_geoid, 1, 2) AS INT) AS state_fips,
  c.population_2020,
  c._source_file,
  c._ingested_at
FROM silver.v_census_block_2020_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_blocks_2020',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_census_block_2020_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_census_block_zcta_2020_checked AS
WITH typed AS (
  SELECT
    trim(b.GEOID_TABBLOCK_20) AS block_geoid,
    NULLIF(trim(b.GEOID_ZCTA5_20), '') AS zcta_2020,
    try_cast(b.AREALAND_PART AS BIGINT) AS land_area,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_zcta_block_2020 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN block_geoid IS NULL OR NOT (block_geoid RLIKE '^[0-9]{15}$') THEN 'missing_key'
      WHEN NOT (coalesce(zcta_2020, '00000') RLIKE '^[0-9]{5}$') THEN 'bad_id_format'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY block_geoid
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.census_block_zcta_2020
COMMENT '2020 census blocks in DC, MD and VA with the 2020 ZIP area each is in (Census 2020 ZCTA-to-block relationship file): block_geoid (15 digits), zcta_2020 (NULL when none) and land area in square meters (D-043).'
AS
SELECT
  c.block_geoid,
  CAST(substr(c.block_geoid, 1, 2) AS INT) AS state_fips,
  c.zcta_2020,
  c.land_area,
  c._source_file,
  c._ingested_at
FROM silver.v_census_block_zcta_2020_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_zcta_block_2020',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_census_block_zcta_2020_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_census_block_rel_checked AS
WITH typed AS (
  SELECT
    concat(trim(b.STATE_2010), trim(b.COUNTY_2010), trim(b.TRACT_2010), trim(b.BLK_2010)) AS block_2010,
    concat(trim(b.STATE_2020), trim(b.COUNTY_2020), trim(b.TRACT_2020), trim(b.BLK_2020)) AS block_2020,
    try_cast(b.AREALAND_INT AS BIGINT) AS land_area,
    try_cast(b.AREAWATER_INT AS BIGINT) AS water_area,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_block_rel AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN block_2010 IS NULL OR NOT (block_2010 RLIKE '^[0-9]{15}$') OR block_2020 IS NULL OR NOT (block_2020 RLIKE '^[0-9]{15}$') THEN 'missing_key'
      WHEN land_area IS NULL OR water_area IS NULL OR land_area < 0 OR water_area < 0 THEN 'out_of_range'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY block_2010, block_2020
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.census_block_rel
COMMENT 'Overlaps of 2010 and 2020 census blocks (Census 2010-to-2020 block relationship files, 2020 blocks in DC, MD and VA): one row per overlap, with its land and water area in square meters. A 2010 block in a neighbor state can overlap a DC, MD or VA 2020 block (D-043).'
AS
SELECT
  c.block_2010,
  c.block_2020,
  c.land_area,
  c.water_area,
  c._source_file,
  c._ingested_at
FROM silver.v_census_block_rel_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_block_rel',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_census_block_rel_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_zcta_state_2010_checked AS
WITH typed AS (
  SELECT
    trim(b.`zip code tabulation area (or part)`) AS zcta,
    try_cast(b.state AS INT) AS state_fips,
    try_cast(b.P001001 AS BIGINT) AS population,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_zcta_state_2010 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN zcta IS NULL OR state_fips IS NULL THEN 'missing_key'
      WHEN NOT (zcta RLIKE '^[0-9]{5}$') THEN 'bad_id_format'
      WHEN population IS NULL OR population < 0 THEN 'out_of_range'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY zcta, state_fips
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.zcta_state_2010
COMMENT 'Residents of each 2010 ZIP area''s part in each state (2010 Census), every state: one row per ZIP area and state (D-043).'
AS
SELECT
  c.zcta,
  c.state_fips,
  c.population,
  c._source_file,
  c._ingested_at
FROM silver.v_zcta_state_2010_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_zcta_state_2010',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_zcta_state_2010_checked
WHERE final_reason IS NOT NULL;

CREATE OR REPLACE VIEW silver.v_zcta_state_2020_checked AS
WITH typed AS (
  SELECT
    trim(b.`zip code tabulation area (or part)`) AS zcta,
    try_cast(b.state AS INT) AS state_fips,
    try_cast(b.P1_001N AS BIGINT) AS population,
    b._source_file,
    b._ingested_at,
    to_json(struct(b.*)) AS row_json
  FROM bronze.census_zcta_state_2020 AS b
),

flagged AS (
  SELECT
    *,
    CASE
      WHEN zcta IS NULL OR state_fips IS NULL THEN 'missing_key'
      WHEN NOT (zcta RLIKE '^[0-9]{5}$') THEN 'bad_id_format'
      WHEN population IS NULL OR population < 0 THEN 'out_of_range'
    END AS reason
  FROM typed
),

ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY zcta, state_fips
      ORDER BY (reason IS NOT NULL), _ingested_at DESC, _source_file DESC
    ) AS rn
  FROM flagged
)

SELECT
  *,
  COALESCE(reason, CASE WHEN rn > 1 THEN 'duplicate_loser' END) AS final_reason
FROM ranked;


CREATE OR REPLACE TABLE silver.zcta_state_2020
COMMENT 'Residents of each 2020 ZIP area''s part in each state (2020 Census), DC, MD, VA, DE, KY, NC, PA, TN and WV: one row per ZIP area and state (D-043).'
AS
SELECT
  c.zcta,
  c.state_fips,
  c.population,
  c._source_file,
  c._ingested_at
FROM silver.v_zcta_state_2020_checked AS c
WHERE c.final_reason IS NULL;


INSERT INTO silver.quarantine
SELECT
  'bronze.census_zcta_state_2020',
  _source_file,
  final_reason,
  NULL,
  NULL,
  NULL,
  NULL,
  NULL,
  row_json,
  current_timestamp()
FROM silver.v_zcta_state_2020_checked
WHERE final_reason IS NOT NULL;


CREATE OR REPLACE TABLE silver.zcta_crosswalk_2010_2020
COMMENT 'How the residents of each 2010 ZIP area (ZCTA) are spread over 2020 ZIP areas, from census blocks weighted by 2020 population (DC, MD and VA blocks). share_of_2010: the part of the 2010 ZIP area''s residents in the 2020 one, for converting counts. share_of_2020: the part of the 2020 ZIP area''s residents from the 2010 one, for weighting medians and rates. Shares fall back to land area where there are no residents (D-043).'
AS
WITH rel AS (
  SELECT
    r.block_2010,
    r.block_2020,
    r.land_area,
    r.water_area,
    SUM(r.land_area) OVER (PARTITION BY r.block_2020) AS block_land,
    SUM(r.land_area + r.water_area) OVER (PARTITION BY r.block_2020) AS block_area,
    COUNT(*) OVER (PARTITION BY r.block_2020) AS block_pieces
  FROM silver.census_block_rel AS r
),

pieces AS (
  SELECT
    b10.zcta_2010,
    z20.zcta_2020,
    rel.land_area,
    coalesce(b20.population_2020, 0) * CASE
      WHEN rel.block_land > 0 THEN rel.land_area / rel.block_land
      WHEN rel.block_area > 0 THEN (rel.land_area + rel.water_area) / rel.block_area
      ELSE 1.0 / rel.block_pieces
    END AS population_2020
  FROM rel
  LEFT JOIN silver.census_block_2010 AS b10 ON b10.block_geoid = rel.block_2010
  LEFT JOIN silver.census_block_2020 AS b20 ON b20.block_geoid = rel.block_2020
  LEFT JOIN silver.census_block_zcta_2020 AS z20 ON z20.block_geoid = rel.block_2020
),

pairs AS (
  SELECT
    zcta_2010,
    zcta_2020,
    SUM(population_2020) AS population_2020,
    SUM(land_area) AS land_area
  FROM pieces
  WHERE zcta_2010 IS NOT NULL AND zcta_2020 IS NOT NULL
  GROUP BY zcta_2010, zcta_2020
  HAVING SUM(population_2020) > 0 OR SUM(land_area) > 0
),

totals AS (
  SELECT
    *,
    SUM(population_2020) OVER (PARTITION BY zcta_2010) AS people_2010,
    SUM(land_area) OVER (PARTITION BY zcta_2010) AS land_2010,
    COUNT(*) OVER (PARTITION BY zcta_2010) AS pairs_2010,
    SUM(population_2020) OVER (PARTITION BY zcta_2020) AS people_2020,
    SUM(land_area) OVER (PARTITION BY zcta_2020) AS land_2020,
    COUNT(*) OVER (PARTITION BY zcta_2020) AS pairs_2020
  FROM pairs
)

SELECT
  zcta_2010,
  zcta_2020,
  round(population_2020, 3) AS population_2020,
  land_area,
  CASE
    WHEN people_2010 > 0 THEN population_2020 / people_2010
    WHEN land_2010 > 0 THEN land_area / land_2010
    ELSE 1.0 / pairs_2010
  END AS share_of_2010,
  CASE
    WHEN people_2020 > 0 THEN population_2020 / people_2020
    WHEN land_2020 > 0 THEN land_area / land_2020
    ELSE 1.0 / pairs_2020
  END AS share_of_2020
FROM totals;

CREATE OR REPLACE TABLE silver.zcta_2020_geography
COMMENT 'Each 2020 ZIP area (ZCTA) with a block in DC, MD or VA: the state where most of its residents live (from all its state parts, neighbors included) and, within DC, MD and VA, the county where most live (2020 Census). in_study: the state is DC, MD or VA. same_code_share: the part of its residents who were in the 2010 ZIP area with the same code; boundary_changed when that is under 95% (D-043).'
AS
WITH zctas AS (
  SELECT
    z.zcta_2020 AS zcta,
    SUM(coalesce(b.population_2020, 0)) AS population_in_study,
    SUM(z.land_area) AS land_in_study
  FROM silver.census_block_zcta_2020 AS z
  LEFT JOIN silver.census_block_2020 AS b ON b.block_geoid = z.block_geoid
  WHERE z.zcta_2020 IS NOT NULL
  GROUP BY z.zcta_2020
),

state_land AS (
  SELECT z.zcta_2020 AS zcta, z.state_fips, SUM(z.land_area) AS land_area
  FROM silver.census_block_zcta_2020 AS z
  WHERE z.zcta_2020 IS NOT NULL
  GROUP BY z.zcta_2020, z.state_fips
),

states AS (
  SELECT
    s.zcta,
    s.state_fips,
    s.population,
    SUM(s.population) OVER (PARTITION BY s.zcta) AS population_2020,
    COUNT(*) OVER (PARTITION BY s.zcta) AS state_count,
    ROW_NUMBER() OVER (
      PARTITION BY s.zcta ORDER BY s.population DESC, coalesce(l.land_area, 0) DESC, s.state_fips
    ) AS rn
  FROM silver.zcta_state_2020 AS s
  LEFT JOIN state_land AS l ON l.zcta = s.zcta AND l.state_fips = s.state_fips
),

counties AS (
  SELECT
    z.zcta_2020 AS zcta,
    substr(z.block_geoid, 1, 5) AS county_fips,
    SUM(coalesce(b.population_2020, 0)) AS population,
    SUM(z.land_area) AS land_area
  FROM silver.census_block_zcta_2020 AS z
  LEFT JOIN silver.census_block_2020 AS b ON b.block_geoid = z.block_geoid
  WHERE z.zcta_2020 IS NOT NULL
  GROUP BY z.zcta_2020, substr(z.block_geoid, 1, 5)
),

top_county AS (
  SELECT
    zcta,
    county_fips,
    population,
    SUM(population) OVER (PARTITION BY zcta) AS population_in_study,
    COUNT(*) OVER (PARTITION BY zcta) AS county_count,
    ROW_NUMBER() OVER (PARTITION BY zcta ORDER BY population DESC, land_area DESC, county_fips ASC) AS rn
  FROM counties
),

sources AS (
  SELECT
    zcta_2020 AS zcta,
    SUM(CASE WHEN zcta_2010 = zcta_2020 THEN share_of_2020 ELSE 0 END) AS same_code_share,
    MAX(share_of_2020) AS largest_source_share,
    COUNT(*) AS source_count
  FROM silver.zcta_crosswalk_2010_2020
  GROUP BY zcta_2020
)

SELECT
  z.zcta,
  s.state_fips,
  s.state_fips IN (11, 24, 51) AS in_study,
  s.population_2020,
  CASE WHEN s.population_2020 > 0 THEN round(s.population / s.population_2020, 4) END AS state_share,
  s.state_count,
  c.county_fips,
  CASE WHEN c.population_in_study > 0 THEN round(c.population / c.population_in_study, 4) END AS county_share,
  c.county_count,
  z.population_in_study,
  z.land_in_study,
  round(coalesce(src.same_code_share, 0), 4) AS same_code_share,
  round(src.largest_source_share, 4) AS largest_source_share,
  src.source_count,
  coalesce(src.same_code_share, 0) < 0.95 AS boundary_changed
FROM zctas AS z
LEFT JOIN states AS s ON s.zcta = z.zcta AND s.rn = 1
LEFT JOIN top_county AS c ON c.zcta = z.zcta AND c.rn = 1
LEFT JOIN sources AS src ON src.zcta = z.zcta;
