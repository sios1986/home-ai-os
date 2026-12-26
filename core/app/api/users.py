"""User management endpoints (administrador only)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, VALID_ROLES, require_roles
from app.security.passwords import hash_password

router = APIRouter(prefix="/users", tags=["users"])


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: str = "usuario"


@router.get("")
def list_users(
    request: Request,
    _admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            "SELECT id, username, role, is_active, created_at, updated_at FROM users ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    if payload.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role must be one of: {', '.join(sorted(VALID_ROLES))}",
        )
    now = utc_now_iso()
    try:
        with request.app.state.db.session() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users (username, role, password_hash, is_active, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (payload.username, payload.role, hash_password(payload.password), now, now),
            )
            user_id = int(cursor.lastrowid)
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="users.create",
                target=payload.username,
                result="ok",
                details={"role": payload.role},
            )
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists",
        )
    return {"id": user_id, "username": payload.username, "role": payload.role, "is_active": 1}
