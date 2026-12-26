"""Optional local voice contracts (Whisper-light STT & Piper TTS, metadata only, zero weights)."""

from __future__ import annotations

import base64
import struct
from abc import ABC, abstractmethod
from typing import Any

import httpx

MAX_AUDIO_BYTES = 5 * 1024 * 1024  # 5 MB per push-to-talk clip

STT_PROFILES: tuple[dict[str, Any], ...] = (
    {
        "id": "whisper-tiny",
        "engine": "whisper",
        "languages": ["es", "en"],
        "estimated_ram_mb": 390,
        "recommended_profiles": ["8gb", "16gb", "32gb", "64gb"],
        "notes": "Opción más ligera recomendada para equipos de 8 GB RAM.",
    },
    {
        "id": "whisper-base",
        "engine": "whisper",
        "languages": ["es", "en"],
        "estimated_ram_mb": 720,
        "recommended_profiles": ["16gb", "32gb", "64gb"],
        "notes": "Mayor precisión en ruido ambiente; recomendado desde 16 GB RAM.",
    },
)

TTS_VOICES: tuple[dict[str, Any], ...] = (
    {
        "id": "piper-es_MX-ald",
        "engine": "piper",
        "language": "es",
        "estimated_ram_mb": 140,
        "notes": "Voz local ligera en español (México).",
    },
    {
        "id": "piper-en_US-lessac",
        "engine": "piper",
        "language": "en",
        "estimated_ram_mb": 140,
        "notes": "Lightweight local English (US) voice.",
    },
)


def _minimal_wav_bytes(sample_rate: int = 8000, duration_ms: int = 50) -> bytes:
    num_samples = max(1, int(sample_rate * (duration_ms / 1000.0)))
    data_size = num_samples * 2
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        data_size,
    )
    return header + (b"\x00" * data_size)


def validate_audio_payload(audio_bytes: bytes, *, max_bytes: int = MAX_AUDIO_BYTES) -> None:
    if not audio_bytes:
        raise ValueError("Audio payload is empty")
    if len(audio_bytes) > max_bytes:
        raise ValueError(f"Audio payload exceeds maximum allowed size ({max_bytes} bytes)")


def check_voice_ram_budget(required_ram_mb: int, pressure_info: dict[str, Any]) -> dict[str, Any]:
    level = str(pressure_info.get("level", "normal"))
    budget_mb = int((pressure_info.get("budget") or {}).get("effective_ollama_limit_mb", 0))
    if level == "critical":
        return {
            "allowed": False,
            "reason": "Critical memory pressure; local voice disabled to protect domotics.",
            "required_ram_mb": required_ram_mb,
            "pressure_level": level,
        }
    return {
        "allowed": True,
        "reason": "Memory margin allows optional voice processing.",
        "required_ram_mb": required_ram_mb,
        "available_budget_mb": budget_mb,
        "pressure_level": level,
    }


def default_voice_for_language(language: str) -> str:
    return "piper-en_US-lessac" if language.lower().startswith("en") else "piper-es_MX-ald"


class VoiceBackend(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, language: str, stt_profile: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def synthesize(self, text: str, voice_id: str, language: str) -> bytes:
        raise NotImplementedError


class MockVoiceBackend(VoiceBackend):
    """Safe zero-weight mock backend for development and automated tests."""

    def transcribe(self, audio_bytes: bytes, language: str, stt_profile: str) -> str:
        # If test sends UTF-8 hint bytes prefixed with b"TEXT:", echo it cleanly.
        if audio_bytes.startswith(b"TEXT:"):
            return audio_bytes[5:].decode("utf-8", errors="ignore").strip()
        return "Turn on the living room light" if language == "en" else "Enciende la luz de la sala"

    def synthesize(self, text: str, voice_id: str, language: str) -> bytes:
        return _minimal_wav_bytes()


class HttpVoiceBackend(VoiceBackend):
    """Configurable HTTP backend for optional local/remote Whisper and Piper containers."""

    def __init__(self, stt_url: str, tts_url: str, timeout: float = 15.0) -> None:
        self.stt_url = stt_url.rstrip("/")
        self.tts_url = tts_url.rstrip("/")
        self.timeout = timeout

    def transcribe(self, audio_bytes: bytes, language: str, stt_profile: str) -> str:
        if not self.stt_url:
            raise RuntimeError("STT endpoint is not configured")
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.stt_url}/transcribe",
                json={
                    "audio_b64": base64.b64encode(audio_bytes).decode("ascii"),
                    "language": language,
                    "profile": stt_profile,
                },
            )
            resp.raise_for_status()
            return str(resp.json().get("text", "")).strip()

    def synthesize(self, text: str, voice_id: str, language: str) -> bytes:
        if not self.tts_url:
            raise RuntimeError("TTS endpoint is not configured")
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.tts_url}/synthesize",
                json={"text": text, "voice": voice_id, "language": language},
            )
            resp.raise_for_status()
            return resp.content


def build_voice_backend(mode: str, stt_url: str, tts_url: str) -> VoiceBackend:
    if mode == "http":
        return HttpVoiceBackend(stt_url=stt_url, tts_url=tts_url)
    return MockVoiceBackend()
