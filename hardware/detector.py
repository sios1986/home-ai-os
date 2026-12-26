"""Read-only hardware and resource detector (stdlib only, no privileged writes).

Reads /proc, /sys, and shutil.disk_usage with graceful fallbacks so it runs
safely both on bare-metal Debian 13 and inside non-root Docker containers.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _cmd_output(cmd: list[str], timeout: float = 3.0) -> str | None:
    try:
        res = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=timeout
        )
        return res.stdout.strip() if res.returncode == 0 else None
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def detect_cpu() -> dict[str, Any]:
    model = None
    cpuinfo = _read_text(Path("/proc/cpuinfo"))
    if cpuinfo:
        for line in cpuinfo.splitlines():
            if line.lower().startswith("model name") and ":" in line:
                model = line.split(":", 1)[1].strip()
                break
    try:
        load_1, load_5, load_15 = os.getloadavg()
        load_avg = {
            "1m": round(load_1, 2),
            "5m": round(load_5, 2),
            "15m": round(load_15, 2),
        }
    except OSError:
        load_avg = None

    return {
        "architecture": platform.machine(),
        "model": model or "unknown",
        "threads": os.cpu_count() or 0,
        "load_avg": load_avg,
    }


def detect_memory() -> dict[str, Any]:
    data: dict[str, int] = {}
    meminfo = _read_text(Path("/proc/meminfo"))
    if meminfo:
        for line in meminfo.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                data[parts[0].rstrip(":")] = int(parts[1]) * 1024  # kB -> bytes

    total_b = data.get("MemTotal", 0)
    avail_b = data.get("MemAvailable", 0)
    used_b = max(0, total_b - avail_b)
    swap_total_b = data.get("SwapTotal", 0)
    swap_free_b = data.get("SwapFree", 0)
    swap_used_b = max(0, swap_total_b - swap_free_b)

    psi_some_avg10 = None
    psi_raw = _read_text(Path("/proc/pressure/memory"))
    if psi_raw:
        for line in psi_raw.splitlines():
            if line.startswith("some "):
                for token in line.split():
                    if token.startswith("avg10="):
                        try:
                            psi_some_avg10 = float(token.split("=", 1)[1])
                        except ValueError:
                            pass
                        break

    gib = 1024 ** 3
    return {
        "total_bytes": total_b,
        "available_bytes": avail_b,
        "used_bytes": used_b,
        "swap_total_bytes": swap_total_b,
        "swap_used_bytes": swap_used_b,
        "total_gib": round(total_b / gib, 2),
        "available_gib": round(avail_b / gib, 2),
        "used_gib": round(used_b / gib, 2),
        "swap_used_gib": round(swap_used_b / gib, 2),
        "psi_some_avg10": psi_some_avg10,
    }


def detect_gpus() -> list[dict[str, Any]]:
    gpus: list[dict[str, Any]] = []
    lspci = _cmd_output(["lspci"])
    if lspci:
        for line in lspci.splitlines():
            low = line.lower()
            if any(k in low for k in ("vga compatible", "3d controller", "display controller")):
                gpus.append({"source": "lspci", "description": line.strip()})
        if gpus:
            return gpus

    drm_dir = Path("/sys/class/drm")
    if drm_dir.is_dir():
        for card in sorted(drm_dir.glob("card[0-9]*")):
            if "-" in card.name:
                continue
            vendor = _read_text(card / "device" / "vendor") or "unknown"
            device = _read_text(card / "device" / "device") or "unknown"
            gpus.append(
                {
                    "source": "sysfs",
                    "name": card.name,
                    "vendor_id": vendor,
                    "device_id": device,
                }
            )
    return gpus


def detect_disk(path: str = "/") -> dict[str, Any]:
    usage = shutil.disk_usage(path)
    gib = 1024 ** 3
    return {
        "mount": path,
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "total_gib": round(usage.total / gib, 2),
        "used_gib": round(usage.used / gib, 2),
        "free_gib": round(usage.free / gib, 2),
    }


def detect_network() -> list[dict[str, Any]]:
    interfaces: list[dict[str, Any]] = []
    net_dir = Path("/sys/class/net")
    if not net_dir.is_dir():
        return interfaces
    for iface in sorted(net_dir.iterdir()):
        if iface.name == "lo":
            continue
        state = _read_text(iface / "operstate") or "unknown"
        speed_raw = _read_text(iface / "speed")
        speed_mbps = int(speed_raw) if speed_raw and speed_raw.lstrip("-").isdigit() else None
        is_wireless = (iface / "wireless").exists()
        interfaces.append(
            {
                "name": iface.name,
                "type": "wifi" if is_wireless else "ethernet_or_virtual",
                "state": state,
                "speed_mbps": speed_mbps if (speed_mbps is not None and speed_mbps > 0) else None,
            }
        )
    return interfaces


def detect_usb() -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    usb_dir = Path("/sys/bus/usb/devices")
    if not usb_dir.is_dir():
        return devices
    for dev in sorted(usb_dir.iterdir()):
        vendor = _read_text(dev / "idVendor")
        product = _read_text(dev / "idProduct")
        if not (vendor and product):
            continue
        name = _read_text(dev / "product") or _read_text(dev / "manufacturer") or "unknown"
        devices.append(
            {
                "bus_id": dev.name,
                "vendor_id": vendor,
                "product_id": product,
                "name": name,
            }
        )
    return devices


def detect_temperatures() -> list[dict[str, Any]]:
    zones: list[dict[str, Any]] = []
    thermal_dir = Path("/sys/class/thermal")
    if not thermal_dir.is_dir():
        return zones
    for zone in sorted(thermal_dir.glob("thermal_zone*")):
        temp_raw = _read_text(zone / "temp")
        if not temp_raw:
            continue
        try:
            temp_c = round(int(temp_raw) / 1000.0, 1)
        except ValueError:
            continue
        zone_type = _read_text(zone / "type") or zone.name
        zones.append({"zone": zone.name, "type": zone_type, "celsius": temp_c})
    return zones


def detect_hardware() -> dict[str, Any]:
    return {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hostname": platform.node(),
        "kernel": platform.release(),
        "cpu": detect_cpu(),
        "memory": detect_memory(),
        "gpus": detect_gpus(),
        "disk": detect_disk("/"),
        "network": detect_network(),
        "usb": detect_usb(),
        "temperatures": detect_temperatures(),
    }
