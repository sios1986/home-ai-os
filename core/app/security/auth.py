"""Authentication, pairing-code bootstrap, sessions, and RBAC dependencies."""

from __future__ import annotations

import hmac
import os
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from fastapi import Depends, HTTPException, Request, status

from app.db.migrations import utc_now_iso
from app.security.passwords import hash_token

VALID_ROLES = frozenset({"usuario", "administrador", "tecnico"})


@dataclass(frozen=True)
class AuthenticatedUser:
    id: int
    username: str
    role: str
    session_id: int


def ensure_bootstrap_pairing_code(
    conn: sqlite3.Connection, pairing_code_file: Path
) -> str | None:
    """Create a one-time pairing code if no bootstrap record exists yet."""
    row = conn.execute(
        "SELECT id, completed_at FROM bootstrap_state WHERE id = 1"
    ).fetchone()
    if row is not None:
        return None

    pairing_code = secrets.token_urlsafe(12)
    conn.execute(
        "INSERT INTO bootstrap_state (id, pairing_code_hash, completed_at) VALUES (1, ?, NULL)",
        (hash_token(pairing_code),),
    )
    pairing_code_file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(
        str(pairing_code_file),
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    try:
        os.write(fd, (pairing_code + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    return pairing_code


def verify_and_complete_bootstrap(conn: sqlite3.Connection, pairing_code: str) -> bool:
    row = conn.execute(
        "SELECT pairing_code_hash, completed_at FROM bootstrap_state WHERE id = 1"
    ).fetchone()
    if row is None or row["completed_at"] is not None:
        return False
    return hmac.compare_digest(hash_token(pairing_code), row["pairing_code_hash"])


def mark_bootstrap_complete(conn: sqlite3.Connection, pairing_code_file: Path) -> None:
    conn.execute(
        "UPDATE bootstrap_state SET completed_at = ? WHERE id = 1",
        (utc_now_iso(),),
    )
    try:
        if pairing_code_file.exists():
            pairing_code_file.unlink()
    except OSError:
        pass


def create_session(
    conn: sqlite3.Connection, user_id: int, ttl_hours: int
) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat()
    conn.execute(
        """
        INSERT INTO sessions (user_id, token_hash, expires_at, revoked_at, created_at)
        VALUES (?, ?, ?, NULL, ?)
        """,
        (user_id, hash_token(raw_token), expires_at, utc_now_iso()),
    )
    return raw_token, expires_at


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty bearer token",
        )
    return token


def get_current_user(request: Request) -> AuthenticatedUser:
    token = _extract_bearer_token(request)
    token_hash = hash_token(token)
    db = request.app.state.db
    with db.session() as conn:
        row = conn.execute(
            """
            SELECT s.id AS session_id, s.expires_at, s.revoked_at,
                   u.id AS user_id, u.username, u.role, u.is_active
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
    if row is None or row["revoked_at"] is not None or not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked session",
        )
    expires_at = datetime.fromisoformat(row["expires_at"])
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
        )
    return AuthenticatedUser(
        id=row["user_id"],
        username=row["username"],
        role=row["role"],
        session_id=row["session_id"],
    )


def require_roles(*allowed_roles: str) -> Callable[..., AuthenticatedUser]:
    allowed = frozenset(allowed_roles)

    def _checker(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation",
            )
        return user

    return _checker
