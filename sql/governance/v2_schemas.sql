-- v2 build schemas (D-041). v2 (VA, MD and DC) is built into v2_-prefixed copies of every layer, so the live v1
-- app and Genie space keep reading the published v1 gold until the Phase 6 switch-over. The pipeline scripts
-- already support this: --schema-prefix v2_ points bronze., silver., gold., gold_next. and ops. at these schemas.
-- Created by the maintainer, who owns them during the build; v2 runs go from the laptop, as test_ runs do, and
-- the deployed v1 job is not changed. Ownership moves to the pipeline principal at the switch-over.
-- Run once:
--   python scripts/run_sql.py sql/governance/v2_schemas.sql
CREATE SCHEMA IF NOT EXISTS ${catalog}.v2_bronze
COMMENT 'v2 build: bronze for Virginia, Maryland and DC (D-041). Raw files are in the volume v2_bronze.raw.';
CREATE SCHEMA IF NOT EXISTS ${catalog}.v2_silver
COMMENT 'v2 build: silver for Virginia, Maryland and DC (D-041).';
CREATE SCHEMA IF NOT EXISTS ${catalog}.v2_gold_next
COMMENT 'v2 build: staging for gold; checked here before publishing to v2_gold (D-035, D-041).';
CREATE SCHEMA IF NOT EXISTS ${catalog}.v2_gold
COMMENT 'v2 build: gold for Virginia, Maryland and DC (D-041). Not read by the app or Genie until the switch-over.';
CREATE SCHEMA IF NOT EXISTS ${catalog}.v2_ops
COMMENT 'v2 build: run log and data-quality results of v2 runs (D-041).';
CREATE VOLUME IF NOT EXISTS ${catalog}.v2_bronze.raw
COMMENT 'v2 build: raw Urban files for Virginia, Maryland and DC with manifest.json, as pulled (D-041).';
CREATE VOLUME IF NOT EXISTS ${catalog}.v2_ops.eval_artifacts
COMMENT 'v2 build: full record of each Genie evaluation run of the v2 build space (D-035, v2 Phase 5).';
