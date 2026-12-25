# Developer Handoff — Home AI OS

## Key Cross-Work-Item Facts
- **Repository:** `/home/sios/ProyectosOsvninnova/HomeAI-OS` (branch `main`).
- **Methodology:** AI-DLC v11.4 Adaptive MCP Selection (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.agents/`, `.aidlc/`). Keep AI-DLC files clean; only a trailing link section was added to `AGENTS.md` pointing to `.agents/rules/home-ai-os.md`.
- **Project Domain Rules:** `.agents/rules/home-ai-os.md` (mirrored in `.cursor/rules/home-ai-os.mdc`). These complement and never override AI-DLC v11.4.
- **Durable Traceability:** `aidlc-docs/` is intentionally tracked in Git.
- **Environments:**
  - Development host: Pop!\_OS 24.04 LTS (`noble`), i5-1135G7, VMX + `/dev/kvm` active, 23 GiB RAM (~8.6 GiB free during initial inventory), 346 GB free disk.
  - ISO test host: separate machine owned by the user. Target base ISO: Debian 13 ("Trixie") `amd64` `netinst`.
  - Prototype hardware (Stage 16 only): Lenovo Yoga 370 — **do not modify its disk** during earlier stages.
- **Hard Guardrails:** No secrets/fixed provider URLs in repo, no LLM models in ISO (`models/` stays empty), 8 GB RAM baseline with domotics priority, no Docker socket exposed to frontend.
- **Dev Tool Helper:** `installer/dev-setup.sh` (`--check`, default Docker+Compose+pip/venv, optional `--with-kvm`).
