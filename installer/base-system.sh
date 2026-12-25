#!/usr/bin/env bash
# Home AI OS — Stage 02: Debian 13 (trixie) idempotent base system provisioner
#
# Usage:
#   ./installer/base-system.sh --dry-run [options]
#   sudo ./installer/base-system.sh [options]
#
# Options:
#   --profile server|kiosk   Deployment profile (default: server)
#   --locale <locale>        System locale UTF-8 (default: es_MX.UTF-8)
#   --timezone <tz>          System timezone (default: America/Mexico_City)
#   --hostname <name>        Target hostname (default: homeai-node)
#   --dry-run                Print planned actions without modifying the system
#   -h, --help               Show this help message
#
# Safety guard: live execution requires root and Debian 13 (trixie).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PROFILE="server"
LOCALE_VALUE="es_MX.UTF-8"
TIMEZONE_VALUE="America/Mexico_City"
HOSTNAME_VALUE="homeai-node"
DRY_RUN=0

usage() {
  sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --profile)
      PROFILE="${2:-}"
      shift 2
      ;;
    --locale)
      LOCALE_VALUE="${2:-}"
      shift 2
      ;;
    --timezone)
      TIMEZONE_VALUE="${2:-}"
      shift 2
      ;;
    --hostname)
      HOSTNAME_VALUE="${2:-}"
      shift 2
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

case "$PROFILE" in
  server|kiosk) ;;
  *)
    echo "ERROR: --profile must be 'server' or 'kiosk' (got '$PROFILE')." >&2
    exit 2
    ;;
esac

if [ -z "$LOCALE_VALUE" ] || [ -z "$TIMEZONE_VALUE" ] || [ -z "$HOSTNAME_VALUE" ]; then
  echo "ERROR: --locale, --timezone, and --hostname must be non-empty." >&2
  exit 2
fi

PROFILE_FILE="${SCRIPT_DIR}/config/profiles/${PROFILE}.conf"
SOURCES_FILE="${SCRIPT_DIR}/apt/sources.list.trixie"
BASE_PKGS_FILE="${SCRIPT_DIR}/apt/packages-base.txt"
KIOSK_PKGS_FILE="${SCRIPT_DIR}/apt/packages-kiosk.txt"
AVAHI_SERVICE_FILE="${SCRIPT_DIR}/config/avahi/homeai.service"
NFT_RULES_FILE="${SCRIPT_DIR}/config/nftables/homeai.nft"
BASELINE_UNIT_FILE="${SCRIPT_DIR}/systemd/homeai-baseline.service"
MEASURE_SCRIPT="${REPO_ROOT}/maintenance/measure-baseline.sh"

for req in \
  "$PROFILE_FILE" \
  "$SOURCES_FILE" \
  "$BASE_PKGS_FILE" \
  "$KIOSK_PKGS_FILE" \
  "$AVAHI_SERVICE_FILE" \
  "$NFT_RULES_FILE" \
  "$BASELINE_UNIT_FILE" \
  "$MEASURE_SCRIPT"; do
  if [ ! -f "$req" ]; then
    echo "ERROR: Missing required asset: $req" >&2
    exit 1
  fi
done

# shellcheck disable=SC1090
. "$PROFILE_FILE"

read_packages() {
  local file="$1"
  grep -Ev '^[[:space:]]*(#|$)' "$file"
}

run_cmd() {
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "[DRY-RUN] $*"
  else
    "$@"
  fi
}

echo "=== Home AI OS — Stage 02 Base System Provisioner ==="
echo "Profile:  ${HOMEAI_PROFILE} (${HOMEAI_DESCRIPTION})"
echo "Locale:   ${LOCALE_VALUE}"
echo "Timezone: ${TIMEZONE_VALUE}"
echo "Hostname: ${HOSTNAME_VALUE}"
echo "Dry-run:  ${DRY_RUN}"

if [ "$DRY_RUN" -eq 0 ]; then
  if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: Live execution requires root (run with sudo)." >&2
    exit 1
  fi
  if [ ! -r /etc/os-release ]; then
    echo "ERROR: Cannot read /etc/os-release." >&2
    exit 1
  fi
  # shellcheck disable=SC1091
  . /etc/os-release
  if [ "${ID:-}" != "debian" ] || [ "${VERSION_CODENAME:-}" != "trixie" ]; then
    echo "ERROR: Refusing live execution on '${PRETTY_NAME:-unknown}'. Only Debian 13 (trixie) is supported." >&2
    exit 1
  fi
fi

echo "[1/7] APT sources (Debian 13 trixie)..."
run_cmd install -m 0644 "$SOURCES_FILE" /etc/apt/sources.list
run_cmd env DEBIAN_FRONTEND=noninteractive apt-get update

echo "[2/7] Base packages..."
mapfile -t BASE_PKGS < <(read_packages "$BASE_PKGS_FILE")
run_cmd env DEBIAN_FRONTEND=noninteractive apt-get install -y "${BASE_PKGS[@]}"

if [ "${HOMEAI_ENABLE_KIOSK}" -eq 1 ]; then
  echo "[2b/7] Optional kiosk packages..."
  mapfile -t KIOSK_PKGS < <(read_packages "$KIOSK_PKGS_FILE")
  run_cmd env DEBIAN_FRONTEND=noninteractive apt-get install -y "${KIOSK_PKGS[@]}"
fi

echo "[3/7] Hostname, locale, and timezone..."
run_cmd hostnamectl set-hostname "$HOSTNAME_VALUE"
if [ "$DRY_RUN" -eq 1 ]; then
  echo "[DRY-RUN] Ensure '${LOCALE_VALUE} UTF-8' enabled in /etc/locale.gen, run locale-gen, update-locale LANG=${LOCALE_VALUE}"
else
  if ! grep -Eq "^${LOCALE_VALUE}[[:space:]]+UTF-8" /etc/locale.gen; then
    if grep -Eq "^#[[:space:]]*${LOCALE_VALUE}[[:space:]]+UTF-8" /etc/locale.gen; then
      sed -i "s/^#[[:space:]]*\(${LOCALE_VALUE}[[:space:]]\+UTF-8\)/\1/" /etc/locale.gen
    else
      printf '%s UTF-8\n' "$LOCALE_VALUE" >> /etc/locale.gen
    fi
  fi
  locale-gen
  update-locale "LANG=${LOCALE_VALUE}"
fi
run_cmd timedatectl set-timezone "$TIMEZONE_VALUE"

echo "[4/7] Service users and persistent directories..."
for svc_user in homeai homeai-agent; do
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "[DRY-RUN] Ensure system user '${svc_user}' exists (nologin)"
  elif ! id "$svc_user" >/dev/null 2>&1; then
    useradd --system --no-create-home --shell /usr/sbin/nologin "$svc_user"
  fi
done
run_cmd install -d -m 0755 -o root -g homeai /opt/homeai
run_cmd install -d -m 0750 -o root -g homeai /etc/homeai
run_cmd install -d -m 0750 -o homeai -g homeai /var/lib/homeai
run_cmd install -d -m 0750 -o root -g homeai /var/backups/homeai
run_cmd install -d -m 0750 -o homeai -g adm /var/log/homeai

echo "[5/7] NetworkManager, DHCP, and Avahi mDNS..."
run_cmd install -m 0644 "$AVAHI_SERVICE_FILE" /etc/avahi/services/homeai.service
run_cmd systemctl enable --now NetworkManager avahi-daemon chrony

echo "[6/7] Firewall (nftables) and systemd baseline unit..."
run_cmd install -m 0640 "$NFT_RULES_FILE" /etc/nftables.conf
run_cmd nft -c -f /etc/nftables.conf
run_cmd systemctl enable --now nftables
run_cmd install -m 0644 "$BASELINE_UNIT_FILE" /etc/systemd/system/homeai-baseline.service
run_cmd systemctl daemon-reload
run_cmd systemctl enable --now homeai-baseline.service
run_cmd systemctl set-default "$HOMEAI_DEFAULT_TARGET"

echo "[7/7] Baseline resource measurement..."
if [ "$DRY_RUN" -eq 1 ]; then
  echo "[DRY-RUN] ${MEASURE_SCRIPT} --json > /var/log/homeai/baseline-stage02.json"
else
  "${MEASURE_SCRIPT}" --json > /var/log/homeai/baseline-stage02.json
  chmod 0640 /var/log/homeai/baseline-stage02.json
fi

echo "Done."
