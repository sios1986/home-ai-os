"""Safe ActionEngine: single authorized gateway for domotics mutations with verification."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from app.actions.backends import DomoticsBackend
from app.audit import record_audit
from app.db.migrations import utc_now_iso
from intelligence.intent_router import normalize_lang

ALLOWED_SERVICES: dict[str, frozenset[str]] = {
    "light": frozenset({"turn_on", "turn_off"}),
    "switch": frozenset({"turn_on", "turn_off"}),
    "scene": frozenset({"turn_on"}),
    "lock": frozenset({"lock", "unlock"}),
    "homeassistant": frozenset({"turn_off"}),
}

EXPECTED_STATES: dict[str, str] = {
    "turn_on": "on",
    "turn_off": "off",
    "lock": "locked",
    "unlock": "unlocked",
}

CONFIRMATION_TTL_MINUTES = 5


def _entity_label(entity: dict[str, Any], lang: str) -> str:
    return str(entity.get("name_en" if lang == "en" else "name_es") or entity["entity_id"])


def _translate_state(state: str, lang: str) -> str:
    if lang == "en":
        return {"on": "on", "off": "off", "locked": "locked", "unlocked": "unlocked", "active": "active"}.get(state, state)
    return {"on": "encendida", "off": "apagada", "locked": "bloqueada", "unlocked": "desbloqueada", "active": "activa"}.get(state, state)


class ActionEngine:
    def __init__(self, backend: DomoticsBackend) -> None:
        self.backend = backend

    def create_confirmation(
        self,
        conn: sqlite3.Connection,
        *,
        user_id: int,
        action: dict[str, Any],
    ) -> tuple[str, str]:
        token = secrets.token_urlsafe(16)
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)).isoformat()
        conn.execute(
            """
            INSERT INTO pending_confirmations (token, user_id, action_json, expires_at, used_at, created_at)
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (token, user_id, json.dumps(action, ensure_ascii=False), expires_at, utc_now_iso()),
        )
        return token, expires_at

    def execute_verified(
        self,
        conn: sqlite3.Connection,
        *,
        user_id: int,
        user_role: str,
        domain: str,
        service: str,
        entity_id: str,
        language: str = "es",
    ) -> dict[str, Any]:
        lang = normalize_lang(language)
        if domain not in ALLOWED_SERVICES or service not in ALLOWED_SERVICES[domain]:
            record_audit(
                conn,
                actor_user_id=user_id,
                actor_role=user_role,
                action=f"domotics.{domain}.{service}",
                target=entity_id,
                result="denied",
                details={"reason": "disallowed_service"},
            )
            msg = "Action is not allowed by safety policy." if lang == "en" else "La acción no está permitida por la política de seguridad."
            return {"ok": False, "verified": False, "message": msg}

        if domain == "lock" and user_role not in {"administrador", "tecnico", "usuario"}:
            record_audit(
                conn,
                actor_user_id=user_id,
                actor_role=user_role,
                action=f"domotics.{domain}.{service}",
                target=entity_id,
                result="denied",
                details={"reason": "invalid_role"},
            )
            msg = "Insufficient permissions for this device." if lang == "en" else "Permisos insuficientes para este dispositivo."
            return {"ok": False, "verified": False, "message": msg}

        before = self.backend.get_state(entity_id)
        if before is None:
            record_audit(
                conn,
                actor_user_id=user_id,
                actor_role=user_role,
                action=f"domotics.{domain}.{service}",
                target=entity_id,
                result="not_found",
            )
            msg = f"Device '{entity_id}' was not found." if lang == "en" else f"No encontré el dispositivo '{entity_id}'."
            return {"ok": False, "verified": False, "message": msg}

        ok = self.backend.execute_service(domain, service, entity_id)
        after = self.backend.get_state(entity_id)
        observed = str(after["state"]) if after else "unknown"
        expected = "active" if domain == "scene" else EXPECTED_STATES.get(service, "")
        verified = bool(ok and after is not None and observed == expected)

        record_audit(
            conn,
            actor_user_id=user_id,
            actor_role=user_role,
            action=f"domotics.{domain}.{service}",
            target=entity_id,
            result="ok" if verified else "unverified",
            details={"expected": expected, "observed": observed, "executed": ok},
        )

        label = _entity_label(before, lang)
        if verified:
            st_txt = _translate_state(observed, lang)
            msg = (
                f"Done and verified: {label} is now {st_txt}."
                if lang == "en"
                else f"Listo y verificado: {label} ahora está {st_txt}."
            )
        else:
            msg = (
                f"Could not verify the requested change on {label} (current state: {observed})."
                if lang == "en"
                else f"No pude verificar el cambio en {label} (estado real actual: {observed})."
            )

        return {
            "ok": verified,
            "verified": verified,
            "entity_id": entity_id,
            "observed_state": observed,
            "expected_state": expected,
            "message": msg,
        }
