# AI-DLC Audit Log

| WI | Date | Status | Summary | Reference |
|---|---|---|---|---|
| WI-001 | 2026-12-25 | IMPLEMENTED_PENDING_VALIDATION | Etapa 01 (v0.0.1): repo structure, AI-DLC v11.4, rules, docs, `dev-setup.sh` (`MANUAL_PASS` dev tools); ISO install deferred | `aidlc-docs/work-items/WI-001.md` |
| WI-002 | 2026-12-25 | IMPLEMENTED_PENDING_VALIDATION | Etapa 02 (v0.0.2): Debian 13 APT/Avahi/nftables/systemd/profiles, `base-system.sh`, `measure-baseline.sh`, tests | `aidlc-docs/work-items/WI-002.md` |
| WI-003 | 2026-12-25 | COMPLETE | Etapa 03 (v0.1.0): Docker Compose stack verified live (`caddy`, `homeassistant`, `nodered` healthy; `mosquitto` Up; `/healthz` OK); tags & perms fixed (`b7d62a0`, `51927af`) | `aidlc-docs/work-items/WI-003.md` |
| WI-004 | 2026-12-25 | COMPLETE | Etapa 04 (v0.2.0): FastAPI Core, SQLite migrations, scrypt/RBAC/Fernet secrets, allowlisted agent, HA/MQTT/Ollama adapters, audit log, Compose/Caddy wiring; 27/27 tests PASS; live Docker/Caddy `/api/v1/healthz` 200 OK; fixed audit rollback and UID 1000:1000 bind-mount | `aidlc-docs/work-items/WI-004.md` |
| WI-005 | 2026-12-25 | COMPLETE | Etapa 05 (v0.2.1): stdlib hardware detector/profiles/pressure/CLI, Core `/api/v1/hardware/*`, migration `002_hardware_samples`, header dedup, 34/34 tests PASS; live Docker/Caddy `/api/v1/healthz` 200 OK `0.2.1` | `aidlc-docs/work-items/WI-005.md` |
| WI-006 | 2026-12-25 | COMPLETE | Etapa 06 (v0.3.0): setup wizard API + migration `003_setup_state`, React/TS/Tailwind mobile-first wizard served by Caddy at `/setup/`, 37/37 tests PASS, `dist/` built; live UI screenshot and `/api/v1/setup/status` 200 OK `0.3.0` | `aidlc-docs/work-items/WI-006.md` |
| WI-007 | 2026-12-25 | COMPLETE | Etapa 07 (v0.4.0): Model Manager catalog/filters/8GB RAM guard, expanded Ollama adapter, migration `004_model_manager`, `/api/v1/models/*` API, rollback/unload/safe import, 42/42 tests PASS; live Docker/Caddy `0.4.0` 200 OK & `/api/v1/models/status` 401 gate | `aidlc-docs/work-items/WI-007.md` |
| WI-008 | 2026-12-25 | IMPLEMENTED_PENDING_VALIDATION | Etapa 08 (v0.4.1): configurable external/remote AI providers (zero hardcoded URLs), SSRF guard, header allowlist, Fernet keys, cloud privacy opt-in, daily quotas, fallback router, 46/46 tests PASS; pending live Docker `0.4.1` rebuild | `aidlc-docs/work-items/WI-008.md` |
