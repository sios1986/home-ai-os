#!/usr/bin/env bash
# Home AI OS — Development host helper for Pop!_OS / Ubuntu 24.04 (noble)
#
# Usage:
#   ./installer/dev-setup.sh --check          # Read-only capability & tool check
#   sudo ./installer/dev-setup.sh             # Install python3-pip, venv, Docker Engine + Compose
#   sudo ./installer/dev-setup.sh --with-kvm  # Also install QEMU/KVM, libvirt, virt-manager, ovmf
#
# Idempotent and safe: does NOT touch target disks or Debian ISOs.

set -euo pipefail

MODE="install"
WITH_KVM=0

for arg in "$@"; do
  case "$arg" in
    --check)
      MODE="check"
      ;;
    --with-kvm)
      WITH_KVM=1
      ;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Use --help for usage." >&2
      exit 2
      ;;
  esac
done

check_cmd() {
  local name="$1"
  shift
  if command -v "$name" >/dev/null 2>&1; then
    printf "  [OK]      %-20s %s\n" "$name" "$("$@" 2>&1 | head -n1)"
  else
    printf "  [MISSING] %-20s\n" "$name"
  fi
}

run_check() {
  echo "=== Home AI OS — Development Host Check ==="
  if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    echo "OS: ${PRETTY_NAME:-unknown} (codename: ${UBUNTU_CODENAME:-${VERSION_CODENAME:-unknown}})"
  fi
  echo "Kernel: $(uname -r)"
  echo "CPU threads: $(nproc)"
  echo "VMX/SVM flags: $(grep -Ec '(vmx|svm)' /proc/cpuinfo || true)"
  if [ -e /dev/kvm ]; then
    echo "KVM device: /dev/kvm present"
  else
    echo "KVM device: /dev/kvm MISSING"
  fi
  free -h
  df -h /
  echo "Tools:"
  check_cmd git git --version
  check_cmd python3 python3 --version
  check_cmd pip3 pip3 --version
  check_cmd node node --version
  check_cmd npm npm --version
  check_cmd docker docker --version
  if command -v docker >/dev/null 2>&1; then
    if docker compose version >/dev/null 2>&1; then
      printf "  [OK]      %-20s %s\n" "docker compose" "$(docker compose version 2>&1 | head -n1)"
    else
      printf "  [MISSING] %-20s\n" "docker compose"
    fi
  else
    printf "  [MISSING] %-20s\n" "docker compose"
  fi
  check_cmd qemu-system-x86_64 qemu-system-x86_64 --version
  check_cmd virsh virsh --version
  check_cmd virt-manager virt-manager --version
}

if [ "$MODE" = "check" ]; then
  run_check
  exit 0
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: installation mode requires root privileges. Run with: sudo $0" >&2
  exit 1
fi

TARGET_USER="${SUDO_USER:-}"
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
fi

UBUNTU_CODENAME_VALUE="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
if [ "$UBUNTU_CODENAME_VALUE" != "noble" ]; then
  echo "WARNING: tested for Ubuntu/Pop!_OS 24.04 (noble); detected '${UBUNTU_CODENAME_VALUE:-unknown}'." >&2
fi

export DEBIAN_FRONTEND=noninteractive

echo "[1/4] Updating apt cache and installing Python & prerequisite tools..."
apt-get update
apt-get install -y \
  ca-certificates \
  curl \
  gnupg \
  python3-pip \
  python3-venv \
  shellcheck

echo "[2/4] Configuring official Docker apt repository (Ubuntu ${UBUNTU_CODENAME_VALUE:-noble})..."
install -m 0755 -d /etc/apt/keyrings
if [ ! -f /etc/apt/keyrings/docker.asc ]; then
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
fi

ARCH="$(dpkg --print-architecture)"
DOCKER_CODENAME="${UBUNTU_CODENAME_VALUE:-noble}"
cat >/etc/apt/sources.list.d/docker.list <<EOF
deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${DOCKER_CODENAME} stable
EOF

echo "[3/4] Installing Docker Engine and Compose plugin..."
apt-get update
apt-get install -y \
  docker-ce \
  docker-ce-cli \
  containerd.io \
  docker-buildx-plugin \
  docker-compose-plugin

systemctl enable --now docker

if [ -n "$TARGET_USER" ] && id "$TARGET_USER" >/dev/null 2>&1; then
  usermod -aG docker "$TARGET_USER"
  echo "Added user '$TARGET_USER' to group 'docker' (re-login or run 'newgrp docker')."
fi

if [ "$WITH_KVM" -eq 1 ]; then
  echo "[4/4] Installing QEMU/KVM, libvirt, virt-manager, and OVMF..."
  apt-get install -y \
    qemu-system-x86 \
    libvirt-daemon-system \
    libvirt-clients \
    virt-manager \
    virtinst \
    ovmf
  systemctl enable --now libvirtd
  if [ -n "$TARGET_USER" ] && id "$TARGET_USER" >/dev/null 2>&1; then
    usermod -aG kvm,libvirt "$TARGET_USER"
    echo "Added user '$TARGET_USER' to groups 'kvm' and 'libvirt' (re-login required)."
  fi
else
  echo "[4/4] Skipping QEMU/KVM (pass --with-kvm if you want local VMs on this host)."
fi

echo
run_check
echo "Done."
