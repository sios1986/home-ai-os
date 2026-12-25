# Build and Test - v11.4 Evidence-First Budgeted Validation

Build & Test is always an AI-DLC concern, but does not authorize broad commands by default.

- TRIVIAL -> MANUAL-FIRST.
- STANDARD -> TARGETED.
- COMPLEX -> COMPREHENSIVE / RISK-DRIVEN.

For STANDARD, normally select at most two commands total: one appropriate static/lint/typecheck/analyze check and/or one targeted test command. For external/deployed integration work, prefer up to one prerequisite targeted check plus one representative E2E.

If selected validation passes, STOP validation. Do not rerun because you updated aidlc-docs, audit, state, handoff, or Work Item records.
