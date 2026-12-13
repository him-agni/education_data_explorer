-- v2 switch-over, stage 4 (docs/switchover_v2.md, D-049): the four v1-only tables leave the live schemas once the
-- v1 app is deleted. v2 names them district_year_* and never rebuilds them. Their copies stay in v1_gold
-- (010_archive_v1_gold.sql, checked identical row for row), where the archived v1 Genie space reads them.
-- Run once, as the maintainer, after enrollment-explorer is deleted:
--   python scripts/run_sql.py sql/switchover/040_drop_v1_division_tables.sql
DROP TABLE IF EXISTS ${catalog}.gold.division_year_enrollment;
DROP TABLE IF EXISTS ${catalog}.gold.division_year_grade;
DROP TABLE IF EXISTS ${catalog}.gold.division_year_demographics;
DROP TABLE IF EXISTS ${catalog}.gold.division_year_grade_demographics;
DROP TABLE IF EXISTS ${catalog}.gold_next.division_year_enrollment;
DROP TABLE IF EXISTS ${catalog}.gold_next.division_year_grade;
DROP TABLE IF EXISTS ${catalog}.gold_next.division_year_demographics;
DROP TABLE IF EXISTS ${catalog}.gold_next.division_year_grade_demographics;
