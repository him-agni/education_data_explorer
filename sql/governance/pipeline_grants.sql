-- The pipeline service principal (both jobs run as it, D-032) owns the project's schemas, so the jobs no longer
-- run with the owner's whole account. It gets nothing outside these schemas: no other catalog objects, no
-- workspace admin rights. The person who maintains the project keeps full rights on the same schemas, so
-- laptop scripts, the evaluation and the Genie UI keep working.
-- Run once, as a workspace admin, after creating the service principal (docs/runbook.md, "Rebuilding from
-- nothing"):
--   python scripts/run_sql.py sql/governance/pipeline_grants.sql --set pipeline_sp=<application id> \
--       --set maintainer=<your user name>
-- Tables that existed before are handed over by scripts/transfer_ownership.py (new ones are created by the
-- service principal and owned by it). The warehouse ("Can use") is granted with the CLI, not SQL.

CREATE SCHEMA IF NOT EXISTS ${catalog}.ops_backup
COMMENT 'Weekly dated DEEP CLONE snapshots of the ops tables and bronze, 5 kept per table (D-032).';
CREATE SCHEMA IF NOT EXISTS ${catalog}.gold_next
COMMENT 'Staging for gold: each run builds and checks gold here, and only then publishes it to gold (D-035).';
CREATE VOLUME IF NOT EXISTS ${catalog}.ops.eval_artifacts
COMMENT 'Full records of Genie evaluation runs, one JSON file per run, referenced with a checksum from ops.genie_eval_runs (D-035).';
CREATE VOLUME IF NOT EXISTS ${catalog}.ops.app_event_files
COMMENT 'App event files waiting to be loaded into ops.app_events by the ops-maintenance job (D-032).';

GRANT USE CATALOG ON CATALOG ${catalog} TO `${pipeline_sp}`;

GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.bronze TO `${maintainer}`;
GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.silver TO `${maintainer}`;
GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.gold TO `${maintainer}`;
GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.ops TO `${maintainer}`;
GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.ops_backup TO `${maintainer}`;
GRANT ALL PRIVILEGES ON SCHEMA ${catalog}.gold_next TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.bronze TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.silver TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.gold TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.ops TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.ops_backup TO `${maintainer}`;
GRANT MANAGE ON SCHEMA ${catalog}.gold_next TO `${maintainer}`;

ALTER SCHEMA ${catalog}.bronze OWNER TO `${pipeline_sp}`;
ALTER SCHEMA ${catalog}.silver OWNER TO `${pipeline_sp}`;
ALTER SCHEMA ${catalog}.gold OWNER TO `${pipeline_sp}`;
ALTER SCHEMA ${catalog}.ops OWNER TO `${pipeline_sp}`;
ALTER SCHEMA ${catalog}.ops_backup OWNER TO `${pipeline_sp}`;
ALTER SCHEMA ${catalog}.gold_next OWNER TO `${pipeline_sp}`;
ALTER VOLUME ${catalog}.bronze.raw OWNER TO `${pipeline_sp}`;
ALTER VOLUME ${catalog}.ops.app_event_files OWNER TO `${pipeline_sp}`;
ALTER VOLUME ${catalog}.ops.eval_artifacts OWNER TO `${pipeline_sp}`;
