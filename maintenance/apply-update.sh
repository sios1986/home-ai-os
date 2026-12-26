#!/usr/bin/env bash
# Home AI OS — Stage 14: Safe signed update & rollback helper
#
# Usage:
#   ./maintenance/apply-update.sh --dry-run [options]
#   ./maintenance/apply-update.sh --apply --manifest <file> --sig <file> --pubkey <file> [--healthcheck-url <url>]
#   ./maintenance/apply-update.sh --rollback <snapshot_dir>
#
# Options:
#   --dry-run                Preview actions without modifying state (default)
#   --apply                  Verify signature & apply update after pre-backup
#   --manifest <path>        Update manifest JSON file
#   --sig <path>             Base64 Ed25519 signature file
#   --pubkey <path>          Trusted Ed25519 public key PEM file
#   --env-file <path>        Docker Compose env file (default: infrastructure/.env.example)
#   --healthcheck-url <url>  Health endpoint to probe (default: http://127.0.0.1:8080/api/v1/healthz)
#   --rollback <dir>         Restore metadata from a pre-update snapshot directory
#   -h, --help               Show this help message

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PY_BIN="${REPO_ROOT}/core/.venv/bin/python"
if [ ! -x "$PY_BIN" ]; then
  PY_BIN="python3"
fi

MODE="dry-run"
MANIFEST=""
SIG_FILE=""
PUBKEY_FILE=""
ENV_FILE="${REPO_ROOT}/infrastructure/.env.example"
HEALTH_URL="http://127.0.0.1:8080/api/v1/healthz"
ROLLBACK_DIR=""

usage() {
  sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply) MODE="apply"; shift ;;
    --manifest) MANIFEST="${2:-}"; shift 2 ;;
    --sig) SIG_FILE="${2:-}"; shift 2 ;;
    --pubkey) PUBKEY_FILE="${2:-}"; shift 2 ;;
    --env-file) ENV_FILE="${2:-}"; shift 2 ;;
    --healthcheck-url) HEALTH_URL="${2:-}"; shift 2 ;;
    --rollback) MODE="rollback"; ROLLBACK_DIR="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

echo "=== Home AI OS — Update Helper (${MODE}) ==="

if [ "$MODE" = "rollback" ]; then
  if [ -z "$ROLLBACK_DIR" ] || [ ! -d "$ROLLBACK_DIR" ]; then
    echo "ERROR: Valid --rollback directory required." >&2
    exit 2
  fi
  if [ -f "${ROLLBACK_DIR}/state.json" ]; then
    echo "Snapshot metadata found at ${ROLLBACK_DIR}/state.json"
    cat "${ROLLBACK_DIR}/state.json"
  fi
  echo "Restore SQLite snapshot and re-run healthcheck at ${HEALTH_URL} after operator review."
  exit 0
fi

if [ "$MODE" = "dry-run" ]; then
  echo "[DRY-RUN] Manifest:    ${MANIFEST:-'(none provided)'}"
  echo "[DRY-RUN] Signature:   ${SIG_FILE:-'(none provided)'}"
  echo "[DRY-RUN] Public key:  ${PUBKEY_FILE:-'(none provided)'}"
  echo "[DRY-RUN] Env file:    ${ENV_FILE}"
  echo "[DRY-RUN] Healthcheck: ${HEALTH_URL}"
  if [ -n "$MANIFEST" ] && [ -n "$SIG_FILE" ] && [ -n "$PUBKEY_FILE" ]; then
    PYTHONPATH="$REPO_ROOT" "$PY_BIN" - "$MANIFEST" "$SIG_FILE" "$PUBKEY_FILE" <<'PYEOF'
import json, sys
from pathlib import Path
from updates.manifest import load_trusted_public_keys, validate_manifest, verify_manifest_signature
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
m = validate_manifest(data)
sig = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
keys = load_trusted_public_keys(Path(sys.argv[3]))
ok = verify_manifest_signature(data, sig, keys)
print(f"[DRY-RUN] Release {m.release_id} ({m.kind} {m.version}, {m.channel}) signature_valid={ok}")
sys.exit(0 if ok else 3)
PYEOF
  fi
  exit 0
fi

if [ -z "$MANIFEST" ] || [ -z "$SIG_FILE" ] || [ -z "$PUBKEY_FILE" ]; then
  echo "ERROR: --apply requires --manifest, --sig, and --pubkey." >&2
  exit 2
fi

PYTHONPATH="$REPO_ROOT" "$PY_BIN" - "$MANIFEST" "$SIG_FILE" "$PUBKEY_FILE" <<'PYEOF'
import json, sys
from pathlib import Path
from updates.manifest import load_trusted_public_keys, validate_manifest, verify_manifest_signature
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
m = validate_manifest(data)
sig = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
keys = load_trusted_public_keys(Path(sys.argv[3]))
if not verify_manifest_signature(data, sig, keys):
    print("ERROR: Invalid Ed25519 manifest signature.", file=sys.stderr)
    sys.exit(3)
print(f"Signature verified for {m.release_id} ({m.version}, {m.channel}).")
PYEOF

echo "Checking Compose configuration..."
docker compose -f "${REPO_ROOT}/infrastructure/compose.yaml" --env-file "$ENV_FILE" config --quiet
echo "Run pre-update backup and apply through /api/v1/updates/apply or operator pipeline."
echo "Healthcheck target: ${HEALTH_URL}"
