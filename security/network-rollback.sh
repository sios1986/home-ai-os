#!/usr/bin/env bash
# Home AI OS — Stage 13: Timed network change rollback helper
#
# Usage:
#   ./security/network-rollback.sh --dry-run [--timeout-sec 60]
#   ./security/network-rollback.sh --apply --backup-dir /var/backups/homeai/net [--timeout-sec 60]
#   ./security/network-rollback.sh --confirm
#
# Protects remote administrators from accidental lockout during network changes.

set -euo pipefail

MODE=""
TIMEOUT_SEC=60
BACKUP_DIR="/var/backups/homeai/net"
LOCK_FILE="/run/homeai-net-pending"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run)
      MODE="dry-run"
      shift
      ;;
    --apply)
      MODE="apply"
      shift
      ;;
    --confirm)
      MODE="confirm"
      shift
      ;;
    --timeout-sec)
      TIMEOUT_SEC="${2:-60}"
      shift 2
      ;;
    --backup-dir)
      BACKUP_DIR="${2:-/var/backups/homeai/net}"
      shift 2
      ;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

case "$MODE" in
  dry-run)
    echo "[DRY-RUN] Would snapshot NetworkManager connections to ${BACKUP_DIR}."
    echo "[DRY-RUN] Would schedule automatic rollback after ${TIMEOUT_SEC}s unless --confirm removes ${LOCK_FILE}."
    ;;
  confirm)
    rm -f "$LOCK_FILE"
    echo "[OK] Network change confirmed; pending rollback cancelled."
    ;;
  apply)
    if [ "$(id -u)" -ne 0 ]; then
      echo "ERROR: --apply requires root privileges." >&2
      exit 1
    fi
    mkdir -p "$BACKUP_DIR"
    touch "$LOCK_FILE"
    cp -a /etc/NetworkManager/system-connections/. "$BACKUP_DIR/" 2>/dev/null || true
    (
      sleep "$TIMEOUT_SEC"
      if [ -f "$LOCK_FILE" ]; then
        cp -a "$BACKUP_DIR"/. /etc/NetworkManager/system-connections/ 2>/dev/null || true
        nmcli connection reload || true
        rm -f "$LOCK_FILE"
      fi
    ) >/dev/null 2>&1 &
    echo "[OK] Rollback armed for ${TIMEOUT_SEC}s. Run '--confirm' once connectivity is verified."
    ;;
  *)
    echo "ERROR: Specify one of --dry-run, --apply, or --confirm." >&2
    exit 2
    ;;
esac
