# Investigation Budget - v11.4

Apply when diagnosing error, bug, regression, failing test, unexpected behavior, or uncertain root cause.

## FIX-FIRST

When sufficient evidence supports a likely cause, stop expanding discovery and fix the implicated layer. If validation fails, use that failure as new evidence and expand only one bounded level.

## Defaults

TRIVIAL/localized bug: at most 1 targeted search, directly implicated file, up to 2 support ranges, 1 primary hypothesis.

STANDARD bug: up to 2 evidence waves. If still uncertain, ask a specific question, escalate complexity, or record a blocker.

## Subagent Budget

- TRIVIAL: 0.
- STANDARD: 0 by default.
- Debugging: 0 initially.
- COMPLEX: only when parallel uncertainty has clear value; default max 2 concurrent, with distinct scopes.
