---
description: portable-light-tier-request-admission-v11.4
---

# AI-DLC Request Admission - v11.4 Light Tier Preflight

Admission is a deterministic pre-tool decision. The canonical visible preflight format is defined only in root `AGENTS.md`. Do not duplicate, shorten, reorder, or partially emit it here or elsewhere.

## New Work Item vs continuation

A response matching the active Work Item's saved `Expected User Response` continues that Work Item. Any other project-development instruction starts a New Work Item.

Do not scan state/audit or call any tool merely to obtain a Work Item ID/timestamp before preflight. Use `PENDING-ID` when necessary and resolve the real ID after FAST admission or after GATED confirmation.

## Pre-tool invariant

For every New Work Item:
1. classify from the user request + already-known session facts only;
2. emit the complete canonical 8-line preflight from `AGENTS.md` as the first visible assistant content;
3. self-check all fields/order/consistency;
4. if incomplete or inconsistent, STOP and re-emit it;
5. only then may FAST use project tools, or GATED wait for exact `continuar`.

Before a valid preflight is visible, all repository/file read/search/list/grep, shell, edit/write, tests/builds, subagents/workflows, web, database/Supabase/API/cloud/Git/deploy/external actions are forbidden.

## Required Tier

AI-DLC chooses the tier; never ask the user to choose it.

- ECONOMIC: isolated, straightforward, repetitive, documentation-heavy, low-risk work.
- DEVELOPMENT: normal repository-aware implementation, debugging, refactoring, integration, UI/API/database-aware work, and tests.
- PREMIUM: unusually complex/high-risk architecture, migrations, security-critical work, difficult cross-service debugging, large risky refactors, or justified escalation.

If request-only classification is uncertain, choose DEVELOPMENT rather than doing repository discovery solely to classify.

For composite requests, classify each concern as IMPLEMENT, DESIGN, RECOMMEND, or DEFER using only the request text. RECOMMEND and DEFER concerns do not expand implementation scope by default and do not raise Required Tier unless explicitly part of the requested implementation.

## Complexity and validation

- TRIVIAL -> MANUAL-FIRST
- STANDARD -> TARGETED
- COMPLEX -> COMPREHENSIVE

Complexity controls ceremony/validation; Tier controls model capability/cost class.

## Session Tier

Session Tier is ephemeral and never loaded from project state as execution authority. A new conversation/environment starts UNKNOWN.

It becomes reliable only when:
- the user explicitly states the active logical tier in this session; or
- exact `continuar` confirms a GATED preflight.

For CONFIRM, UPGRADE, or DOWNGRADE, exact `continuar` means the user has selected a configuration mapped to Required Tier; set Session Tier exactly to Required Tier for this session only.

Invalidate Session Tier to UNKNOWN after a known out-of-band model/reasoning/environment change or loss of confidence after switching/resuming/compaction.

## Exact Tier Match

| Session Tier | Required Tier | Tier Action | Mode |
|---|---|---|---|
| UNKNOWN | any | CONFIRM | GATED |
| ECONOMIC | ECONOMIC | NONE | FAST if risk allows |
| ECONOMIC | DEVELOPMENT/PREMIUM | UPGRADE | GATED |
| DEVELOPMENT | DEVELOPMENT | NONE | FAST if risk allows |
| DEVELOPMENT | ECONOMIC | DOWNGRADE | GATED |
| DEVELOPMENT | PREMIUM | UPGRADE | GATED |
| PREMIUM | PREMIUM | NONE | FAST if risk allows |
| PREMIUM | ECONOMIC/DEVELOPMENT | DOWNGRADE | GATED |

FAST requires all: reliable exact tier match, TRIVIAL/STANDARD, no high-impact/destructive/external mutation boundary, and no unresolved user decision.

GATED applies when Session Tier is UNKNOWN/different, complexity is COMPLEX, or the work crosses database/Supabase mutation, migration, deploy, cloud/IAM/secrets, destructive action, dependency/platform change, or a genuine approval boundary.

If tiers match but another risk/approval gate applies, use `Tier Action: NONE` with `Mode: GATED`.

## Concrete model policy

Do not recommend concrete model names in the normal preflight. Only provide Required Tier / Required Capability.

The user may choose the concrete model externally. AI-DLC should not maintain provider-specific model maps.

## Gate behavior

For GATED, the canonical status block from `AGENTS.md` is mandatory and then execution stops. Exact `continuar` confirms capability/approval; it does not let the user choose the tier because AI-DLC already chose Required Tier.

For FAST, proceed immediately only after the complete visible preflight.

## Traceability without admission churn

Do not write state/audit just to render preflight.

- FAST: create/update the Work Item record after preflight, preferably grouped with the first meaningful checkpoint.
- GATED: after `continuar`, create the Work Item record and compact state in one startup checkpoint.
- Store the complete raw request exactly once in `aidlc-docs/work-items/<WI>.md`; `audit.md` references it instead of duplicating it.
- Never persist Session Tier as execution authority.
