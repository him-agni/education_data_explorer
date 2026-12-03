-- Ops: every Genie evaluation run, one row per question asked. Append-only; written by eval/run_eval.py.
-- Accuracy for a run = share of rows with outcome 'pass'. The space configuration tested is recorded with the
-- git commit and the deployed sections, so every number can be traced to the exact space that produced it.

CREATE TABLE IF NOT EXISTS ops.genie_eval_runs (
  eval_run_id STRING COMMENT 'One evaluation run (eval-<UTC time>); all questions asked in that run share it',
  run_label STRING COMMENT 'What was being tested, for example baseline-comments-only',
  git_commit STRING COMMENT 'Repo commit of the genie/ definition that was deployed (with -dirty if uncommitted)',
  sections STRING COMMENT 'Space sections deployed for this run: tables, instructions, examples, samples',
  split STRING COMMENT 'dev (used for tuning) or test (held out, run once at the end)',
  question_id STRING COMMENT 'Benchmark question ID from eval/questions.csv, for example q001',
  question_group STRING COMMENT 'Benchmark group: phrasings of one question share a group',
  category STRING COMMENT 'Question category: lookup, ranking, trend, comparison, derived measure, ...',
  expected STRING COMMENT 'answer, ask to clarify, or decline',
  question STRING COMMENT 'The question text as asked',
  outcome STRING COMMENT 'pass or fail',
  failure_tag STRING COMMENT 'Automatic failure type: error, no_sql, row_count, values, asked_clarification, answered_instead_of_declining, did_not_clarify',
  detail STRING COMMENT 'Why the outcome was given, in a sentence',
  latency_seconds DOUBLE COMMENT 'Seconds from sending the question to the finished Genie reply',
  genie_status STRING COMMENT 'Final Genie message status, for example COMPLETED or FAILED',
  genie_sql STRING COMMENT 'SQL Genie generated, if any',
  genie_text STRING COMMENT 'Text Genie replied with, if any',
  genie_rows STRING COMMENT 'First rows of the Genie result as JSON (at most 20; all rows are in the artifact)',
  conversation_id STRING COMMENT 'Genie conversation ID, to look the answer up in the UI',
  asked_at TIMESTAMP COMMENT 'When the question was sent',
  artifact_path STRING COMMENT 'Full record of the run (every reply with all its rows, and the deployed space) in the volume ops.eval_artifacts (D-035)',
  artifact_sha256 STRING COMMENT 'SHA-256 of that artifact file, to show it was not changed afterwards',
  space_sha256 STRING COMMENT 'SHA-256 of the Genie space as deployed when the run started (its serialized definition, read from the API)'
)
COMMENT 'Genie evaluation history: one row per benchmark question per run, with outcome, failure type and latency.';
