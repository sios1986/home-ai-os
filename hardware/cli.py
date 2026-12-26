"""Read-only CLI for hardware detection, profile assignment, and pressure checks."""

from __future__ import annotations

import argparse
import json

from hardware.detector import detect_hardware
from hardware.profiles import evaluate_memory_pressure, select_profile


def build_report() -> dict[str, object]:
    hw = detect_hardware()
    profile = select_profile(hw["memory"]["total_bytes"])
    pressure = evaluate_memory_pressure(hw["memory"])
    return {
        "hardware": hw,
        "profile": profile,
        "pressure": pressure,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Home AI OS hardware & resource report")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    report = build_report()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    hw = report["hardware"]
    prof = report["profile"]
    pres = report["pressure"]
    m = hw["memory"]  # type: ignore[index]
    b = pres["budget"]  # type: ignore[index]
    print("=== Home AI OS — Hardware & Resources ===")
    print(f"CPU:      {hw['cpu']['model']} ({hw['cpu']['architecture']}, {hw['cpu']['threads']} threads)")  # type: ignore[index]
    print(f"RAM:      {m['used_gib']} / {m['total_gib']} GiB (avail {m['available_gib']} GiB, swap {m['swap_used_gib']} GiB)")
    print(f"Profile:  {prof['id']} — {prof['label']}")  # type: ignore[index]
    print(f"Budget:   M={b['safety_margin_gib']} GiB | B={b['ai_budget_gib']} GiB | Ollama cap={b['effective_ollama_limit_mb']} MB")
    print(f"Pressure: {pres['level']} -> {pres['recommended_action']} (domotics_protected={pres['domotics_protected']})")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
