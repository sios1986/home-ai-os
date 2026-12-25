# Progreso — Home AI OS

Registro oficial por etapa (responsable, estado, evidencia, incidencias y fecha de aceptación). Complementa la trazabilidad por Work Item en `aidlc-docs/`.

## Inventario del entorno de desarrollo (2026-12-25)
- **Equipo de desarrollo:** Pop!\_OS 24.04 LTS (`noble`), Intel Core i5-1135G7 (8 hilos, VMX activo, `/dev/kvm` disponible), 23 GiB RAM (~8.6 GiB libres durante inventario), 346 GB libres en `/`.
- **Herramientas verificadas:** `git 2.43.0`, `python3 3.12.3` (`venv` OK), `node v18.19.1`, `npm 9.2.0`.
- **Pendientes opcionales/sistema en host de desarrollo:** `docker` + `docker compose`, `python3-pip`, y (opcional) `qemu-kvm`/`libvirt`/`virt-manager` (script preparado en `installer/dev-setup.sh`).
- **Equipo de pruebas de ISO:** equipo separado del usuario (ISO objetivo: Debian 13 `amd64` `netinst`).

## Seguimiento por etapa

| Etapa | Versión | Estado | Responsable | Evidencia / Work Item | Incidencias | Fecha |
|---|---|---|---|---|---|---|
| 01 — Entorno de desarrollo | `0.0.1` | Implementado (pendiente verificación manual del usuario) | Agente + Usuario | `aidlc-docs/work-items/WI-001.md` | Falta instalar Docker/`pip3` en host y descargar ISO Debian 13 en equipo de pruebas | 2026-12-25 |
| 02 — Sistema base | `0.0.2` | Pendiente | — | — | — | — |
| 03 — Infraestructura Docker | `0.1.0` | Pendiente | — | — | — | — |
