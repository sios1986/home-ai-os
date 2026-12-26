"""Authentication routes: one-time bootstrap, login, logout, and current user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import (
    AuthenticatedUser,
    create_session,
    get_current_user,
    mark_bootstrap_complete,
    verify_and_complete_bootstrap,
)
from app.security.passwords import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class BootstrapRequest(BaseModel):
    pairing_code: str = Field(min_length=6)
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/bootstrap", status_code=status.HTTP_201_CREATED)
def bootstrap_admin(payload: BootstrapRequest, request: Request) -> dict[str, object]:
    client_ip = request.client.host if request.client else "unknown"
    if not request.app.state.rate_limiter.allow(f"bootstrap:{client_ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many bootstrap attempts; please wait",
        )
    db = request.app.state.db
    settings = request.app.state.settings
    denied = False
    with db.session() as conn:
        if not verify_and_complete_bootstrap(conn, payload.pairing_code):
            record_audit(
                conn,
                actor_user_id=None,
                actor_role="anonymous",
                action="auth.bootstrap",
                target=payload.username,
                result="denied",
            )
            denied = True
        else:
            now = utc_now_iso()
            cursor = conn.execute(
                """
                INSERT INTO users (username, role, password_hash, is_active, created_at, updated_at)
                VALUES (?, 'administrador', ?, 1, ?, ?)
                """,
                (payload.username, hash_password(payload.password), now, now),
            )
            user_id = int(cursor.lastrowid)
            mark_bootstrap_complete(conn, settings.resolved_pairing_code_file)
            token, expires_at = create_session(conn, user_id, settings.session_ttl_hours)
            record_audit(
                conn,
                actor_user_id=user_id,
                actor_role="administrador",
                action="auth.bootstrap",
                target=payload.username,
                result="ok",
            )
    if denied:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid pairing code or bootstrap already completed",
        )
    return {
        "user": {"id": user_id, "username": payload.username, "role": "administrador"},
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request) -> dict[str, object]:
    client_ip = request.client.host if request.client else "unknown"
    if not request.app.state.rate_limiter.allow(f"login:{client_ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts; please wait",
        )
    db = request.app.state.db
    settings = request.app.state.settings
    denied = False
    with db.session() as conn:
        row = conn.execute(
            "SELECT id, username, role, password_hash, is_active FROM users WHERE username = ?",
            (payload.username,),
        ).fetchone()
        if row is None or not row["is_active"] or not verify_password(payload.password, row["password_hash"]):
            record_audit(
                conn,
                actor_user_id=row["id"] if row else None,
                actor_role=row["role"] if row else "anonymous",
                action="auth.login",
                target=payload.username,
                result="denied",
            )
            denied = True
        else:
            token, expires_at = create_session(conn, int(row["id"]), settings.session_ttl_hours)
            record_audit(
                conn,
                actor_user_id=int(row["id"]),
                actor_role=row["role"],
                action="auth.login",
                target=row["username"],
                result="ok",
            )
    if denied:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    return {
        "user": {"id": row["id"], "username": row["username"], "role": row["role"]},
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
    }


@router.post("/logout")
def logout(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    db = request.app.state.db
    with db.session() as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id = ?",
            (utc_now_iso(), user.session_id),
        )
        record_audit(
            conn,
            actor_user_id=user.id,
            actor_role=user.role,
            action="auth.logout",
            target=user.username,
            result="ok",
        )
    return {"status": "logged_out"}


@router.get("/me")
def me(user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, object]:
    return {"id": user.id, "username": user.username, "role": user.role}
