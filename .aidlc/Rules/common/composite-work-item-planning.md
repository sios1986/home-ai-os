# Composite Work Item Planning - v11.4

## Purpose

Handle multi-part user requests efficiently without losing AI-DLC traceability.

## Objective classification

Classify every requested concern as:
- IMPLEMENT: build/change now.
- DESIGN: decide/specify/shape now.
- RECOMMEND: give ideas/options; do not implement by default.
- DEFER: acknowledge for later.

Use the highest-impact IMPLEMENT or DESIGN concern to set Required Tier, complexity, and validation mode. Do not silently upgrade RECOMMEND/DEFER items into implementation scope.

## One Work Item by default

Split only for separate approvals, blocked independent dependencies, different phases that would make one record misleading, or explicit user request.

## Grouped discovery

Group objectives by shared context: UI/UX, domain/state, persistence/model, backend/API/database, future cleanup/retention. Prefer one targeted discovery batch per group.

## Validation and close-out

Use Evidence/Validation Budget across the whole change-set. After PASS, perform one close-out sync for Work Item/state/audit/handoff.
