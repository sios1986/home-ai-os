"""Modular integrations catalog API: read-only controller detection and isolated enable/disable."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from hardware.detector import detect_memory, detect_network, detect_usb
from integrations.manager import (
    check_integration_readiness,
    detect_controllers,
    filter_catalog,
    load_catalog,
)

router = APIRouter(prefix="/catalog/integrations", tags=["catalog-integrations"])


class ToggleIntegrationRequest(BaseModel):
    force: bool = False
    config: dict[str, Any] = {}


def _detect_host_controllers() -> list[dict[str, Any]]:
    return detect_controllers(detect_usb(), detect_network())


@router.get("/controllers")
def list_controllers(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return _detect_host_controllers()


@router.get("")
def list_catalog_integrations(
    request: Request,
    kind: str | None = Query(default=None),
    protocol: str | None = Query(default=None),
    local_only: bool = Query(default=False),
    query: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    catalog = filter_catalog(
        load_catalog(),
        kind=kind,
        protocol=protocol,
        local_only=local_only,
        query=query,
    )
    controllers = _detect_host_controllers()
    avail_mb = int(detect_memory().get("available_bytes", 0) // (1024 ** 2))
    with request.app.state.db.session() as conn:
        rows = conn.execute("SELECT integration_id, enabled, status, updated_at FROM integration_states").fetchall()
    states = {r["integration_id"]: dict(r) for r in rows}

    enriched: list[dict[str, Any]] = []
    for item in catalog:
        st = states.get(item["id"])
        item["enabled"] = bool(st["enabled"]) if st else False
        item["status"] = st["status"] if st else "disabled"
        item["readiness"] = check_integration_readiness(item, controllers, avail_mb)
        enriched.append(item)
    return enriched


@router.post("/{integration_id}/enable")
def enable_integration(
    integration_id: str,
    payload: ToggleIntegrationRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    catalog_map = {m["id"]: m for m in load_catalog()}
    entry = catalog_map.get(integration_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    controllers = _detect_host_controllers()
    avail_mb = int(detect_memory().get("available_bytes", 0) // (1024 ** 2))
    readiness = check_integration_readiness(entry, controllers, avail_mb)
    if not readiness["ready"] and not payload.force:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="integrations.enable",
                target=integration_id,
                result="denied",
                details=readiness,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Integration prerequisites (hardware or safe RAM cushion) are not met; pass force=true to override",
        )

    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO integration_states (integration_id, enabled, config_json, status, updated_by, updated_at)
            VALUES (?, 1, ?, 'enabled', ?, ?)
            ON CONFLICT(integration_id) DO UPDATE SET
                enabled = 1,
                config_json = excluded.config_json,
                status = 'enabled',
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (integration_id, json.dumps(payload.config, ensure_ascii=False), admin.id, now),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="integrations.enable",
            target=integration_id,
            result="ok",
            details={"compose_profile": entry.get("compose_profile")},
        )
    return {
        "integration_id": integration_id,
        "enabled": True,
        "status": "enabled",
        "compose_profile": entry.get("compose_profile"),
        "readiness": readiness,
    }


@router.post("/{integration_id}/disable")
def disable_integration(
    integration_id: str,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    catalog_map = {m["id"]: m for m in load_catalog()}
    if integration_id not in catalog_map:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO integration_states (integration_id, enabled, config_json, status, updated_by, updated_at)
            VALUES (?, 0, '{}', 'disabled', ?, ?)
            ON CONFLICT(integration_id) DO UPDATE SET
                enabled = 0,
                status = 'disabled',
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (integration_id, admin.id, now),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="integrations.disable",
            target=integration_id,
            result="ok",
        )
    return {"integration_id": integration_id, "enabled": False, "status": "disabled"}
