-- Gold: the 23 jurisdictions of the DMV region and the school districts that serve each (D-044).
-- The DMV region is a tag, not a limit on what is pulled (build plan v2, "Your decisions"): the app's DMV option
-- and the DMV-only findings use it. gold.area_profile.in_dmv_region is true for a ZIP area when most of its 2020
-- residents live in these 23 jurisdictions.
-- The list and its county FIPS codes are fixed here. The district of each jurisdiction is fixed too, except DC,
-- which takes every DC school district (DC Public Schools and each public charter school district). Fairfax City
-- has no school district of its own: Fairfax County Public Schools serves it (as in silver.saipe_area_district).
-- Names are the Census Bureau's (from the ACS tract names), so they match gold.area_profile.county_name.
-- Requires the silver layer.

CREATE OR REPLACE TABLE gold.dmv_jurisdiction
COMMENT 'The 23 jurisdictions (counties, independent cities and DC) of the DMV region (DC, Maryland, Virginia), one row each, with the school districts that serve each. Fairfax City is served by Fairfax County Public Schools; DC by DC Public Schools and its public charter school districts.'
AS
WITH jurisdictions AS (
  SELECT j.county_fips, j.state_fips, j.leaid
  FROM (
    VALUES
    ('11001', 11, NULL),
    ('24003', 24, '2400060'),
    ('24005', 24, '2400120'),
    ('24009', 24, '2400150'),
    ('24017', 24, '2400270'),
    ('24021', 24, '2400330'),
    ('24027', 24, '2400420'),
    ('24031', 24, '2400480'),
    ('24033', 24, '2400510'),
    ('24510', 24, '2400090'),
    ('51013', 51, '5100270'),
    ('51059', 51, '5101260'),
    ('51061', 51, '5101320'),
    ('51107', 51, '5102250'),
    ('51153', 51, '5103130'),
    ('51177', 51, '5103640'),
    ('51179', 51, '5103660'),
    ('51510', 51, '5100120'),
    ('51600', 51, '5101260'),
    ('51610', 51, '5101290'),
    ('51630', 51, '5101510'),
    ('51683', 51, '5102360'),
    ('51685', 51, '5102390')
  ) AS j (county_fips, state_fips, leaid)
),

county_names AS (
  -- 2020-2024 tract names look like "Census Tract 4001; Arlington County; Virginia"
  SELECT substr(tract_geoid, 1, 5) AS county_fips, MAX(split(name, '; ')[1]) AS county_name
  FROM silver.acs_tract
  WHERE period = '2020-2024'
  GROUP BY substr(tract_geoid, 1, 5)
),

districts AS (
  SELECT
    leaid,
    MAX_BY(lea_name, year) AS district_name,
    MAX_BY(district_type, year) AS district_type,
    MAX(state_fips) AS state_fips
  FROM silver.district_year
  WHERE is_school_district
  GROUP BY leaid
),

served AS (
  SELECT j.county_fips, j.state_fips, d.leaid, d.district_name, d.district_type
  FROM jurisdictions AS j
  LEFT JOIN districts AS d
    ON d.leaid = j.leaid OR (j.leaid IS NULL AND d.state_fips = j.state_fips)
)

SELECT
  s.county_fips,
  c.county_name AS jurisdiction_name,
  CASE
    WHEN s.state_fips = 11 THEN 'District'
    WHEN c.county_name LIKE '% city' THEN 'City'
    ELSE 'County'
  END AS jurisdiction_type,
  s.state_fips,
  CASE s.state_fips WHEN 11 THEN 'District of Columbia' WHEN 24 THEN 'Maryland' WHEN 51 THEN 'Virginia' END
    AS state_name,
  COUNT(s.leaid) AS districts,
  COUNT(CASE WHEN s.district_type = 'Charter' THEN 1 END) AS charter_districts,
  concat_ws(
    ' ',
    array_join(array_sort(collect_list(CASE WHEN s.district_type = 'Regular' THEN s.district_name END)), ', '),
    CASE
      WHEN COUNT(CASE WHEN s.district_type = 'Charter' THEN 1 END) > 0
        THEN concat('and ', COUNT(CASE WHEN s.district_type = 'Charter' THEN 1 END), ' public charter school districts')
    END
  ) AS district_names,
  array_sort(collect_list(s.leaid)) AS district_leaids
FROM served AS s
LEFT JOIN county_names AS c ON c.county_fips = s.county_fips
GROUP BY s.county_fips, c.county_name, s.state_fips;
