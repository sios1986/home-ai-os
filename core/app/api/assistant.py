"""Bilingual (es/en) conversational assistant and verified action confirmation API."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.actions.engine import ActionEngine, _entity_label, _translate_state
from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user
from intelligence.intent_router import (
    format_room,
    normalize_lang,
    route_intent,
    trim_history,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])

MAX_HISTORY_TURNS = 6


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: str | None = None  # 'es' | 'en' (defaults to saved setup locale)


class ConfirmRequest(BaseModel):
    confirmation_token: str = Field(min_length=8)
    approve: bool = True
    language: str | None = None


def _resolve_language(conn: sqlite3.Connection, requested: str | None) -> str:
    if requested:
        return normalize_lang(requested)
    setting_row = conn.execute("SELECT value_json FROM settings WHERE key = 'ui_language'").fetchone()
    if setting_row is not None:
        return normalize_lang(str(json.loads(setting_row["value_json"])))
    row = conn.execute("SELECT data_json FROM setup_state WHERE id = 1").fetchone()
    if row is not None:
        data = json.loads(row["data_json"])
        home = data.get("home") or {}
        if home.get("locale"):
            return normalize_lang(str(home["locale"]))
    return "es"


def _save_turn(conn: sqlite3.Connection, user_id: int, user_text: str, assistant_text: str) -> None:
    now = utc_now_iso()
    conn.execute(
        "INSERT INTO conversation_history (user_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
        (user_id, user_text, now),
    )
    conn.execute(
        "INSERT INTO conversation_history (user_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
        (user_id, assistant_text, now),
    )


@router.get("/entities")
def list_entities(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return request.app.state.domotics_backend.list_entities()


@router.get("/history")
def get_history(
    request: Request,
    limit: int = Query(default=MAX_HISTORY_TURNS, ge=1, le=20),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, role, content, created_at
            FROM conversation_history
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user.id, limit),
        ).fetchall()
    return trim_history([dict(r) for r in reversed(rows)], max_turns=limit)


@router.post("/message")
def handle_message(
    payload: MessageRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    backend = request.app.state.domotics_backend
    engine: ActionEngine = request.app.state.action_engine
    entities = backend.list_entities()
    entity_map = {e["entity_id"]: e for e in entities}

    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, payload.language)
        routed = route_intent(payload.text, entities, language=lang)

        if routed.status == "blocked":
            record_audit(
                conn,
                actor_user_id=user.id,
                actor_role=user.role,
                action="assistant.blocked",
                target=routed.reason,
                result="denied",
            )
            msg = (
                "I cannot execute system commands or access credentials for security reasons."
                if lang == "en"
                else "No puedo ejecutar comandos del sistema ni acceder a credenciales por seguridad."
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {
                "status": "blocked",
                "language": lang,
                "verified": False,
                "message": msg,
            }

        if routed.status == "ambiguous":
            rooms = [
                format_room(entity_map[cid].get("room"), lang) or _entity_label(entity_map[cid], lang)
                for cid in routed.candidates
                if cid in entity_map
            ]
            opts = ", ".join(rooms)
            msg = (
                f"Which room or device did you mean? Available options: {opts}."
                if lang == "en"
                else f"¿De qué habitación o dispositivo? Opciones disponibles: {opts}."
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {
                "status": "ambiguous",
                "language": lang,
                "candidates": list(routed.candidates),
                "message": msg,
            }

        if routed.status == "not_found":
            msg = (
                "I could not find a matching device for that request."
                if lang == "en"
                else "No encontré un dispositivo que coincida con tu solicitud."
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {"status": "not_found", "language": lang, "message": msg}

        if routed.status == "unknown":
            msg = (
                "I did not recognize a direct home command. Try asking about a light, switch, sensor, scene, or lock."
                if lang == "en"
                else "No reconocí un comando doméstico directo. Prueba consultar o controlar una luz, interruptor, sensor, escena o cerradura."
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {"status": "unknown", "language": lang, "message": msg}

        # Read-only query_state
        if routed.intent == "query_state" and routed.entity_id:
            ent = backend.get_state(routed.entity_id)
            if ent is None:
                msg = (
                    "Could not read the real state of that device."
                    if lang == "en"
                    else "No pude leer el estado real de ese dispositivo."
                )
                _save_turn(conn, user.id, payload.text, msg)
                return {"status": "error", "language": lang, "verified": False, "message": msg}
            label = _entity_label(entity_map.get(routed.entity_id, ent), lang)
            state_txt = _translate_state(str(ent["state"]), lang)
            msg = (
                f"{label} is currently {state_txt}."
                if lang == "en"
                else f"{label}: {state_txt}."
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {
                "status": "ok",
                "language": lang,
                "entity_id": routed.entity_id,
                "state": ent["state"],
                "verified": True,
                "message": msg,
            }

        # Sensitive action -> require explicit one-time confirmation
        if routed.sensitive and routed.domain and routed.service and routed.entity_id:
            action = {
                "domain": routed.domain,
                "service": routed.service,
                "entity_id": routed.entity_id,
            }
            c_token, expires_at = engine.create_confirmation(conn, user_id=user.id, action=action)
            target_label = (
                ("all lights" if lang == "en" else "todas las luces")
                if routed.entity_id == "group.all_lights"
                else _entity_label(entity_map.get(routed.entity_id, {"entity_id": routed.entity_id}), lang)
            )
            msg = (
                f"This is a sensitive action ({routed.service} on {target_label}). Please confirm to continue."
                if lang == "en"
                else f"Esta es una acción sensible ({routed.service} en {target_label}). Confirma para continuar."
            )
            record_audit(
                conn,
                actor_user_id=user.id,
                actor_role=user.role,
                action="assistant.confirmation_requested",
                target=routed.entity_id,
                result="pending",
            )
            _save_turn(conn, user.id, payload.text, msg)
            return {
                "status": "requires_confirmation",
                "language": lang,
                "confirmation_token": c_token,
                "expires_at": expires_at,
                "action": action,
                "message": msg,
            }

        # Direct verified action via ActionEngine
        assert routed.domain and routed.service and routed.entity_id
        res = engine.execute_verified(
            conn,
            user_id=user.id,
            user_role=user.role,
            domain=routed.domain,
            service=routed.service,
            entity_id=routed.entity_id,
            language=lang,
        )
        _save_turn(conn, user.id, payload.text, str(res["message"]))
        return {
            "status": "ok" if res["verified"] else "unverified",
            "language": lang,
            **res,
        }


@router.post("/confirm")
def confirm_action(
    payload: ConfirmRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    engine: ActionEngine = request.app.state.action_engine
    denied_detail: str | None = None
    denied_code = status.HTTP_403_FORBIDDEN

    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, payload.language)
        row = conn.execute(
            "SELECT * FROM pending_confirmations WHERE token = ?",
            (payload.confirmation_token,),
        ).fetchone()
        if row is None:
            denied_detail = "Confirmation token not found"
            denied_code = status.HTTP_404_NOT_FOUND
        elif int(row["user_id"]) != user.id:
            denied_detail = "Confirmation token belongs to another user"
            record_audit(
                conn,
                actor_user_id=user.id,
                actor_role=user.role,
                action="assistant.confirm",
                target="foreign_token",
                result="denied",
            )
        elif row["used_at"] is not None:
            denied_detail = "Confirmation token was already used"
            denied_code = status.HTTP_409_CONFLICT
        elif datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            denied_detail = "Confirmation token has expired"
            denied_code = status.HTTP_410_GONE
        else:
            conn.execute(
                "UPDATE pending_confirmations SET used_at = ? WHERE token = ?",
                (utc_now_iso(), payload.confirmation_token),
            )
            action = json.loads(row["action_json"])
            if not payload.approve:
                record_audit(
                    conn,
                    actor_user_id=user.id,
                    actor_role=user.role,
                    action="assistant.confirm",
                    target=str(action.get("entity_id", "")),
                    result="cancelled",
                )
                msg = "Action cancelled." if lang == "en" else "Acción cancelada."
                return {"status": "cancelled", "language": lang, "verified": False, "message": msg}

            res = engine.execute_verified(
                conn,
                user_id=user.id,
                user_role=user.role,
                domain=action["domain"],
                service=action["service"],
                entity_id=action["entity_id"],
                language=lang,
            )
            return {
                "status": "ok" if res["verified"] else "unverified",
                "language": lang,
                **res,
            }

    assert denied_detail is not None
    raise HTTPException(status_code=denied_code, detail=denied_detail)


class DirectActionRequest(BaseModel):
    entity_id: str = Field(min_length=3, max_length=128)
    service: str = Field(min_length=2, max_length=32)
    language: str | None = None


@router.post("/action")
def direct_entity_action(
    payload: DirectActionRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Execute a Dashboard card action strictly through ActionEngine (with confirmation for sensitive entities)."""
    backend = request.app.state.domotics_backend
    engine: ActionEngine = request.app.state.action_engine
    ent = backend.get_state(payload.entity_id)
    if ent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found")
    domain = str(ent.get("domain") or payload.entity_id.split(".", 1)[0])
    is_sensitive = domain == "lock" or payload.entity_id == "group.all_lights"

    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, payload.language)
        if is_sensitive:
            action = {"domain": domain, "service": payload.service, "entity_id": payload.entity_id}
            c_token, expires_at = engine.create_confirmation(conn, user_id=user.id, action=action)
            label = _entity_label(ent, lang)
            msg = (
                f"Confirm sensitive action ({payload.service} on {label})."
                if lang == "en"
                else f"Confirma la acción sensible ({payload.service} en {label})."
            )
            record_audit(
                conn,
                actor_user_id=user.id,
                actor_role=user.role,
                action="assistant.confirmation_requested",
                target=payload.entity_id,
                result="pending",
            )
            return {
                "status": "requires_confirmation",
                "language": lang,
                "confirmation_token": c_token,
                "expires_at": expires_at,
                "action": action,
                "message": msg,
            }

        res = engine.execute_verified(
            conn,
            user_id=user.id,
            user_role=user.role,
            domain=domain,
            service=payload.service,
            entity_id=payload.entity_id,
            language=lang,
        )
        return {"status": "ok" if res["verified"] else "unverified", "language": lang, **res}
