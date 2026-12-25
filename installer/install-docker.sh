#!/usr/bin/env bash
# Home AI OS — Stage 03: Idempotent Docker Engine & Compose installer for Debian 13 (trixie)
#
# Usage:
#   ./installer/install-docker.sh --dry-run
#   sudo ./installer/install-docker.sh
#
# Safety guard: live execution requires root and Debian 13 (trixie).

set -euo pipefail

DRY_RUN=0

for arg in "$@"; do
  case "$arg" in
    --dry-run)
      DRY_RUN=1
      ;;
    -h|--help)
      sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

run_cmd() {
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "[DRY-RUN] $*"
  else
    "$@"
  fi
}

echo "=== Home AI OS — Docker Engine Installer (Debian 13 trixie) ==="
echo "Dry-run: ${DRY_RUN}"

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

run_cmd env DEBIAN_FRONTEND=noninteractive apt-get update
run_cmd env DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl gnupg
run_cmd install -m 0755 -d /etc/apt/keyrings

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[DRY-RUN] Download Docker GPG key to /etc/apt/keyrings/docker.asc"
  echo "[DRY-RUN] Configure /etc/apt/sources.list.d/docker.list for Debian trixie"
else
  if [ ! -f /etc/apt/keyrings/docker.asc ]; then
    curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
  fi
  ARCH="$(dpkg --print-architecture)"
  cat >/etc/apt/sources.list.d/docker.list <<EOF
deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian trixie stable
EOF
fi

run_cmd env DEBIAN_FRONTEND=noninteractive apt-get update
run_cmd env DEBIAN_FRONTEND=noninteractive apt-get install -y \
  docker-ce \
  docker-ce-cli \
  containerd.io \
  docker-buildx-plugin \
  docker-compose-plugin

run_cmd systemctl enable --now docker
run_cmd docker --version
run_cmd docker compose version
echo "Done."
