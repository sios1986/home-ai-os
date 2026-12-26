"""Modular integrations catalog manager and read-only USB/radio controller detector."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"

# Known USB VID:PID signatures (read-only identification, never modifies hardware)
KNOWN_CONTROLLERS: dict[tuple[str, str], dict[str, str]] = {
    ("10c4", "ea60"): {"kind": "zigbee_or_zwave", "name": "Silicon Labs CP210x Coordinator (Sonoff/Zooz/SkyConnect)"},
    ("1a86", "55d4"): {"kind": "zigbee", "name": "Sonoff Zigbee 3.0 Dongle-E / CH9102"},
    ("1cf1", "0030"): {"kind": "zigbee", "name": "dresden elektronik ConBee II"},
    ("0658", "0200"): {"kind": "zwave", "name": "Aeotec / Sigma Designs Z-Wave Stick"},
    ("1a86", "7523"): {"kind": "serial_radio", "name": "QinHeng CH340 USB-Serial Radio"},
    ("0451", "16a8"): {"kind": "zigbee", "name": "Texas Instruments CC2531/CC2652 Coordinator"},
    ("8087", "0026"): {"kind": "bluetooth", "name": "Intel Wireless Bluetooth Adapter"},
    ("0bda", "8771"): {"kind": "bluetooth", "name": "Realtek Bluetooth 5.0 USB Adapter"},
}


def load_catalog(path: Path = DEFAULT_CATALOG_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [dict(item) for item in data.get("integrations", [])]


def filter_catalog(
    catalog: list[dict[str, Any]],
    *,
    kind: str | None = None,
    protocol: str | None = None,
    local_only: bool = False,
    query: str | None = None,
) -> list[dict[str, Any]]:
    kind_n = kind.strip().lower() if kind else None
    proto_n = protocol.strip().lower() if protocol else None
    q_n = query.strip().lower() if query else None

    out: list[dict[str, Any]] = []
    for item in catalog:
        if kind_n and item["kind"].lower() != kind_n:
            continue
        if proto_n and proto_n not in [p.lower() for p in item.get("protocols", [])]:
            continue
        if local_only and not item.get("local_control", False):
            continue
        if q_n:
            haystack = f"{item['id']} {item['display_name']} {' '.join(item.get('protocols', []))}".lower()
            if q_n not in haystack:
                continue
        out.append(dict(item))
    return out


def detect_controllers(
    usb_devices: list[dict[str, Any]],
    network_interfaces: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    detected: list[dict[str, Any]] = []
    for dev in usb_devices:
        vid = str(dev.get("vendor_id", "")).strip().lower()
        pid = str(dev.get("product_id", "")).strip().lower()
        match = KNOWN_CONTROLLERS.get((vid, pid))
        if match:
            detected.append(
                {
                    "bus_id": dev.get("bus_id"),
                    "vendor_id": vid,
                    "product_id": pid,
                    "kind": match["kind"],
                    "name": match["name"],
                    "device_name": dev.get("name", "unknown"),
                }
            )
    for iface in network_interfaces or []:
        if iface.get("type") == "wifi" or iface.get("state") == "up":
            detected.append(
                {
                    "kind": "network",
                    "name": iface.get("name"),
                    "interface_type": iface.get("type"),
                    "state": iface.get("state"),
                }
            )
    return detected


def check_integration_readiness(
    entry: dict[str, Any],
    controllers: list[dict[str, Any]],
    available_ram_mb: int,
) -> dict[str, Any]:
    overhead = int(entry.get("ram_overhead_mb", 0))
    ram_ok = available_ram_mb >= overhead + 512  # keep safety cushion for domotics
    hw_ok = True
    if entry.get("requires_hardware"):
        proto_id = entry["id"]
        controller_kinds = {c["kind"] for c in controllers}
        if proto_id == "zigbee2mqtt":
            hw_ok = bool(controller_kinds & {"zigbee", "zigbee_or_zwave", "serial_radio"})
        elif proto_id == "zwave_js":
            hw_ok = bool(controller_kinds & {"zwave", "zigbee_or_zwave"})
        elif proto_id == "thread":
            hw_ok = bool(controller_kinds & {"zigbee_or_zwave", "zigbee", "thread"})
        elif proto_id == "bluetooth":
            hw_ok = "bluetooth" in controller_kinds
    return {
        "ram_ok": ram_ok,
        "hardware_ok": hw_ok,
        "ready": ram_ok and hw_ok,
        "ram_overhead_mb": overhead,
        "available_ram_mb": available_ram_mb,
        "compose_profile": entry.get("compose_profile"),
    }
