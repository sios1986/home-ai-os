# Work Item Profiles - v11.4

## TRIVIAL

Narrow, obvious, low-risk, usually 1-3 related files, no data contract/platform/security boundary. Use compact Work Item record, MANUAL-FIRST validation, and minimal artifact updates.

## STANDARD

Normal feature/bug/refactor requiring repository context or several related files. Use adaptive stages, targeted discovery, TARGETED validation, and only affected durable artifacts. Composite STANDARD requests normally remain one Work Item with one grouped plan, one grouped validation sequence, and one close-out.

## COMPLEX

Architecture, security, migration, cross-service, large risky, highly ambiguous, or high-impact work. Use full useful AI-DLC depth, risk-driven validation, and explicit gates where needed.

Load related common rules only when triggered. Do not load every rule for every Work Item.


When external live-system access is actually needed, load `common/adaptive-mcp-selection.md`; otherwise do not add MCP discovery or overhead.
