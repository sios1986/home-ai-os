# Production Debug Budget - v11.4

Apply to production/deployed/integration debugging: Supabase/database/serverless/cloud functions, auth/JWT, uploads/storage, external APIs/AI providers, quotas/rate limits/timeouts, deploy verification.

## Chain

failure evidence -> implicated layer -> smallest safe fix -> distinct prerequisite checks -> deploy/package when required -> one representative real E2E by default -> PASS -> STOP -> completion gate.

Do not run a second E2E for reassurance. A second E2E is allowed only when runtime code/config changed, first run was ambiguous/partial, a distinct risk requires a different path, a transient retry is needed, or the user explicitly asks.

External provider calls are scarce evidence. Use the minimum real calls needed to prove the changed production path. Deterministic 4xx/config/auth/schema failures receive zero blind retries.
