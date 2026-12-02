# Handoff

Written for: whoever picks up the next work session, whether Himani or a new Claude session with no memory of earlier ones. Read this first, then [`build_plan.md`](build_plan.md) for the full plan. This file is updated at the end of every work session.

**Last updated:** 2026-12-02

## Where we are

Phases 0 to 6 are built. Phase 5 was approved and pushed on 2026-12-02. **Phase 6 (the Genie space) is waiting for Himani's review and is not committed yet.** Phase 7 (evaluation) comes next.

- **Pipeline:** a Databricks job (`education-pipeline`, job ID 814522661223843; development mode adds a `[dev <user>]` prefix to the name in the UI). It is defined as an Asset Bundle in `databricks.yml` and `jobs/`. It builds bronze, silver and gold and checks each layer before building the next (47 rules). Failures email the owner. The last real run took 7.9 minutes and all rules passed.
- **Genie space:** "Virginia School Enrollment Explorer" (space ID 01f1ee767e0f1c87a39948f7cb5b0ab0). It is defined in `genie/` and deployed with `python scripts/genie_space.py deploy`, which finds the space by title, so the ID does not need to be stored. It holds the 6 gold tables, the instructions, 10 example SQL pairs and 4 sample questions. Smoke test 3 of 3: a correct lookup, a clarifying question for "Richmond", and a decline for an out-of-scope question.

| Layer | What exists | Proof |
|---|---|---|
| Raw | 40 JSON Lines files in `/Volumes/workspace/bronze/raw/urban`, plus `manifest.json` | 40 of 40 checksums |
| Bronze, silver, gold | 4, 6 (plus 10 dimension tables and the quarantine) and 6 tables | 4, 24 and 19 data-quality rules |
| Ops | `ops.run_log`, `ops.dq_results` | Written by every job run |
| Genie | One space over gold | `scripts/genie_space.py check --live` (10 of 10 examples run), smoke test |
| Benchmark | `eval/questions.csv`: 51 questions, 32 dev and 19 test | `eval/validate_questions.py --live` |
| App, CI, grants | Not built (`app/`, `sql/governance/` and `.github/workflows/` are empty) | |

The numbers are in [`metrics.md`](metrics.md) and the reasons are in [`decision_log.md`](decision_log.md) (D-001 to D-023).

## Open items

Himani decided (2026-12-02) that these are handled together at the end of the build, not phase by phase. New items are still added here as they come up.

| # | Item | Who | Blocks |
|---|---|---|---|
| 1 | **Revised-file policy** (D-007, D-011). If Urban revises a year and the pull rewrites a file at the same path, `COPY INTO` skips it. A change in row count is caught by `check_bronze` (the job stops). A change in values with the same row count would leave bronze stale and nothing would notice. Decide on a fix before the first re-pull, for example writing revised files to a new name and teaching the manifest rule about replaced files. | Both | First re-pull |
| 2 | 2022 statewide total against VDOE is unconfirmed. 2023 and 2024 are within 0.35%. | Claude | One metrics claim |
| 3 | LinkedIn verification is pending. The app quota on this account (1 or 3) is unknown. | Himani | Phase 8 deploy |
| 4 | Leftovers from Phase 0: the workspace folder `genie-hello-app` and a scratch notebook. | Himani decides | Nothing |
| 5 | The original "source plan" (Nov 22, 2026) is not in the repo. The build plan points to it for app details and README order. | Himani, to add it to `docs/` | Phases 8 and 10 |

## Next: Phase 7, evaluation

1. **`eval/run_eval.py`.** Ask each benchmark question through the Genie API (the SDK's `start_conversation_and_wait`, then `get_message_attachment_query_result`). Compare Genie's result rows with the gold SQL rows using a pure, unit-tested function. It should be tolerant only where that is fair: column names, extra columns, and row order when the question does not ask for an order. Score the clarify and decline questions on behavior (a clarifying question, or no SQL). Write each question's result and latency to `ops.genie_eval_runs`.
2. **Baseline first:** `python scripts/genie_space.py deploy --sections tables` (comments only). Run the dev split.
3. **Then one change at a time:** add instructions, then examples, then fixes aimed at dev failures. Rerun dev after each change and log it in `docs/eval/changelog.md`, tagging each failure (wrong table, wrong year, wrong measure, ambiguity, refusal, and so on). Never look at test-split answers while tuning.
4. **Stop when dev accuracy plateaus.** Then deploy the final space, run the test split once and report both numbers.
5. Note: the CLI also offers Genie's built-in benchmark runs (`genie-create-eval-run`, Beta). The plan's own harness gives latency and decline scoring, so it stays the main measure.

## Facts to carry into later phases

- **Genie answers:** about 8 to 13 s per question through the API (smoke test). Genie matched names with ILIKE and showed `school_year_label`, as instructed.
- **Keeping the score honest (D-023):** never put a benchmark question or gold SQL into the space. `genie_space.py check` and a unit test enforce this. Tune on dev only and run test once.
- **App (Phase 8):** the app's service principal needs SELECT on gold. Set the Genie resource permission to "Can run", not the UI default "Can edit". The first question took about 27 s in Phase 0 (cold start).
- **Windows Git Bash:** set `MSYS_NO_PATHCONV=1` before `databricks api`, `databricks fs` and `databricks bundle run --params ...=/Volumes/...` (D-022).
- **CLI login:** signing in on the Databricks website does not renew the CLI. When the CLI says the refresh token is invalid, run `databricks auth login --profile dbc-bc1b7c53-b562` in a terminal.
- **Alert email:** lives only in `.databricks/bundle/dev/variable-overrides.json` (gitignored). On a new machine, create that file before `databricks bundle deploy`, or the deploy fails for lack of the variable.
- **Commits:** authored by him-agni only, with no co-author trailers. Git commands run only with Himani's approval.

## How to resume

```bash
export DATABRICKS_CONFIG_PROFILE=dbc-bc1b7c53-b562 MSYS_NO_PATHCONV=1
databricks auth profiles                       # is the profile Valid: YES?
pytest                                         # expect 132 passed, 11 skipped
databricks bundle validate && databricks bundle deploy
databricks bundle run education_pipeline       # full rebuild and checks, about 8 minutes
python scripts/run_dq.py --layer gold --no-record   # rules for one layer, from a laptop
python eval/validate_questions.py --live
python scripts/genie_space.py check --live     # space definition, leak check, examples run
python scripts/genie_space.py deploy           # push genie/ to the space
```

- Workspace: https://dbc-bc1b7c53-b562.cloud.databricks.com, catalog `workspace`
- Warehouse: "Serverless Starter Warehouse", ID `84023751bf89059c`
- Job parameters: `pull` (false), `states` (51), `years` (2015-2024), `datasets`, `catalog`, `raw_root`, `schema_prefix` (empty; `test_` runs everything into scratch schemas)
- Last run's results: `SELECT * FROM ops.dq_results WHERE run_id = (SELECT max_by(run_id, checked_at) FROM ops.dq_results)`
- Working style: one phase at a time with Himani's review between phases.

## Session log

| Date | What happened |
|---|---|
| 2026-11-23 | Plan approved. Phase 0 checks all passed. Schemas and Volume created. Codebook fetched. |
| 2026-11-25 | Phases 1-4: pull script, bronze, silver (with tests), race data, gold, 46-question benchmark draft. |
| 2026-11-30 | Owner reviewed the benchmark. g04 reworded, g18/g19 added, g13 got another phrasing (51 questions). |
| 2026-12-02 | Build plan status table and this handoff file. CLI re-login. g18/g19 verified live, which closes Phase 4. Phase 5 built, tested (rebuild identity 23 of 23, both corrupted-file tests, alert email), approved and pushed. Phase 6 built: Genie space as code, smoke test 3 of 3. Waiting for review. |
