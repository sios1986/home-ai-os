"""Memory profiles (8/16/32/64 GB), AI budget formula, and pressure policy.

Master plan formula:
    M = max(2 GiB, 0.25 * R)
    B = max(0, min(0.45 * R, R - S - M))

Domotics (Home Assistant, MQTT, Node-RED) always has priority over AI.
Sustained swap is never treated as usable AI capacity.
"""

from __future__ import annotations

from typing import Any

GIB = 1024 ** 3
MIB = 1024 ** 2

PROFILES: dict[str, dict[str, Any]] = {
    "8gb": {
        "id": "8gb",
        "label": "Perfil 8 GB (base mínimo)",
        "min_ram_gib": 0,
        "max_ram_gib_exclusive": 12,
        "max_concurrent_llm": 1,
        "recommended_ollama_limit_mb": 3072,
        "voice_recommended": False,
        "notes": "Prioridad estricta a domótica; solo 1 modelo conversacional ligero.",
    },
    "16gb": {
        "id": "16gb",
        "label": "Perfil 16 GB (recomendado)",
        "min_ram_gib": 12,
        "max_ram_gib_exclusive": 24,
        "max_concurrent_llm": 1,
        "recommended_ollama_limit_mb": 6144,
        "voice_recommended": True,
        "notes": "Permite modelos ligeros/medios y voz local opcional.",
    },
    "32gb": {
        "id": "32gb",
        "label": "Perfil 32 GB (avanzado)",
        "min_ram_gib": 24,
        "max_ram_gib_exclusive": 48,
        "max_concurrent_llm": 2,
        "recommended_ollama_limit_mb": 12288,
        "voice_recommended": True,
        "notes": "Soporta modelos medianos y tareas auxiliares bajo presupuesto B.",
    },
    "64gb": {
        "id": "64gb",
        "label": "Perfil 64 GB+ (alto rendimiento)",
        "min_ram_gib": 48,
        "max_ram_gib_exclusive": None,
        "max_concurrent_llm": 2,
        "recommended_ollama_limit_mb": 24576,
        "voice_recommended": True,
        "notes": "Amplia capacidad manteniendo margen de seguridad M reservado.",
    },
}


def select_profile(total_ram_bytes: int) -> dict[str, Any]:
    ram_gib = total_ram_bytes / GIB
    if ram_gib < 12:
        return dict(PROFILES["8gb"])
    if ram_gib < 24:
        return dict(PROFILES["16gb"])
    if ram_gib < 48:
        return dict(PROFILES["32gb"])
    return dict(PROFILES["64gb"])


def calculate_ai_budget(total_ram_bytes: int, services_used_bytes: int) -> dict[str, Any]:
    total = max(0, int(total_ram_bytes))
    used = max(0, int(services_used_bytes))
    margin_b = max(2 * GIB, int(0.25 * total))
    budget_b = max(0, min(int(0.45 * total), total - used - margin_b))
    profile = select_profile(total)
    capped_ollama_mb = min(
        profile["recommended_ollama_limit_mb"],
        budget_b // MIB,
    )

    return {
        "total_bytes": total,
        "services_used_bytes": used,
        "safety_margin_bytes": margin_b,
        "ai_budget_bytes": budget_b,
        "total_gib": round(total / GIB, 2),
        "services_used_gib": round(used / GIB, 2),
        "safety_margin_gib": round(margin_b / GIB, 2),
        "ai_budget_gib": round(budget_b / GIB, 2),
        "effective_ollama_limit_mb": max(0, capped_ollama_mb),
        "profile_id": profile["id"],
        "formula": "B = max(0, min(0.45 * R, R - S - M)), M = max(2 GiB, 0.25 * R)",
    }


def evaluate_memory_pressure(
    memory: dict[str, Any],
    *,
    peak_services_bytes: int | None = None,
) -> dict[str, Any]:
    total = int(memory.get("total_bytes", 0))
    avail = int(memory.get("available_bytes", 0))
    used = int(memory.get("used_bytes", max(0, total - avail)))
    swap_used = int(memory.get("swap_used_bytes", 0))
    psi_some = memory.get("psi_some_avg10")

    effective_services = max(used, int(peak_services_bytes or 0))
    budget = calculate_ai_budget(total, effective_services)
    margin_b = budget["safety_margin_bytes"]

    swap_sustained = swap_used >= 512 * MIB
    psi_high = psi_some is not None and float(psi_some) >= 10.0
    psi_warn = psi_some is not None and float(psi_some) >= 2.0

    if total > 0 and (avail < int(0.6 * margin_b) or budget["ai_budget_bytes"] == 0 or psi_high):
        level = "critical"
        action = "unload_ai_protect_domotics"
        reason = "Memoria disponible por debajo del margen seguro; descargar modelo IA y preservar domótica."
    elif total > 0 and (avail < margin_b or swap_sustained or psi_warn):
        level = "warning"
        action = "throttle_ai"
        reason = "Presión moderada o uso de swap detectado; limitar concurrencia/carga de IA."
    else:
        level = "normal"
        action = "keep_ai"
        reason = "Memoria dentro del margen seguro; domótica e IA permitidas según presupuesto B."

    return {
        "level": level,
        "recommended_action": action,
        "domotics_protected": True,
        "swap_sustained_detected": swap_sustained,
        "psi_some_avg10": psi_some,
        "reason": reason,
        "budget": budget,
    }


def list_profiles() -> list[dict[str, Any]]:
    return [dict(PROFILES[k]) for k in ("8gb", "16gb", "32gb", "64gb")]
