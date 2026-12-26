"""Optional push-to-talk voice API (STT -> IntentRouter/ActionEngine -> TTS) with zero audio retention."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.assistant import MessageRequest, _resolve_language, handle_message
from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from hardware.detector import detect_memory
from hardware.profiles import evaluate_memory_pressure
from intelligence.voice import (
    STT_PROFILES,
    TTS_VOICES,
    check_voice_ram_budget,
    default_voice_for_language,
    validate_audio_payload,
)

router = APIRouter(prefix="/voice", tags=["voice"])

VOICE_SETTINGS_KEY = "voice_config"


class VoiceConfigRequest(BaseModel):
    enabled: bool = False
    stt_profile: str = "whisper-tiny"
    tts_voice: str | None = None
    wake_word_enabled: bool = False


class VoiceCommandRequest(BaseModel):
    audio_b64: str | None = None
    simulated_text: str | None = Field(default=None, max_length=500)
    language: str | None = None


def _current_pressure() -> dict[str, Any]:
    return evaluate_memory_pressure(detect_memory())


def _load_voice_config(conn, lang: str) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (VOICE_SETTINGS_KEY,)).fetchone()
    defaults = {
        "enabled": False,
        "stt_profile": "whisper-tiny",
        "tts_voice": default_voice_for_language(lang),
        "wake_word_enabled": False,
        "retain_audio": False,
    }
    if row is None:
        return defaults
    saved = json.loads(row["value_json"])
    defaults.update(saved)
    defaults["retain_audio"] = False  # enforced zero-retention default
    return defaults


@router.get("/status")
def voice_status(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    pressure = _current_pressure()
    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, None)
        cfg = _load_voice_config(conn, lang)
    stt_entry = next((p for p in STT_PROFILES if p["id"] == cfg["stt_profile"]), STT_PROFILES[0])
    ram_check = check_voice_ram_budget(int(stt_entry["estimated_ram_mb"]) + 140, pressure)
    return {
        "language": lang,
        "config": cfg,
        "ram_check": ram_check,
        "stt_profiles": list(STT_PROFILES),
        "tts_voices": list(TTS_VOICES),
        "mode": request.app.state.settings.voice_mode,
        "push_to_talk_only": not bool(cfg["wake_word_enabled"]),
        "retain_audio": False,
    }


@router.put("/config")
def update_voice_config(
    payload: VoiceConfigRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    valid_stt = {p["id"] for p in STT_PROFILES}
    valid_tts = {v["id"] for v in TTS_VOICES}
    if payload.stt_profile not in valid_stt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"stt_profile must be one of: {', '.join(sorted(valid_stt))}",
        )
    if payload.tts_voice and payload.tts_voice not in valid_tts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"tts_voice must be one of: {', '.join(sorted(valid_tts))}",
        )

    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, None)
        saved = {
            "enabled": payload.enabled,
            "stt_profile": payload.stt_profile,
            "tts_voice": payload.tts_voice or default_voice_for_language(lang),
            "wake_word_enabled": payload.wake_word_enabled,
            "retain_audio": False,
        }
        conn.execute(
            """
            INSERT INTO settings (key, value_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (VOICE_SETTINGS_KEY, json.dumps(saved), admin.id, utc_now_iso()),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="voice.config.update",
            target=VOICE_SETTINGS_KEY,
            result="ok",
            details={"stt_profile": saved["stt_profile"], "enabled": saved["enabled"]},
        )
    return saved


@router.post("/command")
def voice_command(
    payload: VoiceCommandRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    pressure = _current_pressure()
    with request.app.state.db.session() as conn:
        lang = _resolve_language(conn, payload.language)
        cfg = _load_voice_config(conn, lang)

    stt_entry = next((p for p in STT_PROFILES if p["id"] == cfg["stt_profile"]), STT_PROFILES[0])
    ram_check = check_voice_ram_budget(int(stt_entry["estimated_ram_mb"]) + 140, pressure)
    if not ram_check["allowed"]:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=user.id,
                actor_role=user.role,
                action="voice.command",
                target="local_voice",
                result="denied",
                details={"reason": ram_check["reason"]},
            )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=ram_check["reason"])

    voice_backend = request.app.state.voice_backend
    transcript = ""
    if payload.simulated_text:
        transcript = payload.simulated_text.strip()
    elif payload.audio_b64:
        try:
            audio_bytes = base64.b64decode(payload.audio_b64.encode("ascii"), validate=True)
            validate_audio_payload(audio_bytes)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        transcript = voice_backend.transcribe(audio_bytes, lang, cfg["stt_profile"])
        del audio_bytes  # explicit zero-retention disposal
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide audio_b64 or simulated_text",
        )

    # Reuse the exact safe IntentRouter + ActionEngine gateway
    action_result = handle_message(
        MessageRequest(text=transcript, language=lang),
        request,
        user,
    )
    tts_voice = cfg["tts_voice"] or default_voice_for_language(lang)
    audio_out = voice_backend.synthesize(str(action_result["message"]), tts_voice, lang)

    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=user.id,
            actor_role=user.role,
            action="voice.command",
            target=str(action_result.get("entity_id") or action_result["status"]),
            result=str(action_result["status"]),
            details={"language": lang, "retained_audio": False},
        )

    return {
        "language": lang,
        "transcript": transcript,
        "action_result": action_result,
        "tts_voice": tts_voice,
        "tts_mime": "audio/wav",
        "tts_audio_b64": base64.b64encode(audio_out).decode("ascii"),
        "retained_audio": False,
    }
