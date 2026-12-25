# Changelog

Todos los cambios notables de **Home AI OS** se documentarán en este archivo siguiendo el formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Semantic Versioning](https://semver.org/).

## [0.0.1] - 2026-12-25
### Added
- Repositorio Git inicializado en rama `main` con la estructura base de directorios de Home AI OS.
- Copia del plan maestro en `documentation/HomeAI-OS-Plan-Completo.md`.
- Metodología **AI-DLC v11.4 Adaptive MCP Selection** integrada intacta (`.aidlc/`, `.agents/`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) con enlace al archivo de reglas de dominio al final de `AGENTS.md`.
- Reglas de dominio no intrusivas en `.agents/rules/home-ai-os.md` y espejo `.cursor/rules/home-ai-os.mdc`.
- Trazabilidad inicial durable en `aidlc-docs/` (`aidlc-state.md`, `developer-handoff.md`, `audit.md`, `work-items/WI-001.md`).
- Documentación fundacional: `README.md`, `ARCHITECTURE.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `SECURITY.md`, `TESTING.md`, `PROGRESS.md`, `CHANGELOG.md`, `models/README.md`, `VERSION`.
- Plantilla sin secretos `templates/env.example` y `.gitignore` configurado para excluir secretos, modelos y artefactos de compilación manteniendo rastreados `.aidlc/`, `.agents/` y `aidlc-docs/`.
- Script idempotente `installer/dev-setup.sh` (`--check`, Docker + Compose + `python3-pip`/`venv`, y `--with-kvm` opcional) para Pop!\_OS / Ubuntu 24.04.
- Workflow de CI inicial `.github/workflows/ci.yml` y suite unitaria inicial `tests/unit/test_repo_structure.py`.
