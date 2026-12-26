"""Audit trail writer helper (never logs plaintext secrets)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.db.migrations import utc_now_iso

_REDACTED_KEYS = frozenset({"password", "token", "secret", "api_key", "value", "ciphertext", "pairing_code"})


def _sanitize(details: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in details.items():
        if k.lower() in _REDACTED_KEYS:
            out[k] = "[REDACTED]"
        elif isinstance(v, dict):
            out[k] = _sanitize(v)
        else:
            out[k] = v
    return out


def record_audit(
    conn: sqlite3.Connection,
    *,
    actor_user_id: int | None,
    actor_role: str,
    action: str,
    target: str,
    result: str,
    details: dict[str, Any] | None = None,
) -> None:
    safe_details = _sanitize(details or {})
    conn.execute(
        """
        INSERT INTO audit_log (actor_user_id, actor_role, action, target, result, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor_user_id,
            actor_role,
            action,
            target,
            result,
            json.dumps(safe_details, ensure_ascii=False),
            utc_now_iso(),
        ),
    )
