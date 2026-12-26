# Progreso — Home AI OS

Registro oficial por etapa (responsable, estado, evidencia, incidencias y fecha de aceptación). Complementa la trazabilidad por Work Item en `aidlc-docs/`.

## Inventario del entorno de desarrollo (2026-12-25)
- **Equipo de desarrollo:** Pop!\_OS 24.04 LTS (`noble`), Intel Core i5-1135G7 (8 hilos, VMX activo, `/dev/kvm` disponible), 23 GiB RAM (~8.6 GiB libres durante inventario), 346 GB libres en `/`.
- **Herramientas verificadas en host de desarrollo (captura 2026-12-25):** `git 2.43.0`, `python3 3.12.3` (`venv` OK), `pip3 24.0`, `node v18.19.1`, `npm 9.2.0`, `docker 29.10.2`, `docker compose v5.8.1`. Sin VMs (`qemu/libvirt/virt-manager` no instalados, según decisión del usuario).
- **Equipo de pruebas de ISO:** equipo físico dedicado del usuario (instalación Debian 13 `amd64` `netinst` diferida).
- **Lenovo Yoga 370:** reservada únicamente para la instalación final (Etapa 16); no modificar su disco antes.

## Seguimiento por etapa

| Etapa | Versión | Estado | Responsable | Evidencia / Work Item | Incidencias | Fecha |
|---|---|---|---|---|---|---|
| 01 — Entorno de desarrollo | `0.0.1` | Host dev validado; ISO diferida | Agente + Usuario | `aidlc-docs/work-items/WI-001.md` | Instalación de ISO Debian 13 diferida al equipo físico de pruebas | 2026-12-25 |
| 02 — Sistema base | `0.0.2` | Implementado (pendiente validación en equipo físico Debian 13) | Agente | `aidlc-docs/work-items/WI-002.md` | Pendiente ejecutar `installer/base-system.sh` y medir RAM/reinicios en Debian 13 físico | 2026-12-25 |
| 03 — Infraestructura Docker | `0.1.0` | Completado (hito `v0.1.0` verificado en vivo) | Agente + Usuario | `aidlc-docs/work-items/WI-003.md` | Hallazgos en vivo (tags Docker Hub y permisos bind-mount + Caddy `/healthz`) corregidos en `b7d62a0` y `51927af` | 2026-12-25 |
| 04 — Home AI Core | `0.2.0` | Completado (27/27 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-004.md` | Corregidos rollback de auditoría `denied` (`services.py`, `auth.py`) y UID/GID `1000:1000` en `core/Dockerfile` + `deploy-stack.sh` | 2026-12-25 |
| 05 — Hardware y recursos | `0.2.1` | Completado (34/34 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-005.md` | CLI real validada en Pop!\_OS (`16gb`, `warning -> throttle_ai` por swap `3.56 GiB`); cabeceras HTTP deduplicadas en vivo | 2026-12-25 |
| 06 — Asistente inicial | `0.3.0` | Completado (37/37 tests OK; verificado en vivo en navegador + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-006.md` | Servido como estáticos por `homeai-caddy` bajo `/setup/` (sin contenedor extra); captura visual OK | 2026-12-25 |
| 07 — Model Manager | `0.4.0` | Completado (42/42 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-007.md` | `models/` vacío; catálogo declarativo, guarda RAM 8 GB, benchmark simulado, rollback, importación segura | 2026-12-25 |
| 08 — IA externa | `0.4.1` | Completado (46/46 tests OK; verificado en vivo en `0.4.2`, commit `341b3a5`) | Agente + Usuario | `aidlc-docs/work-items/WI-008.md` | Sin URLs externas fijas; SSRF guard, claves Fernet, doble opt-in cloud, cuotas y fallback | 2026-12-26 |
| 09 — Conversación y acciones | `0.4.2` | Completado (49/49 tests OK; bilingüe `es`/`en`; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-009.md` | Router determinista `<1s`, `ActionEngine` con verificación real, confirmación 2 pasos (TTL 5 min) y anti-inyección | 2026-12-26 |
| 10 — Integraciones | `0.5.0` | Completado (53/53 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-010.md` | 11 fabricantes + 6 protocolos, notas `es`/`en`, detector USB/radio solo lectura y toggle aislado | 2026-12-26 |
| 11 — Dashboard y tablets | `0.6.0` | Completado (55/55 tests OK; verificado en vivo `/dashboard/`) | Agente + Usuario | `aidlc-docs/work-items/WI-011.md` | Idioma global `es`/`en`, tema gris suave/oscuro, kiosco/PWA, chat 2 pasos, cámaras y panel avanzado; pulido visual premium pendiente en iteración futura | 2026-12-26 |
| 12 — Voz | `0.6.1` | Completado (58/58 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-012.md` | Whisper ligero/Piper declarativos sin modelos en ISO; push-to-talk, retención cero, guarda RAM 8 GB | 2026-12-26 |
| 13 — Seguridad y recuperación | `0.7.0` | Completado (62/62 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-013.md` | Identidad única, backups cifrados PBKDF2+Fernet `.haosbackup`, `factory-reset` seguro, rate limit, `network-rollback.sh` y auditoría de repo limpia | 2026-12-26 |
| 14 — Actualizaciones | `0.8.0` | Completado (67/67 tests OK; verificado en vivo en Docker + Caddy) | Agente + Usuario | `aidlc-docs/work-items/WI-014.md` | Manifiestos Ed25519, canales `stable`/`beta`, compatibilidad/espacio, snapshot previo, migración, healthcheck con auto-rollback, catálogos atómicos, mantenimiento y `OS_RECOVERY.md` | 2026-12-26 |
