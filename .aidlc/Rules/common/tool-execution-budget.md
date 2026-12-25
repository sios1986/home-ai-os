# Tool / Execution Budget - v11.4

For installation, setup, configuration, scaffolding, and deterministic multi-command work.

## Deterministic batching

1. Probe only minimum environment facts.
2. Build the execution plan before starting.
3. Batch independent safe commands when supported.
4. Do not return to model reasoning between commands when the next action is deterministic.
5. Inspect detailed output only on failure, material warning, or final verification need.
6. Use one final targeted verification.
7. PASS -> STOP.

Do not batch across secrets, destructive operations, migrations, deploys, external mutations, or approval boundaries.

## Close-out batching

After final validation PASS, prefer one final write batch for Work Item/state/audit/handoff. Do not reread freshly written files only to confirm them.

## MCP / external tool execution

When an MCP or equivalent external tool is selected, load `common/adaptive-mcp-selection.md`. Its calls count as normal tool operations. Prefer one directed/batched operation over repeated capability/schema discovery. Do not use both MCP and an equivalent native tool to prove the same fact unless they cover distinct risks.
