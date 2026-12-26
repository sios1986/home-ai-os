"""Service registry and allowlisted privileged agent actions."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from agent.policy import PolicyError
from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles

router = APIRouter(prefix="/services", tags=["services"])


class AgentActionRequest(BaseModel):
    operation: str
    target: str | None = None


@router.get("")
def list_services(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            "SELECT name, kind, endpoint, enabled, status, last_checked_at, meta_json FROM services ORDER BY name"
        ).fetchall()
    return [
        {
            "name": row["name"],
            "kind": row["kind"],
            "endpoint": row["endpoint"],
            "enabled": bool(row["enabled"]),
            "status": row["status"],
            "last_checked_at": row["last_checked_at"],
            "meta": json.loads(row["meta_json"]),
        }
        for row in rows
    ]


@router.post("/{name}/restart")
def restart_service(
    name: str,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    agent = request.app.state.agent
    denied_reason: str | None = None
    result: dict[str, object] = {}
    with request.app.state.db.session() as conn:
        try:
            result = agent.execute("service.restart", name)
        except PolicyError as exc:
            denied_reason = str(exc)
            record_audit(
                conn,
                actor_user_id=actor.id,
                actor_role=actor.role,
                action="agent.service.restart",
                target=name,
                result="denied",
                details={"reason": denied_reason},
            )
        else:
            conn.execute(
                "UPDATE services SET status = ?, last_checked_at = ? WHERE name = ?",
                (result.get("status", "unknown"), utc_now_iso(), name),
            )
            record_audit(
                conn,
                actor_user_id=actor.id,
                actor_role=actor.role,
                action="agent.service.restart",
                target=name,
                result="ok",
            )
    if denied_reason is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=denied_reason)
    return result


@router.post("/agent/execute")
def execute_agent_operation(
    payload: AgentActionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    agent = request.app.state.agent
    denied_reason: str | None = None
    result: dict[str, object] = {}
    with request.app.state.db.session() as conn:
        try:
            result = agent.execute(payload.operation, payload.target)
        except PolicyError as exc:
            denied_reason = str(exc)
            record_audit(
                conn,
                actor_user_id=actor.id,
                actor_role=actor.role,
                action=f"agent.{payload.operation}",
                target=payload.target or "",
                result="denied",
                details={"reason": denied_reason},
            )
        else:
            record_audit(
                conn,
                actor_user_id=actor.id,
                actor_role=actor.role,
                action=f"agent.{payload.operation}",
                target=payload.target or "",
                result="ok",
            )
    if denied_reason is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=denied_reason)
    return result
