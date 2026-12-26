"""First-run Setup Wizard API (mobile-first, resumable, secrets encrypted in store)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles

router = APIRouter(prefix="/setup", tags=["setup"])

SETUP_STEPS = (
    "bootstrap",
    "home",
    "network",
    "hardware",
    "homeassistant",
    "ai",
    "brands",
    "review",
)
WRITABLE_STEPS = frozenset(SETUP_STEPS[1:])
VALID_AI_MODES = frozenset({"auto", "manual", "later"})
VALID_PROFILES = frozenset({"server", "kiosk"})


class StepPayload(BaseModel):
    data: dict[str, Any] = {}


def _ensure_setup_row(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM setup_state WHERE id = 1").fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO setup_state (id, current_step, completed_steps_json, data_json, completed_at, updated_by, updated_at)
            VALUES (1, 'bootstrap', '[]', '{}', NULL, NULL, ?)
            """,
            (utc_now_iso(),),
        )
        row = conn.execute("SELECT * FROM setup_state WHERE id = 1").fetchone()
    assert row is not None
    return row


def _is_bootstrap_completed(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT completed_at FROM bootstrap_state WHERE id = 1").fetchone()
    return bool(row is not None and row["completed_at"] is not None)


@router.get("/status")
def setup_status(request: Request) -> dict[str, object]:
    """Public status endpoint exposing progress flags and global UI language only (never secrets)."""
    with request.app.state.db.session() as conn:
        row = _ensure_setup_row(conn)
        boot_done = _is_bootstrap_completed(conn)
        completed_steps = json.loads(row["completed_steps_json"])
        if boot_done and "bootstrap" not in completed_steps:
            completed_steps.append("bootstrap")
        current_step = row["current_step"]
        if boot_done and current_step == "bootstrap":
            current_step = "home"

        lang_row = conn.execute("SELECT value_json FROM settings WHERE key = 'ui_language'").fetchone()
        if lang_row is not None:
            raw_lang = str(json.loads(lang_row["value_json"]))
        else:
            home_data = json.loads(row["data_json"]).get("home") or {}
            raw_lang = str(home_data.get("locale") or "es-MX")
        language = "en" if raw_lang.lower().startswith("en") else "es"

        return {
            "bootstrap_completed": boot_done,
            "setup_completed": row["completed_at"] is not None,
            "current_step": current_step,
            "completed_steps": completed_steps,
            "steps": list(SETUP_STEPS),
            "language": language,
            "locale": raw_lang,
        }


@router.get("/state")
def setup_state(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        row = _ensure_setup_row(conn)
        boot_done = _is_bootstrap_completed(conn)
        completed_steps = json.loads(row["completed_steps_json"])
        if boot_done and "bootstrap" not in completed_steps:
            completed_steps.append("bootstrap")
        return {
            "bootstrap_completed": boot_done,
            "setup_completed": row["completed_at"] is not None,
            "completed_at": row["completed_at"],
            "current_step": row["current_step"],
            "completed_steps": completed_steps,
            "data": json.loads(row["data_json"]),
        }


def _next_step_after(step_id: str) -> str:
    idx = SETUP_STEPS.index(step_id)
    return SETUP_STEPS[idx + 1] if idx + 1 < len(SETUP_STEPS) else "review"


@router.put("/step/{step_id}")
def save_step(
    step_id: str,
    payload: StepPayload,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    if step_id not in WRITABLE_STEPS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported setup step '{step_id}'",
        )

    raw = dict(payload.data)
    secret_writes: list[tuple[str, str]] = []
    sanitized: dict[str, Any] = {}

    if step_id == "home":
        sanitized = {
            "home_name": str(raw.get("home_name", "")).strip()[:80] or "Mi Hogar",
            "locale": str(raw.get("locale", "es-MX")).strip()[:16],
            "timezone": str(raw.get("timezone", "America/Mexico_City")).strip()[:64],
        }
    elif step_id == "network":
        mode = str(raw.get("mode", "server")).strip().lower()
        if mode not in VALID_PROFILES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="network.mode must be 'server' or 'kiosk'",
            )
        sanitized = {
            "mode": mode,
            "hostname": str(raw.get("hostname", "homeai")).strip()[:63] or "homeai",
        }
    elif step_id == "hardware":
        sanitized = {
            "acknowledged": bool(raw.get("acknowledged", True)),
            "profile_id": str(raw.get("profile_id", "")).strip()[:16],
        }
    elif step_id == "homeassistant":
        skipped = bool(raw.get("skipped", False))
        url = str(raw.get("url", "")).strip()[:255]
        token = str(raw.get("token", "")).strip()
        if token and not skipped:
            secret_writes.append(("homeassistant_token", token))
        sanitized = {
            "skipped": skipped,
            "url": url,
            "token_configured": bool(token and not skipped),
        }
    elif step_id == "ai":
        ai_mode = str(raw.get("mode", "later")).strip().lower()
        if ai_mode not in VALID_AI_MODES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ai.mode must be 'auto', 'manual', or 'later'",
            )
        endpoint = str(raw.get("endpoint", "")).strip()[:255] if ai_mode == "manual" else ""
        model_name = str(raw.get("model", "")).strip()[:128] if ai_mode == "manual" else ""
        api_key = str(raw.get("api_key", "")).strip() if ai_mode == "manual" else ""
        if api_key:
            secret_writes.append(("external_ai_api_key", api_key))
        sanitized = {
            "mode": ai_mode,
            "endpoint": endpoint,
            "model": model_name,
            "api_key_configured": bool(api_key),
        }
    elif step_id == "brands":
        selected = raw.get("selected", [])
        if not isinstance(selected, list):
            selected = []
        sanitized = {
            "skipped": bool(raw.get("skipped", len(selected) == 0)),
            "selected": [str(item)[:64] for item in selected][:32],
        }
    elif step_id == "review":
        sanitized = {"confirmed": bool(raw.get("confirmed", False))}

    denied_reason: str | None = None
    with request.app.state.db.session() as conn:
        row = _ensure_setup_row(conn)
        if row["completed_at"] is not None:
            denied_reason = "Setup wizard is already completed"
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="setup.step.update",
                target=step_id,
                result="denied",
                details={"reason": denied_reason},
            )
        else:
            if step_id == "home":
                conn.execute(
                    """
                    INSERT INTO settings (key, value_json, updated_by, updated_at)
                    VALUES ('ui_language', ?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_by = excluded.updated_by,
                        updated_at = excluded.updated_at
                    """,
                    (json.dumps(sanitized["locale"]), admin.id, utc_now_iso()),
                )
            for sec_name, sec_value in secret_writes:
                request.app.state.secrets_store.set_secret(conn, sec_name, sec_value, admin.id)

            all_data = json.loads(row["data_json"])
            all_data[step_id] = sanitized

            completed_steps = json.loads(row["completed_steps_json"])
            if _is_bootstrap_completed(conn) and "bootstrap" not in completed_steps:
                completed_steps.append("bootstrap")
            if step_id not in completed_steps:
                completed_steps.append(step_id)

            next_step = _next_step_after(step_id)
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE setup_state
                SET current_step = ?, completed_steps_json = ?, data_json = ?, updated_by = ?, updated_at = ?
                WHERE id = 1
                """,
                (
                    next_step,
                    json.dumps(completed_steps, ensure_ascii=False),
                    json.dumps(all_data, ensure_ascii=False),
                    admin.id,
                    now,
                ),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="setup.step.update",
                target=step_id,
                result="ok",
                details={"next_step": next_step},
            )

    if denied_reason is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=denied_reason)

    return {
        "step": step_id,
        "next_step": next_step,
        "saved": sanitized,
        "completed_steps": completed_steps,
    }


@router.post("/complete")
def complete_setup(
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    denied_reason: str | None = None
    completed_at = utc_now_iso()
    with request.app.state.db.session() as conn:
        row = _ensure_setup_row(conn)
        if row["completed_at"] is not None:
            denied_reason = "Setup wizard is already completed"
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="setup.complete",
                target="setup_state",
                result="denied",
            )
        else:
            completed_steps = json.loads(row["completed_steps_json"])
            if "review" not in completed_steps:
                completed_steps.append("review")
            conn.execute(
                """
                UPDATE setup_state
                SET current_step = 'review', completed_steps_json = ?, completed_at = ?, updated_by = ?, updated_at = ?
                WHERE id = 1
                """,
                (
                    json.dumps(completed_steps, ensure_ascii=False),
                    completed_at,
                    admin.id,
                    completed_at,
                ),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="setup.complete",
                target="setup_state",
                result="ok",
            )

    if denied_reason is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=denied_reason)

    return {"setup_completed": True, "completed_at": completed_at}
