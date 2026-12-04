# Postmortem: <short title>

Blameless: the aim is to learn what in the system let this happen, not who did it. Write it within a week, while the details are fresh. Copy this file to `YYYY-MM-DD-short-title.md`.

| | |
|---|---|
| Date | when it started, when it was found, when it was fixed |
| Severity | high (wrong answers or data reached users), medium (a feature silently stopped), low (caught before users) |
| Detected by | a person, a test, a monitor rule, an outside review |
| Status | fixed, mitigated, or open |

## What happened
Two or three sentences a newcomer can follow.

## Impact
Who or what was affected, for how long, and how much: questions lost, wrong answers shown, rows affected.

## Timeline
| Time | Event |
|---|---|
| | |

## Root cause
Why it happened. Keep asking "why" until you reach something in the system, not a person.

## Why it was not caught sooner
Which test, monitor or review should have caught it, and what it missed.

## What fixed it
The change, with the commit and decision-log entry.

## Follow-ups
| Action | Owner | Status |
|---|---|---|
| | | |

## Lessons
One or two things worth carrying into the next piece of work.
