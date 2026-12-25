# Validation Budget - v11.4

## Global rules

- Plan validation before running it.
- Validate once, then stop.
- Documentation-only changes do not invalidate PASS.
- Format before final validation when formatting is needed.
- Do not ingest verbose success logs.
- Do not run full build/full suite by default.
- Do not run multiple validators that establish the same fact.
- Security, migration, data integrity, and destructive-operation requirements override cost limits.

## TRIVIAL - MANUAL-FIRST

Visual/UI-only change: 0 automated validation commands by default; use human verification. Other TRIVIAL change: max 1 successful targeted automated command by default.

## STANDARD - TARGETED

Default max 2 successful validation command executions. Do not automatically run full repository suite, full build, broad integration/E2E, or unrelated regression suites. Broaden only for named risk, failure evidence, COMPLEX escalation, or explicit user approval.

For external/deployed integration behavior, use Evidence Budget: often 1 prerequisite targeted check + 1 representative E2E.

## COMPLEX - COMPREHENSIVE / RISK-DRIVEN

Run broad relevant checks justified by risk, without repeating successful checks.

## Manual completion handoff

When manual verification is selected evidence for a requested user-visible acceptance criterion, record MANUAL_PENDING and defer final COMPLETE status to completion-gate. Do not add broad automated tests merely to avoid manual pending.
