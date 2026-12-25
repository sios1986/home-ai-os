# Developer Handoff — Home AI OS

## Key Cross-Work-Item Facts
- **Repository:** `/home/sios/ProyectosOsvninnova/home-ai-os` (branch `main`; renamed from `HomeAI-OS` on 2026-12-25).
- **Methodology:** AI-DLC v11.4 Adaptive MCP Selection (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.agents/`, `.aidlc/`). Keep AI-DLC files clean; only a trailing link section was added to `AGENTS.md` pointing to `.agents/rules/home-ai-os.md`.
- **Project Domain Rules:** `.agents/rules/home-ai-os.md` (mirrored in `.cursor/rules/home-ai-os.mdc`). These complement and never override AI-DLC v11.4.
- **Durable Traceability:** `aidlc-docs/` is intentionally tracked in Git.
- **Environments:**
  - Development host: Pop!\_OS 24.04 LTS (`noble`), i5-1135G7, VMX + `/dev/kvm` active, 23 GiB RAM (~8.4 GiB free), 345 GB free disk. Verified tools: `git 2.43.0`, `python3 3.12.3`, `pip3 24.0`, `node v18.19.1`, `npm 9.2.0`, `docker 29.10.2`, `docker compose v5.8.1`. No local VMs used by user preference.
  - ISO test host: separate dedicated physical machine (Debian 13 `amd64` `netinst` install deferred by user).
  - Prototype hardware (Stage 16 final result only): Lenovo Yoga 370 — **do not modify its disk** during earlier stages.
- **Hard Guardrails:** No secrets/fixed provider URLs in repo, no LLM models in ISO (`models/` stays empty), 8 GB RAM baseline with domotics priority, no Docker socket exposed to frontend.
- **Dev Tool Helper:** `installer/dev-setup.sh` (`--check`, default Docker+Compose+pip/venv, optional `--with-kvm`).
