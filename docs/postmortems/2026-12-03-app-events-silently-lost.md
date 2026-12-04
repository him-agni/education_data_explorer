# Postmortem: the deployed app silently stopped logging questions

| | |
|---|---|
| Date | started 2026-12-02 (deploy of D-032); found and fixed 2026-12-03 |
| Severity | medium: a feature silently stopped. Answers were unaffected. |
| Detected by | the owner, asking a question in the deployed app as a manual check |
| Status | fixed (48a022b), then hardened (D-035) |

## What happened
D-032 changed how the app logs questions: instead of inserting table rows, it wrote one file per event to a Volume, with WRITE access only, so it could not read anyone's questions. On the deployed app every write failed, and each failure was only printed to the app's log. Nothing told anyone.

## Impact
Every question asked in the deployed app between the deploy and the fix went unlogged: one question from the owner in that window. Answers were shown normally, so users could not see the problem.

## Timeline
| Time (UTC) | Event |
|---|---|
| 2026-12-02 evening | D-032 deployed: events written as files, the app given WRITE VOLUME only |
| 2026-12-03 02:43 | The owner asks "How many private schools and charter schools are in Fairfax County?"; the answer is correct |
| 2026-12-03, minutes later | No event file in the Volume. The app log shows "does not have READ VOLUME" |
| same session | A throwaway service principal with WRITE VOLUME only reproduces it, with and without overwrite; the test principal is deleted |
| same session | The owner chooses to grant READ VOLUME; logging works again (48a022b) |
| 2026-12-03, later | D-035 seals event files with a public key, so the read access shows the app only ciphertext |

## Root cause
The design assumed that Unity Catalog's WRITE VOLUME was enough to write a file. It is not: writing a file also needs READ VOLUME, just as INSERT needs SELECT (D-026). The assumption was never tested with the app's own identity.

## Why it was not caught sooner
- The live tests ran the app headlessly **as the maintainer**, who has full rights on the schema, so their writes succeeded.
- A failed write was printed to the log and swallowed, by design, so that logging could never break the app. Nothing counted the failures.
- No monitor rule noticed that events had stopped arriving.

## What fixed it
- Granting READ VOLUME, the owner's choice over encryption at first (48a022b, D-032 correction).
- Then sealing each event with a public key whose private half only the pipeline can read (D-035), which restored the original goal: the app cannot read other people's questions.

## Follow-ups
| Action | Owner | Status |
|---|---|---|
| Test permission assumptions with the identity that will hold them (a throwaway principal), before deploying | Himani | done; used again for D-035 |
| Document that Unity Catalog has no write-only path (INSERT needs SELECT; writing a file needs READ VOLUME) | Himani | done (D-032, runbook) |
| Alert when the app has been used but no events arrive | Himani | open: needs a "questions asked" signal that does not depend on the event log itself |

## Lessons
- "Logging must never break the app" is right, but a swallowed failure needs a counter somewhere, or a silent outage is invisible.
- Tests that run as an administrator prove the code works, not that the permissions do.
