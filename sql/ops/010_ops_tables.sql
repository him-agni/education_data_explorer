-- Ops: the pipeline's own record of what it did. Both tables are append-only and keep every run.
--   ops.run_log     one row per pipeline step per run (rows in, quarantined, out)
--   ops.dq_results  one row per data-quality rule per run (observed value, limits, pass/warn/fail)
-- Created on demand by scripts/run_step.py and scripts/run_dq.py, so a fresh workspace needs no manual step.

CREATE TABLE IF NOT EXISTS ops.run_log (
  run_id STRING COMMENT 'Job run ID (or manual-<timestamp> for a run from a laptop); joins to ops.dq_results',
  step STRING COMMENT 'Pipeline step: bronze, silver or gold',
  started_at TIMESTAMP COMMENT 'When the step started',
  ended_at TIMESTAMP COMMENT 'When the step finished or failed',
  status STRING COMMENT 'succeeded or failed',
  rows_in BIGINT COMMENT 'Rows the step read: manifest rows for bronze, bronze rows for silver, silver rows for gold',
  rows_quarantined BIGINT COMMENT 'Rows rejected into silver.quarantine (silver step only)',
  rows_out BIGINT COMMENT 'Rows in the layer after the step',
  states STRING COMMENT 'State FIPS codes the run was asked for',
  years STRING COMMENT 'Years the run was asked for',
  message STRING COMMENT 'Error text when the step failed'
)
COMMENT 'One row per pipeline step per run. Append-only history of what each run read, rejected and wrote.';

CREATE TABLE IF NOT EXISTS ops.dq_results (
  run_id STRING COMMENT 'Job run ID; joins to ops.run_log',
  checked_at TIMESTAMP COMMENT 'When the rule was evaluated',
  layer STRING COMMENT 'bronze, silver or gold',
  rule_id STRING COMMENT 'Stable rule name, for example silver.unique_key.enrollment',
  table_name STRING COMMENT 'Table the rule looks at',
  description STRING COMMENT 'What the rule checks, in plain words',
  observed DOUBLE COMMENT 'The measured value (usually a count of bad rows); null when the check itself failed',
  warn_above DOUBLE COMMENT 'Observed above this gives warn (null = never warns)',
  fail_above DOUBLE COMMENT 'Observed above this gives fail and stops the job (null = never fails)',
  status STRING COMMENT 'pass, warn or fail',
  detail STRING COMMENT 'Short explanation: the first problems found, or the numbers behind a pass'
)
COMMENT 'One row per data-quality rule per run. A fail stops the job before the next layer is built.';

CREATE TABLE IF NOT EXISTS ops.app_events (
  event_id STRING COMMENT 'Unique ID of this event',
  session_id STRING COMMENT 'Browser session of the app (random, not linked to a person)',
  event_type STRING COMMENT 'question (Genie was asked), cached (a recent identical first question was answered from the shared cache, no Genie call), feedback (thumbs up or down), blocked (scope guard, question or rate limit, or busy)',
  created_at TIMESTAMP COMMENT 'When the event happened',
  question STRING COMMENT 'The question as typed',
  outcome STRING COMMENT 'answer, empty, clarify, message, error, timeout, withheld (Genie SQL read outside gold, rows not shown), out_of_scope, too_long, limit, rate_limited, busy',
  latency_seconds DOUBLE COMMENT 'Seconds Genie took to reply (question events)',
  row_count INT COMMENT 'Rows in the result shown (question events)',
  genie_sql STRING COMMENT 'SQL Genie ran, if any',
  rating STRING COMMENT 'up or down (feedback events)',
  conversation_id STRING COMMENT 'Genie conversation ID',
  message_id STRING COMMENT 'Genie message ID; joins feedback to its question',
  error STRING COMMENT 'Error text when Genie failed or timed out'
)
COMMENT 'What people asked the app and how it went: one row per question, feedback click or blocked question. The app writes event files to the volume ops.app_event_files; the daily ops-maintenance job loads them here. Rows older than 90 days are deleted; emails and phone numbers are removed before logging (D-032).';

-- The app's event inbox: one JSON file per event, in a folder per UTC day. The app has WRITE and READ VOLUME here
-- (Unity Catalog needs both to write a file) but no access to ops.app_events. The daily job empties it (D-032).
CREATE VOLUME IF NOT EXISTS ops.app_event_files
COMMENT 'App event files waiting to be loaded into ops.app_events by the ops-maintenance job (D-032).';

CREATE TABLE IF NOT EXISTS ops.bronze_loads (
  file STRING COMMENT 'Raw file, relative to the raw root, for example ccd/enrollment/fips=51/year=2022/part.jsonl',
  dataset STRING COMMENT 'Pull dataset: directory, district_directory, enrollment or enrollment_race',
  sha256 STRING COMMENT 'Checksum of the file content that bronze now holds (from the pull manifest)',
  rows BIGINT COMMENT 'Rows in that file (from the pull manifest)',
  action STRING COMMENT 'loaded (first load), reloaded (the source revised the file), recorded (already in bronze when the ledger started)',
  run_id STRING COMMENT 'Job run that did it; joins to ops.run_log',
  loaded_at TIMESTAMP COMMENT 'When it happened'
)
COMMENT 'Ledger of raw files loaded into bronze, with checksums. A re-pulled file whose checksum differs is reloaded (D-029).';
