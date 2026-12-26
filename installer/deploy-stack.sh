#!/usr/bin/env bash
# Home AI OS — Stage 03: Idempotent Docker Compose stack deploy helper
#
# Usage:
#   ./installer/deploy-stack.sh --dry-run [options]
#   ./installer/deploy-stack.sh [options]
#
# Options:
#   --env-file <path>   Path to runtime env file (default: infrastructure/.env.example)
#   --profile <name>    Enable optional Compose profile (ai, monitoring, protocols) [repeatable]
#   --config-only       Validate Compose config and exit without starting containers
#   --dry-run           Print planned actions without creating directories or starting containers
#   -h, --help          Show this help message
#
# Never stores hardcoded passwords; generates Mosquitto credentials on demand when missing.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${REPO_ROOT}/infrastructure/compose.yaml"
ENV_FILE="${REPO_ROOT}/infrastructure/.env.example"
DRY_RUN=0
CONFIG_ONLY=0
PROFILES=()

usage() {
  sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --env-file)
      ENV_FILE="${2:-}"
      shift 2
      ;;
    --profile)
      PROFILES+=("${2:-}")
      shift 2
      ;;
    --config-only)
      CONFIG_ONLY=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [ ! -f "$COMPOSE_FILE" ]; then
  echo "ERROR: Missing compose file: $COMPOSE_FILE" >&2
  exit 1
fi
if [ ! -f "$ENV_FILE" ]; then
  echo "ERROR: Missing env file: $ENV_FILE" >&2
  exit 1
fi

COMPOSE_ARGS=(-f "$COMPOSE_FILE" --env-file "$ENV_FILE")
for prof in "${PROFILES[@]}"; do
  case "$prof" in
    ai|monitoring|protocols)
      COMPOSE_ARGS+=(--profile "$prof")
      ;;
    *)
      echo "ERROR: Unsupported profile '$prof' (allowed: ai, monitoring, protocols)." >&2
      exit 2
      ;;
  esac
done

# Read HOMEAI_DATA_DIR safely without sourcing arbitrary code
DATA_DIR="$(grep -E '^HOMEAI_DATA_DIR=' "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)"
DATA_DIR="${DATA_DIR:-/var/lib/homeai}"

echo "=== Home AI OS — Stack Deploy Helper ==="
echo "Compose:  ${COMPOSE_FILE}"
echo "Env file: ${ENV_FILE}"
echo "Data dir: ${DATA_DIR}"
echo "Profiles: ${PROFILES[*]:-(essential only)}"
echo "Dry-run:  ${DRY_RUN}"

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[DRY-RUN] Validate: docker compose ${COMPOSE_ARGS[*]} config --quiet"
  if [ "$CONFIG_ONLY" -eq 0 ]; then
    echo "[DRY-RUN] Ensure persistent directories under ${DATA_DIR}/"
    echo "[DRY-RUN] Ensure Mosquitto passwd file exists at ${DATA_DIR}/mosquitto/config/passwd"
    echo "[DRY-RUN] Start stack: docker compose ${COMPOSE_ARGS[*]} up -d"
    echo "[DRY-RUN] Check status: docker compose ${COMPOSE_ARGS[*]} ps"
  fi
  echo "Done."
  exit 0
fi

docker compose "${COMPOSE_ARGS[@]}" config --quiet
echo "[OK] Docker Compose configuration valid."

if [ "$CONFIG_ONLY" -eq 1 ]; then
  exit 0
fi

for sub in backups caddy/data caddy/config core homeassistant mosquitto/config mosquitto/data nodered ollama updates; do
  mkdir -p "${DATA_DIR}/${sub}"
done

PASSWD_FILE="${DATA_DIR}/mosquitto/config/passwd"
if [ ! -f "$PASSWD_FILE" ]; then
  echo "Generating initial Mosquitto credentials at ${PASSWD_FILE}..."
  MQTT_USER="homeai"
  MQTT_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
  CREDS_FILE="${DATA_DIR}/mosquitto/config/initial-credentials.env"
  umask 077
  printf 'MQTT_USERNAME=%s\nMQTT_PASSWORD=%s\n' "$MQTT_USER" "$MQTT_PASS" > "$CREDS_FILE"
  docker run --rm -v "${DATA_DIR}/mosquitto/config:/mosquitto/config" eclipse-mosquitto:2 \
    mosquitto_passwd -b -c /mosquitto/config/passwd "$MQTT_USER" "$MQTT_PASS"
  echo "[OK] Mosquitto credentials stored in ${CREDS_FILE} (mode 0600)."
fi

# Ensure container runtime users can access their bind-mounted data (idempotent)
chown -R 1000:1000 "${DATA_DIR}/backups" "${DATA_DIR}/core" "${DATA_DIR}/nodered" "${DATA_DIR}/updates"
chown -R 1883:1883 "${DATA_DIR}/mosquitto/data"
chown 1883:1883 "$PASSWD_FILE"
chmod 0640 "$PASSWD_FILE"

# Seed Home Assistant config BEFORE first boot so HA 2026.8+ imports trusted_proxies into .storage/http
HA_CONFIG="${DATA_DIR}/homeassistant/configuration.yaml"
HA_TEMPLATE="${REPO_ROOT}/infrastructure/homeassistant/configuration.yaml"
if [ ! -f "$HA_CONFIG" ] && [ -f "$HA_TEMPLATE" ]; then
  cp "$HA_TEMPLATE" "$HA_CONFIG"
  echo "[OK] Seeded ${HA_CONFIG} with trusted_proxies for Caddy."
elif [ -f "$HA_CONFIG" ] && ! grep -q "use_x_forwarded_for:" "$HA_CONFIG"; then
  cat >> "$HA_CONFIG" <<'EOF'

http:
  use_x_forwarded_for: true
  trusted_proxies:
    - 172.16.0.0/12
    - 192.168.0.0/16
    - 10.0.0.0/8
    - 127.0.0.1
EOF
  echo "[OK] Added trusted_proxies for Caddy in ${HA_CONFIG}."
fi

docker compose "${COMPOSE_ARGS[@]}" up -d
docker compose "${COMPOSE_ARGS[@]}" ps
echo "Done."
