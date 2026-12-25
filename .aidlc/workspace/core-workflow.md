---
description: core-workflow-v11.4-light-tier-preflight
---

# AI-DLC Core Workflow - v11.4 Efficient Portable Adaptive MCP

Every New Work Item must first follow `.aidlc/workspace/request-admission.md`; its Light Tier Preflight and Exact Tier Match are authoritative for FAST vs GATED execution.

AI-DLC stages remain required as concerns, applied adaptively:
- Requirements Analysis
- Workflow Planning
- Reverse Engineering / Discovery
- Application Design
- User Stories when useful
- Functional Design
- Non-functional Requirements
- Infrastructure Design
- Code Generation
- Build and Test
- Security/extensions
- Completion and handoff

For TRIVIAL/STANDARD work, stage facts may be recorded compactly in the Work Item record. For COMPLEX work, create the useful durable artifacts.

## Adaptive loading

After admission, read `.aidlc/Rules/common/work-item-profiles.md`. Load additional rules only when their trigger applies:
- composite requests -> `common/composite-work-item-planning.md`
- bugs/debugging -> `common/investigation-budget.md`
- deterministic commands/setup -> `common/tool-execution-budget.md`
- external capability/MCP candidate -> `common/adaptive-mcp-selection.md`
- external/deployed evidence -> `common/evidence-budget.md`
- production/integration debug -> `common/production-debug-budget.md`
- validation -> `common/validation-budget.md`
- completion -> `common/completion-gate.md`

## Completion

Before marking a Work Item COMPLETE, apply `common/completion-gate.md` using existing evidence only. If a required user-visible criterion is explicitly unverified and manual verification is requested, record MANUAL_PENDING and keep the same Work Item non-complete until the user confirms.

A COMPLETE Work Item is a stable model/environment switch boundary. A blocked/pending Work Item is safely resumable by another compatible agent, but the next agent must resume the same Work Item rather than treating it as complete.
