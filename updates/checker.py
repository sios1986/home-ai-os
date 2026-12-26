"""SemVer, hardware/disk compatibility checks, and maintenance-window scheduler."""

from __future__ import annotations

import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from updates.manifest import UpdateManifest

SAFETY_MARGIN_BYTES = 256 * 1024 * 1024  # 256 MiB for snapshot + rollback staging


def normalize_arch(raw: str | None = None) -> str:
    val = (raw or platform.machine() or "amd64").strip().lower()
    if val in {"x86_64", "amd64"}:
        return "amd64"
    if val in {"aarch64", "arm64"}:
        return "arm64"
    return val


def parse_semver(version: str) -> tuple[int, int, int, int, str]:
    clean = version.strip()
    if "-" in clean:
        core, pre = clean.split("-", 1)
        is_release = 0
    else:
        core, pre = clean, ""
        is_release = 1
    parts = core.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"Invalid SemVer: '{version}'")
    return (int(parts[0]), int(parts[1]), int(parts[2]), is_release, pre)


def compare_semver(left: str, right: str) -> int:
    lp = parse_semver(left)
    rp = parse_semver(right)
    if lp < rp:
        return -1
    if lp > rp:
        return 1
    return 0


def check_compatibility(
    manifest: UpdateManifest,
    *,
    current_version: str,
    allowed_channel: str,
    free_disk_bytes: int | None = None,
    total_ram_bytes: int | None = None,
    arch: str | None = None,
    disk_probe_path: Path | None = None,
) -> dict[str, Any]:
    """Validate whether a manifest is safe and compatible with the current host."""
    reasons: list[str] = []

    host_channel = allowed_channel.strip().lower()
    if host_channel == "stable" and manifest.channel == "beta":
        reasons.append("channel_mismatch: host is on 'stable' channel and rejects 'beta' release")

    host_arch = normalize_arch(arch)
    manifest_arch = normalize_arch(manifest.arch)
    if manifest_arch not in {"any", "all", host_arch}:
        reasons.append(f"arch_mismatch: manifest requires '{manifest_arch}', host is '{host_arch}'")

    is_upgrade = True
    if manifest.kind == "app":
        cmp_cur = compare_semver(manifest.version, current_version)
        if cmp_cur == 0:
            is_upgrade = False
            reasons.append(f"already_installed: version {manifest.version} is already active")
        elif cmp_cur < 0:
            is_upgrade = False
            reasons.append(
                f"downgrade_blocked: target {manifest.version} < current {current_version} (use rollback)"
            )
        if manifest.min_current_version and compare_semver(current_version, manifest.min_current_version) < 0:
            reasons.append(
                f"min_version_not_met: current {current_version} < required {manifest.min_current_version}"
            )

    if total_ram_bytes is not None:
        # 10% tolerance accounts for firmware/kernel-reserved memory on 8 GB hosts
        min_bytes = int(manifest.min_ram_gb * (1024**3) * 0.90)
        if total_ram_bytes < min_bytes:
            reasons.append(
                f"insufficient_ram: host has {total_ram_bytes // (1024**2)} MiB, requires ~{manifest.min_ram_gb} GiB"
            )

    if free_disk_bytes is None:
        probe = disk_probe_path if (disk_probe_path and disk_probe_path.exists()) else Path("/")
        free_disk_bytes = shutil.disk_usage(str(probe)).free

    required_disk_bytes = (manifest.required_disk_mb * 1024 * 1024) + SAFETY_MARGIN_BYTES
    if free_disk_bytes < required_disk_bytes:
        reasons.append(
            f"insufficient_disk: free {free_disk_bytes // (1024**2)} MiB < required "
            f"{required_disk_bytes // (1024**2)} MiB (includes 256 MiB rollback margin)"
        )

    return {
        "compatible": len(reasons) == 0,
        "reasons": reasons,
        "is_upgrade": is_upgrade,
        "host_arch": host_arch,
        "free_disk_mb": free_disk_bytes // (1024**2),
        "required_disk_mb": required_disk_bytes // (1024**2),
        "safety_margin_mb": SAFETY_MARGIN_BYTES // (1024**2),
    }


def _parse_hhmm(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError(f"Invalid HH:MM time: '{value}'")
    hour, minute = int(parts[0]), int(parts[1])
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ValueError(f"Time out of range: '{value}'")
    return hour * 60 + minute


def is_within_maintenance_window(
    now_utc: datetime | None,
    *,
    window_start: str,
    window_end: str,
    tz_name: str = "UTC",
) -> bool:
    """Return True if now_utc falls inside [window_start, window_end) in tz_name (supports wrap)."""
    ref = now_utc or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    local_dt = ref.astimezone(ZoneInfo(tz_name))
    now_min = local_dt.hour * 60 + local_dt.minute
    start_min = _parse_hhmm(window_start)
    end_min = _parse_hhmm(window_end)
    if start_min == end_min:
        return True
    if start_min < end_min:
        return start_min <= now_min < end_min
    return now_min >= start_min or now_min < end_min
