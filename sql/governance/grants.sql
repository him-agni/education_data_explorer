-- Least privilege for the app's service principal (its application ID goes in ${app_sp}).
-- The app may: read the gold tables (through Genie and for the data-as-of line) and add event files to the
-- volume ops.app_event_files. Unity Catalog needs READ VOLUME to write a file (tested 2026-12-02, D-032), so the
-- app can also read the files waiting there: at most about two days of redacted events, as the daily job loads
-- and removes them. It has no access to ops.app_events itself. No bronze, no silver, no other ops objects, no DDL.
-- The Genie space ("Can run") and the SQL warehouse ("Can use") are granted as app resources in
-- resources/dmv_explorer.app.yml, not here.
-- Run: python scripts/run_sql.py sql/governance/grants.sql --set app_sp=<application id>
-- Find the ID: databricks apps get <app name> (field service_principal_client_id).
-- Verify afterwards: python scripts/check_grants.py --app dmv-school-explorer (fails on any missing or extra grant on the objects it inspects).
-- Run it as the owner of the objects (or someone with MANAGE): since D-032 that is the pipeline service principal
-- or a workspace admin.

GRANT USE CATALOG ON CATALOG ${catalog} TO `${app_sp}`;

GRANT USE SCHEMA ON SCHEMA ${catalog}.gold TO `${app_sp}`;
-- SELECT per published table, not on the schema (D-035): a new gold table is not readable by the app until it
-- is granted here on purpose. Publishing (CREATE OR REPLACE ... DEEP CLONE) keeps these grants.
GRANT SELECT ON TABLE ${catalog}.gold.state_year_enrollment TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.district_year_enrollment TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.district_year_grade TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.district_year_demographics TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.district_year_grade_demographics TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.school_year_profile TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.school_openings_closings TO `${app_sp}`;
GRANT SELECT ON TABLE ${catalog}.gold.district_year_measures TO `${app_sp}`;  -- D-042, from the v2 switch-over
GRANT SELECT ON TABLE ${catalog}.gold.school_year_measures TO `${app_sp}`;  -- D-042, from the v2 switch-over
GRANT SELECT ON TABLE ${catalog}.gold.dmv_jurisdiction TO `${app_sp}`;  -- D-044, from the v2 switch-over
GRANT SELECT ON TABLE ${catalog}.gold.school_neighborhood_poverty TO `${app_sp}`;  -- D-044, from the v2 switch-over
GRANT SELECT ON TABLE ${catalog}.gold.area_profile TO `${app_sp}`;  -- D-044, from the v2 switch-over
GRANT SELECT ON TABLE ${catalog}.gold.dataset_info TO `${app_sp}`;
REVOKE SELECT ON SCHEMA ${catalog}.gold FROM `${app_sp}`;  -- the schema-wide grant before D-035

GRANT USE SCHEMA ON SCHEMA ${catalog}.ops TO `${app_sp}`;
GRANT WRITE VOLUME ON VOLUME ${catalog}.ops.app_event_files TO `${app_sp}`;
GRANT READ VOLUME ON VOLUME ${catalog}.ops.app_event_files TO `${app_sp}`;

-- Before D-032 the app wrote rows to ops.app_events directly (MODIFY, plus the SELECT that INSERT needs).
-- Revoking is safe to repeat.
REVOKE MODIFY ON TABLE ${catalog}.ops.app_events FROM `${app_sp}`;
REVOKE SELECT ON TABLE ${catalog}.ops.app_events FROM `${app_sp}`;
