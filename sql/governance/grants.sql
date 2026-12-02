-- Least privilege for the app's service principal (its application ID goes in ${app_sp}).
-- The app may: read the gold tables (through Genie and for the data-as-of line) and add rows to
-- ops.app_events (MODIFY plus the SELECT that INSERT requires). Nothing else: no bronze, no silver,
-- no other ops tables, no DDL.
-- The Genie space ("Can run") and the SQL warehouse ("Can use") are granted as app resources in
-- resources/explorer.app.yml, not here.
-- Run: python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<application id>
-- Find the ID: databricks apps get <app name> (field service_principal_client_id).
-- Verify afterwards: python scripts/check_grants.py --app enrollment-explorer (fails on any missing or extra grant).

GRANT USE CATALOG ON CATALOG ${catalog} TO `${app_sp}`;

GRANT USE SCHEMA ON SCHEMA ${catalog}.gold TO `${app_sp}`;
GRANT SELECT ON SCHEMA ${catalog}.gold TO `${app_sp}`;

GRANT USE SCHEMA ON SCHEMA ${catalog}.ops TO `${app_sp}`;
-- INSERT in Unity Catalog needs SELECT as well as MODIFY on the table (found 2026-12-02: with MODIFY alone the
-- deployed app's writes failed with INSUFFICIENT_PERMISSIONS ... does not have SELECT). SELECT is granted on this
-- one table only, not on the ops schema.
GRANT MODIFY ON TABLE ${catalog}.ops.app_events TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.ops.app_events TO `${app_sp}`;
