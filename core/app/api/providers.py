"""Configurable external/remote AI providers API (no hardcoded URLs, privacy opt-in, fallback, quotas)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from intelligence.providers import (
    ALLOWED_ADAPTERS,
    ProviderConfig,
    build_adapter,
    select_and_invoke_with_fallback,
    validate_provider_url,
)

router = APIRouter(prefix="/providers", tags=["providers"])

PRIVACY_SETTING_KEY = "ai_allow_cloud_data"


class ProviderWriteRequest(BaseModel):
    id: str | None = Field(default=None, min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=80)
    adapter: str
    base_url: str = Field(min_length=8, max_length=255)
    endpoint_path: str = Field(default="", max_length=255)
    model: str = Field(min_length=1, max_length=128)
    is_cloud: bool = True
    priority: int = Field(default=100, ge=1, le=9999)
    enabled: bool = True
    timeout_s: float = Field(default=15.0, ge=1.0, le=120.0)
    max_tokens: int = Field(default=512, ge=1, le=16384)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    daily_request_limit: int = Field(default=0, ge=0)
    daily_token_limit: int = Field(default=0, ge=0)
    api_key: str | None = None


class PrivacyRequest(BaseModel):
    allow_cloud_data: bool


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _row_to_config(row: sqlite3.Row) -> ProviderConfig:
    return ProviderConfig(
        id=row["id"],
        name=row["name"],
        adapter=row["adapter"],
        base_url=row["base_url"],
        endpoint_path=row["endpoint_path"],
        model=row["model"],
        is_cloud=bool(row["is_cloud"]),
        priority=int(row["priority"]),
        enabled=bool(row["enabled"]),
        timeout_s=float(row["timeout_s"]),
        max_tokens=int(row["max_tokens"]),
        temperature=float(row["temperature"]),
        daily_request_limit=int(row["daily_request_limit"]),
        daily_token_limit=int(row["daily_token_limit"]),
        secret_name=row["secret_name"],
    )


def _get_cloud_allowed(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (PRIVACY_SETTING_KEY,)).fetchone()
    if row is None:
        return False
    return bool(json.loads(row["value_json"]))


def _get_usage(conn: sqlite3.Connection, provider_id: str, day: str) -> tuple[int, int]:
    row = conn.execute(
        "SELECT requests_used, tokens_used FROM provider_usage WHERE provider_id = ? AND day_utc = ?",
        (provider_id, day),
    ).fetchone()
    if row is None:
        return 0, 0
    return int(row["requests_used"]), int(row["tokens_used"])


def _row_to_public_dict(row: sqlite3.Row, usage: tuple[int, int]) -> dict[str, object]:
    return {
        "id": row["id"],
        "name": row["name"],
        "adapter": row["adapter"],
        "base_url": row["base_url"],
        "endpoint_path": row["endpoint_path"],
        "model": row["model"],
        "is_cloud": bool(row["is_cloud"]),
        "priority": row["priority"],
        "enabled": bool(row["enabled"]),
        "timeout_s": row["timeout_s"],
        "max_tokens": row["max_tokens"],
        "temperature": row["temperature"],
        "daily_request_limit": row["daily_request_limit"],
        "daily_token_limit": row["daily_token_limit"],
        "api_key_configured": bool(row["secret_name"]),
        "usage_today": {"requests_used": usage[0], "tokens_used": usage[1]},
        "updated_at": row["updated_at"],
    }


@router.get("")
def list_providers(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    day = _today_utc()
    with request.app.state.db.session() as conn:
        cloud_allowed = _get_cloud_allowed(conn)
        rows = conn.execute("SELECT * FROM ai_providers ORDER BY priority ASC, id ASC").fetchall()
        items = [_row_to_public_dict(r, _get_usage(conn, r["id"], day)) for r in rows]
    return {"allow_cloud_data": cloud_allowed, "providers": items}


@router.post("/privacy")
def set_cloud_privacy(
    payload: PrivacyRequest,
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
            (PRIVACY_SETTING_KEY, json.dumps(payload.allow_cloud_data), admin.id, utc_now_iso()),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="providers.privacy.update",
            target=PRIVACY_SETTING_KEY,
            result="ok",
            details={"allow_cloud_data": payload.allow_cloud_data},
        )
    return {"allow_cloud_data": payload.allow_cloud_data}


def _validate_provider_payload(payload: ProviderWriteRequest) -> str:
    if payload.adapter not in ALLOWED_ADAPTERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"adapter must be one of: {', '.join(sorted(ALLOWED_ADAPTERS))}",
        )
    try:
        return validate_provider_url(payload.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_provider(
    payload: ProviderWriteRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    if not payload.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="id is required")
    clean_url = _validate_provider_payload(payload)
    secret_name = f"provider_key_{payload.id}" if payload.api_key else None
    now = utc_now_iso()
    try:
        with request.app.state.db.session() as conn:
            if payload.api_key:
                request.app.state.secrets_store.set_secret(conn, secret_name or "", payload.api_key, admin.id)
            conn.execute(
                """
                INSERT INTO ai_providers (
                    id, name, adapter, base_url, endpoint_path, model, is_cloud, priority,
                    enabled, timeout_s, max_tokens, temperature, daily_request_limit,
                    daily_token_limit, secret_name, updated_by, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.id,
                    payload.name,
                    payload.adapter,
                    clean_url,
                    payload.endpoint_path,
                    payload.model,
                    1 if payload.is_cloud else 0,
                    payload.priority,
                    1 if payload.enabled else 0,
                    payload.timeout_s,
                    payload.max_tokens,
                    payload.temperature,
                    payload.daily_request_limit,
                    payload.daily_token_limit,
                    secret_name,
                    admin.id,
                    now,
                ),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="providers.create",
                target=payload.id,
                result="ok",
                details={"adapter": payload.adapter, "is_cloud": payload.is_cloud},
            )
            row = conn.execute("SELECT * FROM ai_providers WHERE id = ?", (payload.id,)).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Provider id already exists")
    assert row is not None
    return _row_to_public_dict(row, (0, 0))


@router.put("/{provider_id}")
def update_provider(
    provider_id: str,
    payload: ProviderWriteRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    clean_url = _validate_provider_payload(payload)
    day = _today_utc()
    with request.app.state.db.session() as conn:
        existing = conn.execute("SELECT * FROM ai_providers WHERE id = ?", (provider_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
        secret_name = existing["secret_name"]
        if payload.api_key:
            secret_name = f"provider_key_{provider_id}"
            request.app.state.secrets_store.set_secret(conn, secret_name, payload.api_key, admin.id)
        conn.execute(
            """
            UPDATE ai_providers
            SET name = ?, adapter = ?, base_url = ?, endpoint_path = ?, model = ?,
                is_cloud = ?, priority = ?, enabled = ?, timeout_s = ?, max_tokens = ?,
                temperature = ?, daily_request_limit = ?, daily_token_limit = ?,
                secret_name = ?, updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.name,
                payload.adapter,
                clean_url,
                payload.endpoint_path,
                payload.model,
                1 if payload.is_cloud else 0,
                payload.priority,
                1 if payload.enabled else 0,
                payload.timeout_s,
                payload.max_tokens,
                payload.temperature,
                payload.daily_request_limit,
                payload.daily_token_limit,
                secret_name,
                admin.id,
                utc_now_iso(),
                provider_id,
            ),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="providers.update",
            target=provider_id,
            result="ok",
        )
        row = conn.execute("SELECT * FROM ai_providers WHERE id = ?", (provider_id,)).fetchone()
        usage = _get_usage(conn, provider_id, day)
    assert row is not None
    return _row_to_public_dict(row, usage)


@router.delete("/{provider_id}")
def delete_provider(
    provider_id: str,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, str]:
    with request.app.state.db.session() as conn:
        cur = conn.execute("DELETE FROM ai_providers WHERE id = ?", (provider_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="providers.delete",
            target=provider_id,
            result="ok",
        )
    return {"status": "deleted", "id": provider_id}


@router.post("/{provider_id}/test")
def test_provider(
    provider_id: str,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    with request.app.state.db.session() as conn:
        row = conn.execute("SELECT * FROM ai_providers WHERE id = ?", (provider_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
        cloud_allowed = _get_cloud_allowed(conn)
        cfg = _row_to_config(row)
        api_key = request.app.state.secrets_store.get_secret(conn, cfg.secret_name) if cfg.secret_name else None

    if cfg.is_cloud and not cloud_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cloud data sharing is disabled by privacy policy",
        )
    transport = getattr(request.app.state, "provider_transport", None)
    try:
        res = build_adapter(cfg.adapter).test_auth(api_key, cfg, transport=transport)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=type(exc).__name__)
    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=actor.id,
            actor_role=actor.role,
            action="providers.test",
            target=provider_id,
            result="ok",
        )
    return res


@router.post("/generate")
def generate_with_fallback(
    payload: GenerateRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    day = _today_utc()
    with request.app.state.db.session() as conn:
        cloud_allowed = _get_cloud_allowed(conn)
        rows = conn.execute("SELECT * FROM ai_providers ORDER BY priority ASC, id ASC").fetchall()
        configs = [_row_to_config(r) for r in rows]

        def _get_secret(name: str | None) -> str | None:
            return request.app.state.secrets_store.get_secret(conn, name) if name else None

        def _check_quota(cfg: ProviderConfig) -> tuple[bool, str]:
            reqs, toks = _get_usage(conn, cfg.id, day)
            if cfg.daily_request_limit > 0 and reqs >= cfg.daily_request_limit:
                return False, "daily_request_limit_reached"
            if cfg.daily_token_limit > 0 and toks >= cfg.daily_token_limit:
                return False, "daily_token_limit_reached"
            return True, ""

        def _record_usage(pid: str, tokens: int) -> None:
            conn.execute(
                """
                INSERT INTO provider_usage (provider_id, day_utc, requests_used, tokens_used)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(provider_id, day_utc) DO UPDATE SET
                    requests_used = requests_used + 1,
                    tokens_used = tokens_used + excluded.tokens_used
                """,
                (pid, day, max(0, int(tokens))),
            )

        transport = getattr(request.app.state, "provider_transport", None)
        result = select_and_invoke_with_fallback(
            configs,
            prompt=payload.prompt,
            cloud_allowed=cloud_allowed,
            get_secret=_get_secret,
            check_quota=_check_quota,
            record_usage=_record_usage,
            transport=transport,
        )
        record_audit(
            conn,
            actor_user_id=actor.id,
            actor_role=actor.role,
            action="providers.generate",
            target=result["provider_used"] or "none",
            result="ok" if result["ok"] else "failed",
            details={"attempts": result["attempts"]},
        )
    return result
