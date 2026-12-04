# Postmortem: Genie reported falls as rises

| | |
|---|---|
| Date | found 2026-12-03 while recording the demo; fixed the same day (D-037) |
| Severity | high: wrong answers could reach users, stated with confidence |
| Detected by | checking each recorded demo answer against the gold tables, then the fresh held-out benchmark |
| Status | fixed; one residual (an end year swapped once in 24 answers) |

## What happened
Asked "How did statewide kindergarten enrollment change from 2015-16 to 2024-25?", Genie said it **rose 7.86%**. It **fell 7.29%** (90,942 to 84,312). Genie had taken MIN and MAX of the two values as the start and end. That is right only when enrollment grows. Other "change from year A to year B" questions showed a second mistake: Genie used the latest year (2024-25) instead of the one asked (2023-24), while labelling the column with the year asked.

## Impact
- Any user asking how something changed between two years could get the wrong direction or the wrong end year. The answer still showed its SQL, but few people read it.
- The demo recording was reversed 2 of 4 times. The fresh held-out benchmark failed 3 of its 24 questions this way, all of them change questions.
- Measured on 12 new dev questions, 6 of 24 answers were wrong before the fix.

## Timeline
| Time | Event |
|---|---|
| 2026-12-03, recording the demo | A recorded answer disagrees with the gold table; re-asking shows it is intermittent |
| same | The demo uses a by-year question instead; the space is **not** tuned yet, so the fresh benchmark measures the problem honestly |
| same | The fresh benchmark (asked once): 21 of 24; all 3 failures are change questions |
| same | 12 new dev questions written for tuning; baseline 6 of 24 wrong |
| same | First fix ("use exactly those two years") breaks q010 and q011 on the original dev split; narrowed and re-tested |
| same | Final fix: 1 of 24 wrong, original dev split unchanged at 27 of 32 (D-037, 0827da0) |

## Root cause
Genie is a language model writing SQL. "Change from A to B" has a natural shortcut (MIN for the start, MAX for the end) that is wrong whenever the value falls. Nothing in the space's instructions or examples showed the right pattern: read each year's value from its own row.

## Why it was not caught sooner
- The original benchmark's change question (g13) compares the previous year with the latest year, which passes either way. No question asked about two **named** years with a **fall** between them.
- Benchmarks score result values, and the wrong answer produced plausible numbers.

## What fixed it
One narrowed instruction line, one example (Fauquier County, a fall), and six words on the growth rule (D-037). They were tuned on separate dev questions, so the held-out figures stayed honest.

## Follow-ups
| Action | Owner | Status |
|---|---|---|
| Keep a regression baseline that fails when this comes back | Himani | done: `eval/baseline.json` has a change-question set with a floor of 9 of 12 (D-038) |
| When writing benchmark questions, include values that fall as well as rise, and named years that are not the latest | Himani | done in `questions_v2.csv` and `questions_change_dev.csv` |
| Check every demo or published answer against independent SQL before it is shown | Himani | done for the demo recording |

## Lessons
- An answer that "looks right" is the dangerous kind. Check the direction of a change, not only its size.
- A fix for one question can break another (q010 and q011 here), so every fix is measured on the full dev set before it ships.
