# Changelog

Todos los cambios notables de **Home AI OS** se documentarán en este archivo siguiendo el formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-25
### Added
- Infraestructura Docker Compose (`infrastructure/compose.yaml`) con redes `homeai_edge` y `homeai_internal`, imágenes fijadas (sin `:latest`), healthchecks, `restart: unless-stopped`, límites de RAM para perfil 8 GB y sin montar `/var/run/docker.sock`.
- Servicios esenciales: `caddy`, `homeassistant`, `mosquitto` (`allow_anonymous false`) y `nodered`.
- Perfiles opcionales: `ai` (`ollama` vacío sin modelos), `monitoring` (`prometheus`/`grafana`) y `protocols` (`zigbee2mqtt`).
- Configuraciones `infrastructure/caddy/Caddyfile`, `infrastructure/mosquitto/mosquitto.conf` e `infrastructure/.env.example`.
- Scripts idempotentes `installer/install-docker.sh` (Debian 13 `trixie`) e `installer/deploy-stack.sh` (genera credenciales aleatorias de Mosquitto sin contraseñas fijas).
- Pruebas unitarias `tests/unit/test_stage03_infrastructure.py`, cobertura `shellcheck` ampliada en `.github/workflows/ci.yml` y trazabilidad en `aidlc-docs/work-items/WI-003.md`.

## [0.0.2] - 2026-12-25
### Added
- Plantillas APT Debian 13 (`trixie`): `installer/apt/sources.list.trixie`, `packages-base.txt` (minimal sin escritorio) y `packages-kiosk.txt` (opcional).
- Configuraciones de red, firewall y perfiles: `installer/config/avahi/homeai.service`, `installer/config/nftables/homeai.nft`, `installer/config/profiles/server.conf` y `kiosk.conf`.
- Unidad `installer/systemd/homeai-baseline.service`.
- Script idempotente `installer/base-system.sh` con guarda Debian 13 (`trixie`), `--dry-run`, `--profile server|kiosk`, `--locale`, `--timezone` y `--hostname`.
- Script de medición base `maintenance/measure-baseline.sh` (texto y `--json`) con fórmula de presupuesto IA `B = max(0, min(0.45*R, R-S-M))`.
- Suite unitaria `tests/unit/test_stage02_base_system.py` y validación `shellcheck` en `.github/workflows/ci.yml`.
- Trazabilidad en `aidlc-docs/work-items/WI-002.md` y actualización de evidencia del host de desarrollo en `WI-001.md`.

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
