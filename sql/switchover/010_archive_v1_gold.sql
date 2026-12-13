-- v2 switch-over, stage 1 (docs/switchover_v2.md, D-049): keep the v1 Virginia gold as it was published, so the
-- v1 numbers (evaluation report, test 17 of 19) stay reproducible after v2 replaces gold. A full copy (DEEP
-- CLONE), independent of the source table. Nothing reads it daily; at stage 4 the v1 Genie space is pointed here
-- and retitled "(v1, archived)".
-- Run once, as the maintainer:
--   python scripts/run_sql.py sql/switchover/010_archive_v1_gold.sql
CREATE SCHEMA IF NOT EXISTS ${catalog}.v1_gold
COMMENT 'v1 (Virginia) gold as published before the v2 switch-over on 2026-12-12 (D-049). Archive: not rebuilt.';
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.state_year_enrollment DEEP CLONE ${catalog}.gold.state_year_enrollment;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.division_year_enrollment DEEP CLONE ${catalog}.gold.division_year_enrollment;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.division_year_grade DEEP CLONE ${catalog}.gold.division_year_grade;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.division_year_demographics DEEP CLONE ${catalog}.gold.division_year_demographics;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.division_year_grade_demographics DEEP CLONE ${catalog}.gold.division_year_grade_demographics;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.school_year_profile DEEP CLONE ${catalog}.gold.school_year_profile;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.school_openings_closings DEEP CLONE ${catalog}.gold.school_openings_closings;
CREATE TABLE IF NOT EXISTS ${catalog}.v1_gold.dataset_info DEEP CLONE ${catalog}.gold.dataset_info;
-- The v1 raw files (Virginia, Urban), copied here by scripts/copy_volume_files.py before stage 2 replaces them.
CREATE VOLUME IF NOT EXISTS ${catalog}.v1_gold.raw
COMMENT 'v1 raw files (Virginia, Urban Institute) as they were in bronze.raw/urban before the v2 switch-over (D-049).';
