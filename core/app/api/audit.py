"""Audit log query endpoints (administrador and tecnico only)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, Request

from app.security.auth import AuthenticatedUser, require_roles

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_audit_events(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, actor_user_id, actor_role, action, target, result, details_json, created_at
            FROM audit_log
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "actor_user_id": row["actor_user_id"],
            "actor_role": row["actor_role"],
            "action": row["action"],
            "target": row["target"],
            "result": row["result"],
            "details": json.loads(row["details_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
