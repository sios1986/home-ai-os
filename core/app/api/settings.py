"""Settings and encrypted secrets endpoints (secrets are write-only via API)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, require_roles

router = APIRouter(tags=["settings"])


class SettingUpdateRequest(BaseModel):
    value: Any


class SecretWriteRequest(BaseModel):
    value: str = Field(min_length=1)


@router.get("/settings")
def list_settings(
    request: Request,
    _user: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    with request.app.state.db.session() as conn:
        rows = conn.execute("SELECT key, value_json FROM settings ORDER BY key").fetchall()
    return {row["key"]: json.loads(row["value_json"]) for row in rows}


@router.put("/settings/{key}")
def put_setting(
    key: str,
    payload: SettingUpdateRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (key, json.dumps(payload.value, ensure_ascii=False), admin.id, utc_now_iso()),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="settings.put",
            target=key,
            result="ok",
        )
    return {"key": key, "value": payload.value}


@router.get("/secrets")
def list_secrets(
    request: Request,
    _admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        return request.app.state.secrets_store.list_secret_metadata(conn)


@router.put("/secrets/{name}")
def put_secret(
    name: str,
    payload: SecretWriteRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        request.app.state.secrets_store.set_secret(conn, name, payload.value, admin.id)
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="secrets.put",
            target=name,
            result="ok",
        )
    return {"name": name, "stored": True, "masked": True}
