#!/usr/bin/env bash
# Home AI OS — Read-only baseline resource measurement (RAM, swap, disk, boot)
#
# Usage:
#   ./maintenance/measure-baseline.sh         # Human-readable report
#   ./maintenance/measure-baseline.sh --json  # JSON report for automation

set -euo pipefail

OUTPUT_MODE="text"

for arg in "$@"; do
  case "$arg" in
    --json)
      OUTPUT_MODE="json"
      ;;
    -h|--help)
      sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

export OUTPUT_MODE

python3 - <<'PY'
import json
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone

def read_meminfo():
    data = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if len(parts) >= 2:
                key = parts[0].rstrip(":")
                data[key] = int(parts[1]) * 1024  # kB -> bytes
    return data

def cmd_output(cmd):
    try:
        res = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=5)
        return res.stdout.strip() if res.returncode == 0 else None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None

mem = read_meminfo()
total_b = mem.get("MemTotal", 0)
avail_b = mem.get("MemAvailable", 0)
used_services_b = max(0, total_b - avail_b)
swap_total_b = mem.get("SwapTotal", 0)
swap_free_b = mem.get("SwapFree", 0)
swap_used_b = max(0, swap_total_b - swap_free_b)

gib = 1024 ** 3
two_gib = 2 * gib
# Master plan formula: B = max(0, min(0.45 * R, R - S - M)), M = max(2 GB, 0.25 * R)
margin_b = max(two_gib, int(0.25 * total_b))
budget_b = max(0, min(int(0.45 * total_b), total_b - used_services_b - margin_b))

disk = shutil.disk_usage("/")
boot_time = cmd_output(["systemd-analyze", "time"])
top_procs = cmd_output(["ps", "-eo", "pid,comm,rss", "--sort=-rss"])
top_lines = top_procs.splitlines()[1:11] if top_procs else []

report = {
    "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "hostname": platform.node(),
    "kernel": platform.release(),
    "cpu_threads": os.cpu_count() or 0,
    "memory_bytes": {
        "total": total_b,
        "available": avail_b,
        "used_estimated": used_services_b,
        "swap_total": swap_total_b,
        "swap_used": swap_used_b,
        "ai_margin_M": margin_b,
        "ai_budget_B": budget_b,
    },
    "memory_gib": {
        "total": round(total_b / gib, 2),
        "available": round(avail_b / gib, 2),
        "used_estimated": round(used_services_b / gib, 2),
        "swap_used": round(swap_used_b / gib, 2),
        "ai_margin_M": round(margin_b / gib, 2),
        "ai_budget_B": round(budget_b / gib, 2),
    },
    "disk_root_gib": {
        "total": round(disk.total / gib, 2),
        "used": round(disk.used / gib, 2),
        "free": round(disk.free / gib, 2),
    },
    "systemd_boot_time": boot_time,
    "top_rss_processes": top_lines,
}

if os.environ.get("OUTPUT_MODE") == "json":
    print(json.dumps(report, indent=2))
else:
    print("=== Home AI OS — Baseline Resource Report ===")
    print(f"Timestamp:    {report['timestamp_utc']}")
    print(f"Host/Kernel:  {report['hostname']} ({report['kernel']})")
    print(f"CPU threads:  {report['cpu_threads']}")
    m = report["memory_gib"]
    print(f"RAM total:    {m['total']} GiB | used: {m['used_estimated']} GiB | avail: {m['available']} GiB")
    print(f"Swap used:    {m['swap_used']} GiB")
    print(f"AI margin M:  {m['ai_margin_M']} GiB | AI budget B: {m['ai_budget_B']} GiB")
    d = report["disk_root_gib"]
    print(f"Disk /:       {d['used']} GiB used / {d['free']} GiB free / {d['total']} GiB total")
    print(f"Boot time:    {report['systemd_boot_time'] or 'unavailable'}")
    if top_lines:
        print("Top RSS processes (pid comm rss_kB):")
        for line in top_lines:
            print(f"  {line}")
PY
