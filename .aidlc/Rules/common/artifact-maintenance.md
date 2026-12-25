# Artifact Maintenance - v11.4

Keep durable artifacts useful and compact.

Update:
- Work Item record for the actual work.
- `aidlc-state.md` at open, blocked/pending checkpoint, and close.
- `audit.md` with compact events only.
- `developer-handoff.md` only when future agents need the new cross-Work-Item fact.

Audit terminal/checkpoint events:

```text
WI_COMPLETED WI-### result=<short> validation=<short> artifacts=[paths] follow_up=none
WI_PENDING_VALIDATION WI-### validation=<pending evidence> next=<one action>
WI_BLOCKED WI-### reason=<user|external|dependency> next=<one action>
```

Never emit WI_COMPLETED when Completion Gate is not satisfied.
