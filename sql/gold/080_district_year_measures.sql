-- Gold: teachers, students per teacher and child poverty for each school district and school year (D-042).
-- Rows: every district-year in gold.district_year_enrollment (same key, same names).
-- teachers_fte is the district file's total teacher FTE (full-time equivalents), which includes teachers not
-- assigned to one school. students_per_teacher = total_enrollment / teachers_fte. It is not class size.
-- A district reporting 0 teachers is read as not reported (NULL): most DC charter districts in 2016-17, and
-- Charlotte County (Virginia) in 2021-22.
-- students_per_teacher_suspect marks ratios outside 5 to 30, which come from misreported teacher counts (mostly
-- small DC charters); the reported figures are kept so they can be checked, not blanked.
-- SAIPE (Census) counts children aged 5-17 who LIVE in the district's area, wherever they go to school; it is
-- not a count of the district's students. Charter districts have no area, so no SAIPE. DC Public Schools' area is
-- all of DC. Where a district serves more than one SAIPE area (Fairfax County with Fairfax City, Greensville
-- County with Emporia City, Williamsburg-James City County with James City County: silver.saipe_area_district),
-- the areas' counts are added and the percent recomputed from the sums. SAIPE's year is the calendar year of the
-- estimate, stored against the school year that starts that fall.
-- Requires the silver layer and gold.district_year_enrollment.

CREATE OR REPLACE TABLE gold.district_year_measures
COMMENT 'One row per school district per school year, for Virginia, Maryland and DC: teachers (full-time equivalents), students per teacher, and Census SAIPE child poverty (children aged 5-17 living in the district''s area). Same districts and years as gold.district_year_enrollment. Students per teacher is not class size.'
AS
WITH saipe_areas AS (
  SELECT
    COALESCE(m.served_by_leaid, s.leaid) AS leaid,
    s.year,
    s.saipe_area_name,
    s.children_5_17,
    s.children_5_17_poverty
  FROM silver.district_saipe AS s
  LEFT JOIN silver.saipe_area_district AS m ON m.saipe_leaid = s.leaid
  WHERE m.saipe_leaid IS NULL OR m.served_by_leaid IS NOT NULL
),

saipe AS (
  SELECT
    leaid,
    year,
    SUM(children_5_17) AS children_5_17,
    SUM(children_5_17_poverty) AS children_5_17_poverty,
    COUNT(*) AS saipe_area_count,
    array_join(array_sort(collect_list(saipe_area_name)), '; ') AS saipe_areas
  FROM saipe_areas
  GROUP BY leaid, year
)

SELECT
  e.leaid,
  e.district_name,
  e.district_type,
  e.state_fips,
  e.state_name,
  e.school_year,
  e.school_year_label,
  e.total_enrollment,
  CASE WHEN d.teachers_fte > 0 THEN round(d.teachers_fte, 1) END AS teachers_fte,
  CASE WHEN d.teachers_fte > 0 THEN round(e.total_enrollment / d.teachers_fte, 1) END AS students_per_teacher,
  CASE
    WHEN d.teachers_fte > 0 THEN NOT (e.total_enrollment / d.teachers_fte BETWEEN 5 AND 30)
  END AS students_per_teacher_suspect,
  sa.children_5_17 AS saipe_children_5_17,
  sa.children_5_17_poverty AS saipe_children_5_17_in_poverty,
  CASE
    WHEN sa.children_5_17 > 0 THEN round(100.0 * sa.children_5_17_poverty / sa.children_5_17, 1)
  END AS saipe_child_poverty_pct,
  sa.saipe_areas
FROM gold.district_year_enrollment AS e
LEFT JOIN silver.district_year AS d ON d.leaid = e.leaid AND d.year = e.school_year
LEFT JOIN saipe AS sa ON sa.leaid = e.leaid AND sa.year = e.school_year;
