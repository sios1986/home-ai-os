# Evidence Budget - v11.4

Select the smallest non-overlapping evidence set that covers the actual risks.

Evidence ladder:
1. Manual observable evidence for visual/UI behavior.
2. Static/compile evidence for syntax/type/package risk.
3. Targeted automated behavior evidence.
4. Representative end-to-end evidence.
5. Broad regression evidence only for COMPLEX/release/security/migration risk or explicit approval.

A stronger PASS may subsume weaker checks for the same claim. Representative E2E PASS is the final evidence boundary for the changed runtime path unless code/config changed or a distinct named risk remains.

For STANDARD external/integration work, default ceiling is up to 1 prerequisite targeted/static validation plus 1 representative E2E verification.

Transient external verification failure gets at most 1 agent-driven retry by default. After that, record BLOCKED_EXTERNAL instead of looping.

After final PASS/MANUAL_PASS, evaluate completion-gate before marking COMPLETE.

## MCP evidence

A targeted MCP result may be authoritative evidence for the external system it queries, but does not automatically prove end-user application behavior. Apply `common/adaptive-mcp-selection.md`; avoid duplicating the same evidence through MCP and another tool.
