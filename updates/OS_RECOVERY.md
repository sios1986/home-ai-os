# Estrategia de recuperación del sistema operativo — Home AI OS

Este documento define el procedimiento de recuperación del SO **Debian 13 ("Trixie")** ante fallos de actualización de kernel, red o contenedores. `homeai-core` **nunca** monta `/var/run/docker.sock` ni modifica particiones del host.

> [!IMPORTANT]
> No ejecutar procedimientos destructivos de disco en la **Lenovo Yoga 370** antes de la Etapa 16 (`1.0.0`).

## 1. Capas de recuperación

| Capa | Mecanismo | Evidencia / Herramienta |
|---|---|---|
| Catálogos (`intelligence`, `integrations`) | Copia `<kind>.prev.json` + reemplazo atómico `os.replace` | `POST /api/v1/updates/{id}/rollback` |
| Datos y configuración de Core | Snapshot SQLite consistente pre-actualización + `.haosbackup` cifrado (PBKDF2 + Fernet) | `/var/backups/homeai/update-snapshots/` y `core/app/api/recovery.py` |
| Contenedores Docker | Etiquetas SemVer fijas (nunca `:latest`) y Compose previo | `maintenance/apply-update.sh --rollback <dir>` |
| Red / Firewall | Reversión temporizada automática sin confirmación | `security/network-rollback.sh --dry-run / --apply / --confirm` |
| Kernel / Debian 13 (UEFI) | Conservar al menos **2 kernels instalados** en GRUB + entrada de rescate | Menú UEFI/GRUB (`Advanced options for Debian GNU/Linux`) |

## 2. Flujo de actualización segura

1. Validar firma **Ed25519** del manifiesto y digests **SHA-256** de artefactos.
2. Comprobar canal (`stable` / `beta`), SemVer, arquitectura, RAM y espacio libre (+256 MiB de margen).
3. Generar respaldo consistente en `/var/backups/homeai/` (y copia cifrada `.haosbackup` con contraseña del administrador).
4. Aplicar migraciones idempotentes (`schema_migrations`) y actualizar servicios dentro de la ventana de mantenimiento.
5. Ejecutar healthchecks (`/api/v1/healthz`, SQLite y servicios esenciales).
6. Si cualquier healthcheck falla, **revertir automáticamente** al snapshot y versión previa y registrar en `audit_log`.

## 3. Recuperación de emergencia ante fallo de arranque

1. Reiniciar el equipo y seleccionar en **GRUB → Advanced options** el kernel anterior estable.
2. Si la red quedó inaccesible tras un cambio, esperar el temporizador de `security/network-rollback.sh` o ejecutar desde consola física:
   ```bash
   sudo ./security/network-rollback.sh --rollback
   ```
3. Verificar contenedores y salud local:
   ```bash
   docker compose -f infrastructure/compose.yaml --env-file /etc/homeai/stack.env ps
   curl -sS http://127.0.0.1/api/v1/healthz
   ```
4. En caso de reinstalación limpia con la ISO (`0.9.0`), restaurar el último `.haosbackup` cifrado usando la contraseña de respaldo desde `POST /api/v1/recovery/restore`.

## 4. Ventana futura A/B (post-`1.0.0`)

Para lotes comerciales en mini PCs con SSD >= 128 GB se evaluará esquema dual-root (`Btrfs` snapshots o particiones `A/B` con `grub-reboot` de un solo arranque y confirmación automática tras 5 min de healthchecks sanos).
