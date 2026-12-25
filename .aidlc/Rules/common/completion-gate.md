# Completion Gate - v11.4 Strict Manual Completion

## Statuses

Use one of:
- OPEN
- IMPLEMENTED_PENDING_VALIDATION
- BLOCKED_USER_ACTION
- BLOCKED_EXTERNAL
- BLOCKED_DEPENDENCY
- COMPLETE
- CANCELLED

## COMPLETE predicate

A Work Item may be marked COMPLETE only when all are true:
1. all IMPLEMENT scope is finished;
2. required acceptance conditions are satisfied;
3. required validation has PASS / MANUAL_PASS / equivalent strong evidence;
4. no required deploy/migration/configuration step remains pending;
5. no required user action remains pending;
6. no blocking external/dependency condition remains unresolved.

## Manual acceptance classifier

Manual verification is REQUIRED when:
1. the Work Item changes user-visible behavior or interaction that automated evidence did not directly observe;
2. the assistant explicitly says it could not verify that behavior in real browser/device/runtime, or asks the user to verify it;
3. that behavior is part of requested acceptance outcome, not optional polish.

If true:
- record MANUAL_PENDING;
- set Completion Evidence: PENDING;
- use IMPLEMENTED_PENDING_VALIDATION or BLOCKED_USER_ACTION;
- set one Expected User Response;
- do not say COMPLETE.

Optional manual checks must be marked OPTIONAL and do not block completion.

## Output consistency

If final text says any required item is unverified/pending/user-check-needed and status is COMPLETE, the output is invalid. Change status to pending/blocked. This check uses zero tools.
