"""Hardware detection, memory profiles, pressure status, and sampling endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from hardware.detector import detect_hardware
from hardware.profiles import evaluate_memory_pressure, list_profiles, select_profile

router = APIRouter(prefix="/hardware", tags=["hardware"])


class SampleRequest(BaseModel):
    label: str = Field(default="baseline", min_length=1, max_length=64)


@router.get("/summary")
def hardware_summary(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    hw = detect_hardware()
    profile = select_profile(hw["memory"]["total_bytes"])
    pressure = evaluate_memory_pressure(hw["memory"])
    return {
        "hardware": hw,
        "profile": profile,
        "pressure": pressure,
    }


@router.get("/metrics")
def hardware_metrics(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    hw = detect_hardware()
    pressure = evaluate_memory_pressure(hw["memory"])
    return {
        "timestamp_utc": hw["timestamp_utc"],
        "cpu_load_avg": hw["cpu"]["load_avg"],
        "memory": hw["memory"],
        "temperatures": hw["temperatures"],
        "pressure": pressure,
    }


@router.get("/profiles")
def hardware_profiles(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    hw = detect_hardware()
    active = select_profile(hw["memory"]["total_bytes"])
    return {
        "active_profile_id": active["id"],
        "detected_ram_gib": hw["memory"]["total_gib"],
        "profiles": list_profiles(),
    }


@router.post("/sample", status_code=status.HTTP_201_CREATED)
def record_hardware_sample(
    payload: SampleRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    hw = detect_hardware()
    mem = hw["memory"]
    pressure = evaluate_memory_pressure(mem)
    budget = pressure["budget"]
    created_at = utc_now_iso()
    with request.app.state.db.session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO hardware_samples (
                label, ram_total_bytes, ram_used_bytes, ram_avail_bytes,
                swap_used_bytes, ai_budget_bytes, profile_id,
                pressure_level, recommended_action, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.label,
                mem["total_bytes"],
                mem["used_bytes"],
                mem["available_bytes"],
                mem["swap_used_bytes"],
                budget["ai_budget_bytes"],
                budget["profile_id"],
                pressure["level"],
                pressure["recommended_action"],
                created_at,
            ),
        )
        sample_id = int(cursor.lastrowid)
        record_audit(
            conn,
            actor_user_id=actor.id,
            actor_role=actor.role,
            action="hardware.sample",
            target=payload.label,
            result="ok",
            details={"pressure_level": pressure["level"], "profile_id": budget["profile_id"]},
        )
    return {
        "id": sample_id,
        "label": payload.label,
        "profile_id": budget["profile_id"],
        "ai_budget_gib": budget["ai_budget_gib"],
        "pressure_level": pressure["level"],
        "recommended_action": pressure["recommended_action"],
        "created_at": created_at,
    }


@router.get("/samples")
def list_hardware_samples(
    request: Request,
    limit: int = Query(default=20, ge=1, le=200),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, label, ram_total_bytes, ram_used_bytes, ram_avail_bytes,
                   swap_used_bytes, ai_budget_bytes, profile_id,
                   pressure_level, recommended_action, created_at
            FROM hardware_samples
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
