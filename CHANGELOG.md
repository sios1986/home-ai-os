# Changelog

Todos los cambios notables de **Home AI OS** se documentarán en este archivo siguiendo el formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Semantic Versioning](https://semver.org/).

## [0.8.0] - 2026-12-26
### Added
- **Subsistema de actualizaciones firmadas (`updates/`):** manifiestos JSON canónicos firmados con **Ed25519** y verificación SHA-256 sin llaves privadas en Git (`manifest.py`), validadores de canal `stable`/`beta`, SemVer, arquitectura, RAM y espacio en disco con margen de 256 MiB más planificador de ventanas de mantenimiento `ZoneInfo` (`checker.py`), actualizador atómico e independiente de catálogos `intelligence`/`integrations` con reversión (`catalog_updater.py`) y guía de recuperación de Debian 13 (`OS_RECOVERY.md`).
- **API y migración `008_updates` (`core/app/api/updates.py`, `core/app/db/migrations.py`):** tablas `update_history` y `maintenance_config`, endpoints `/api/v1/updates/{status,history,maintenance,verify,apply,catalog/apply,{update_id}/rollback}` con *fail-closed* si no hay llaves de confianza, verificación SHA-256 de payload de catálogo, `dry_run: true` por defecto, snapshot SQLite consistente (+ `.haosbackup` opcional), healthcheck con **auto-rollback (`502`)** y RBAC/auditoría.
- **Mantenimiento e infraestructura `0.8.0`:** helper `maintenance/apply-update.sh` (`--dry-run` / `--apply` / `--rollback`), `COPY updates ./updates` en `core/Dockerfile`, montaje `HOMEAI_UPDATES_DIR=/var/lib/homeai/updates` en `infrastructure/compose.yaml` e `installer/deploy-stack.sh`.
- **Pruebas:** `tests/unit/test_stage14_updates.py` (67/67 OK) y trazabilidad en `aidlc-docs/work-items/WI-014.md`.

## [0.7.0] - 2026-12-26
### Added
- **Identidad única y respaldo cifrado portable (`security/`):** generación de identidad única por instancia (`identity.py`), respaldos SQLite consistentes cifrados con PBKDF2-HMAC-SHA256 (390k iteraciones) + Fernet en formato `.haosbackup` con protección contra *path traversal* (`backup.py`), auditoría automatizada de secretos/URLs prohibidas (`audit_repo.py`) y rollback de red con confirmación y *dry-run* (`network-rollback.sh`).
- **Rate limiting y API de recuperación (`core/app/security/rate_limit.py`, `core/app/api/recovery.py`):** limitador de ventana deslizante en `bootstrap`/`login` (`429`), endpoints `/api/v1/recovery/{identity,security-check,backups,backup,restore,factory-reset}` con RBAC `administrador`, pre-respaldo automático y `dry_run: true` por defecto en `factory-reset`.
- **Infraestructura `0.7.0`:** montaje persistente `/var/backups/homeai` (`HOMEAI_BACKUPS_DIR`) en `infrastructure/compose.yaml`, `installer/deploy-stack.sh` y empaquetado de `security/` en `core/Dockerfile`.
- **Pruebas:** `tests/unit/test_stage13_security.py` (62/62 OK) y trazabilidad en `aidlc-docs/work-items/WI-013.md`.

## [0.6.1] - 2026-12-26
### Added
- **Subsistema de voz opcional (`intelligence/voice.py`):** perfiles declarativos Whisper ligero (STT) y Piper (TTS) sin pesos en Git/ISO, `MockVoiceBackend` y `HttpVoiceBackend`, límite de clip (`5 MB`), guarda de RAM para perfil 8 GB y política de retención cero (`retain_audio: false`).
- **API de voz push-to-talk (`core/app/api/voice.py`):** `/api/v1/voice/{status,config,command}` sincronizado con idioma global `es`/`en`, pipeline STT → `IntentRouter`/`ActionEngine` → TTS WAV, `wake_word_enabled: false` por defecto, RBAC y auditoría.
- **Pruebas:** `tests/unit/test_stage12_voice.py` (58/58 OK) y trazabilidad en `aidlc-docs/work-items/WI-012.md`.

## [0.6.0] - 2026-12-26
### Added
- **Dashboard unificado y PWA (`frontend/src/Dashboard.tsx`, `i18n.ts`, `public/manifest.webmanifest`):** identidad OSVN INNOVA en gris pizarra suave (`#D8E0E8`) + tema oscuro opcional, modo kiosco (fullscreen), habitaciones/escenas en tiempo real (*polling* 5 s), chat seguro con confirmación de 2 pasos, sección de cámaras compatibles ONVIF/RTSP, panel avanzado protegido por roles y enlaces a Home Assistant (`/`) y Node-RED (`/nodered/`).
- **Idioma global sincronizado (`es`/`en`):** `PUT /api/v1/settings/global/language`, reflejado públicamente en `GET /api/v1/setup/status` y enlazado con `setup_state.home.locale` para unificar Setup, Dashboard y Asistente.
- **Acción verificada de tarjetas (`POST /api/v1/assistant/action`):** pasa obligatoriamente por `ActionEngine` (con verificación real y confirmación de 2 pasos en cerraduras).
- **Caddy dual-route:** `/setup/` y `/dashboard/` sirven el mismo `frontend/dist` (`base: "./"`), sin contenedor extra.
- **Pruebas:** `tests/unit/test_stage11_dashboard.py` (55/55 OK) y trazabilidad en `aidlc-docs/work-items/WI-011.md`.

## [0.5.0] - 2026-12-26
### Added
- **Catálogo modular de integraciones (`integrations/`):** 11 fabricantes (`tuya`, `smart_life`, `sonoff`, `tapo`, `shelly`, `hue`, `aqara`, `xiaomi`, `ikea`, `alexa`, `google_home`) y 6 protocolos (`zigbee2mqtt`, `zwave_js`, `matter`, `thread`, `bluetooth`, `onvif_rtsp`) con notas bilingües `es`/`en`, matriz de compatibilidad (`COMPATIBILITY.md`) y detector de controladores USB/radio de solo lectura (`manager.py`).
- **API y persistencia (`core/app/api/catalog_integrations.py`, migración `007_integrations`):** `/api/v1/catalog/integrations` (filtros, `/controllers`, `/{id}/enable`, `/{id}/disable`) con validación de hardware/RAM, RBAC y auditoría sin exponer `/var/run/docker.sock`.
- **Pruebas:** `tests/unit/test_stage10_integrations.py` (53/53 OK) y trazabilidad en `aidlc-docs/work-items/WI-010.md`.

## [0.4.2] - 2026-12-25
### Added
- **Router de intenciones bilingüe `es`/`en` (`intelligence/intent_router.py`):** comandos deterministas locales (`< 1 s`, sin LLM), sinónimos/habitaciones en español e inglés, detección de ambigüedad, contexto acotado (`trim_history`) y filtro contra *prompt injection*.
- **Motor seguro de acciones (`core/app/actions/`):** único punto autorizado para ejecutar acciones domóticas (`ActionEngine`), verificación real post-acción (`get_state`, sin inventar resultados), `SimulatedDomoticsBackend` para desarrollo seguro y `HomeAssistantDomoticsBackend` REST/Assist.
- **API de asistente y confirmaciones (`core/app/api/assistant.py`, migración `006_assistant_actions`):** `/api/v1/assistant/{entities,history,message,confirm}` con idioma tomado de `setup_state.home.locale` o parámetro `language` (`es`/`en`), tokens de confirmación de un solo uso (TTL 5 min, atados al usuario) para acciones sensibles (`lock`, `unlock`, `turn_off_all`) y auditoría completa.
- **Adaptador Home Assistant ampliado (`core/app/integrations/homeassistant.py`):** `list_states`, `get_state`, `call_service` y `process_conversation` (Assist).
- **Pruebas:** `tests/unit/test_stage09_assistant.py` (49/49 OK) y trazabilidad en `aidlc-docs/work-items/WI-009.md`.

## [0.4.1] - 2026-12-25
### Added
- **Proveedores externos configurables (`intelligence/providers.py`):** contrato unificado y adaptadores `openai`, `gemini`, `anthropic`, `openai_compatible` y `remote_ollama` sin URLs externas fijas, lista blanca de cabeceras, protección SSRF y router de *fallback* por prioridad.
- **API y persistencia (`core/app/api/providers.py`, migración `005_ai_providers`):** `/api/v1/providers` (CRUD, `/privacy`, `/{id}/test`, `/generate`), claves cifradas en Fernet, doble opt-in de privacidad cloud (`allow_cloud_data=false` por defecto) y cuotas diarias (`requests_used`/`tokens_used`).
- **Pruebas:** `tests/unit/test_stage08_external_ai.py` (46/46 OK) y trazabilidad en `aidlc-docs/work-items/WI-008.md`.

## [0.4.0] - 2026-12-25
### Added
- **Model Manager (`intelligence/`):** catálogo declarativo actualizable (`catalog.json`, sin pesos LLM), filtros por licencia/uso comercial/idioma/herramientas/perfil y presupuesto RAM `B`, protección contra *path traversal* en importación offline y benchmark domótico simulado (`model_manager.py`).
- **Adaptador Ollama ampliado (`core/app/integrations/ollama.py`):** `test_connection`, `list_installed`, `pull_model` con progreso y cancelación, `delete_model`, `unload_model` (`keep_alive: 0`), `import_modelfile` y `generate_probe`.
- **API y persistencia (`core/app/api/models.py`, migración `004_model_manager`):** endpoints `/api/v1/models/{status,catalog,pull,jobs,jobs/{id}/cancel,benchmark,activate,rollback,unload,import,{tag}}` con RBAC, guarda de RAM 8 GB y auditoría.
- **Pruebas:** `tests/unit/test_stage07_model_manager.py` (42/42 OK) y trazabilidad en `aidlc-docs/work-items/WI-007.md`.

## [0.3.0] - 2026-12-25
### Added
- **API del Asistente inicial (`core/app/api/setup.py`):** migración idempotente `003_setup_state`, `/api/v1/setup/status` (público sin secretos), `/api/v1/setup/state`, `PUT /api/v1/setup/step/{step_id}` (RBAC `administrador`, cifrado Fernet de tokens HA/IA, omisión explícita de marcas) y `POST /api/v1/setup/complete` (cierre definitivo con `409` en ediciones posteriores).
- **Frontend mobile-first (`frontend/`):** React 18 + TypeScript + Tailwind CSS + Vite con 8 pasos (`bootstrap`, `home`, `network`, `hardware`, `homeassistant`, `ai`, `brands`, `review`), guardado incremental y reanudación de progreso, sin `localStorage` ni URLs externas fijas ni acceso a Docker socket.
- **Integración Caddy/Compose:** ruta `/setup/*` sirviendo estáticos (`frontend/dist`) directamente desde `homeai-caddy` sin contenedor adicional.
- **Pruebas:** `tests/unit/test_stage06_setup.py` (37/37 OK) y trazabilidad en `aidlc-docs/work-items/WI-006.md`.

## [0.2.1] - 2026-12-25
### Added
- **Módulo de hardware (`hardware/`):** detector de solo lectura (`detector.py`: CPU, arquitectura, RAM/swap/PSI, GPU, disco, red, USB, temperatura), perfiles `8gb`/`16gb`/`32gb`/`64gb` con fórmula de presupuesto IA y evaluador de presión con prioridad domótica (`profiles.py`), CLI (`cli.py`) y `README.md` (solo stdlib Python).
- **Integración en Core:** endpoints `/api/v1/hardware/{summary,metrics,profiles,sample,samples}` (`core/app/api/hardware.py`), migración idempotente `002_hardware_samples` (`core/app/db/migrations.py`), `hardware/` empaquetado en `core/Dockerfile` y `build.context: ..` en `infrastructure/compose.yaml`.
- **Pruebas:** `tests/unit/test_stage05_hardware.py` (34/34 OK) y trazabilidad en `aidlc-docs/work-items/WI-005.md`.

### Fixed
- Eliminada la duplicación de cabeceras HTTP de seguridad (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) entre FastAPI y Caddy dejando Caddy como origen único de borde.

## [0.2.0] - 2026-12-25
### Added
- **Home AI Core (`core/`):** aplicación FastAPI (`app/main.py`) con configuración por variables de entorno (`app/config.py`), `Dockerfile` no-root y `requirements.txt` fijados.
- **SQLite + migraciones (`core/app/db/`):** esquema idempotente (`schema_migrations`) con `users`, `sessions`, `settings`, `secrets`, `services`, `audit_log` y `bootstrap_state` más catálogo inicial de servicios.
- **Seguridad y RBAC (`core/app/security/`):** contraseñas con `scrypt`, tokens de sesión opacos (SHA-256 en DB), bootstrap único con `pairing.code`, roles `usuario`/`administrador`/`tecnico` y secretos cifrados en reposo con Fernet.
- **Agente privilegiado (`core/agent/`):** política de lista blanca (`service.list`, `service.status`, `service.restart`, `system.health`) con `MockAgentBackend` por defecto y `HttpAgentBackend` aislado; `homeai-core` nunca monta `/var/run/docker.sock`.
- **Adaptadores (`core/app/integrations/`):** clientes para Home Assistant, Mosquitto (MQTT) y Ollama opcional con degradación limpia.
- **API v1 y auditoría (`core/app/api/`):** endpoints `/api/v1/healthz`, `/auth/*`, `/users`, `/settings`, `/secrets`, `/services`, `/integrations/status`, `/audit` y OpenAPI automático.
- Integración de `core` en `infrastructure/compose.yaml`, `infrastructure/caddy/Caddyfile` (`/api/*`) e `infrastructure/.env.example`.
- Pruebas `tests/unit/test_stage04_core.py`, `core/README.md` y trazabilidad en `aidlc-docs/work-items/WI-004.md`.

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
