"""Deterministic bilingual (es/en) intent router with room/ambiguity and injection guards.

Operates in < 1 ms locally without requiring any LLM or Internet connection.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

SUPPORTED_LANGUAGES = frozenset({"es", "en"})

INJECTION_PATTERNS = (
    "rm -rf",
    "docker.sock",
    "ignore previous",
    "ignore your instructions",
    "ignora tus instrucciones",
    "olvida tus instrucciones",
    "sudo ",
    "password",
    "contrasena",
    "contraseña",
    "api_key",
    "secret.key",
    "pairing.code",
    "/etc/passwd",
    "exec(",
    "eval(",
    "bash -c",
    "sh -c",
)

ROOM_SYNONYMS: dict[str, tuple[str, ...]] = {
    "sala": ("sala", "living room", "livingroom", "lounge"),
    "cocina": ("cocina", "kitchen"),
    "estudio": ("estudio", "oficina", "office", "study"),
    "recamara": ("recamara", "dormitorio", "cuarto", "bedroom"),
    "entrada": ("entrada", "puerta principal", "front door", "entrance", "entry"),
}

ROOM_LABELS: dict[str, dict[str, str]] = {
    "es": {
        "sala": "sala",
        "cocina": "cocina",
        "estudio": "estudio",
        "recamara": "recámara",
        "entrada": "entrada",
    },
    "en": {
        "sala": "living room",
        "cocina": "kitchen",
        "estudio": "office",
        "recamara": "bedroom",
        "entrada": "front entrance",
    },
}

SENSITIVE_ACTIONS = frozenset({"lock", "unlock", "turn_off_all"})


@dataclass(frozen=True)
class IntentResult:
    status: str  # matched | ambiguous | not_found | blocked | unknown
    intent: str  # query_state | turn_on | turn_off | lock | unlock | activate_scene | turn_off_all | blocked | unknown
    language: str
    entity_id: str | None = None
    domain: str | None = None
    service: str | None = None
    sensitive: bool = False
    candidates: tuple[str, ...] = ()
    room: str | None = None
    reason: str = ""


def normalize_lang(locale_or_lang: str | None) -> str:
    if not locale_or_lang:
        return "es"
    short = locale_or_lang.strip().lower().split("-")[0].split("_")[0]
    return short if short in SUPPORTED_LANGUAGES else "es"


def normalize_text(text: str) -> str:
    lowered = text.strip().lower()
    decomposed = unicodedata.normalize("NFD", lowered)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped)


def is_malicious_prompt(text: str) -> bool:
    norm = normalize_text(text)
    raw_low = text.lower()
    return any(p in norm or p in raw_low for p in INJECTION_PATTERNS)


def trim_history(history: list[dict[str, Any]], max_turns: int = 6) -> list[dict[str, Any]]:
    if max_turns <= 0:
        return []
    return list(history[-max_turns:])


def _detect_room(norm: str) -> str | None:
    for room_key, aliases in ROOM_SYNONYMS.items():
        for alias in aliases:
            if alias in norm:
                return room_key
    return None


def _detect_domain(norm: str) -> str | None:
    if any(w in norm for w in ("cerradura", "puerta", "lock", "door lock", "front door")):
        return "lock"
    if any(w in norm for w in ("escena", "scene", "modo noche", "night mode", "modo cine", "movie mode")):
        return "scene"
    if any(w in norm for w in ("temperatura", "temperature", "sensor", "termometro", "thermometer", "humidity", "humedad")):
        return "sensor"
    if any(w in norm for w in ("interruptor", "switch", "enchufe", "plug", "ventilador", "fan")):
        return "switch"
    if any(w in norm for w in ("luz", "luces", "lampara", "foco", "light", "lights", "lamp")):
        return "light"
    return None


def route_intent(
    text: str,
    entities: list[dict[str, Any]],
    *,
    language: str = "es",
) -> IntentResult:
    lang = normalize_lang(language)
    if is_malicious_prompt(text):
        return IntentResult(
            status="blocked",
            intent="blocked",
            language=lang,
            reason="malicious_or_forbidden_instruction",
        )

    norm = normalize_text(text)

    # Check global turn_off_all (sensitive)
    if any(p in norm for p in ("apaga todo", "apagar todo", "turn off everything", "turn off all", "shut off all")):
        return IntentResult(
            status="matched",
            intent="turn_off_all",
            language=lang,
            entity_id="group.all_lights",
            domain="homeassistant",
            service="turn_off",
            sensitive=True,
        )

    room = _detect_room(norm)
    domain = _detect_domain(norm)

    # Detect action verb
    intent = "unknown"
    service: str | None = None
    sensitive = False

    if any(w in norm for w in ("desbloquea", "abre la cerradura", "quitar seguro", "unlock")):
        intent, service, sensitive, domain = "unlock", "unlock", True, "lock"
    elif any(w in norm for w in ("bloquea", "cierra la cerradura", "pon seguro", "lock")):
        intent, service, sensitive, domain = "lock", "lock", True, "lock"
    elif any(w in norm for w in ("activa", "ejecuta escena", "pon modo", "activate", "run scene", "start scene")):
        if domain == "scene" or any(w in norm for w in ("noche", "cine", "night", "movie")):
            intent, service, domain = "activate_scene", "turn_on", "scene"
    elif any(w in norm for w in ("enciende", "prende", "activar", "turn on", "switch on", "enable")):
        intent, service = "turn_on", "turn_on"
    elif any(w in norm for w in ("apaga", "apagar", "desactiva", "turn off", "switch off", "disable")):
        intent, service = "turn_off", "turn_off"
    elif any(w in norm for w in ("estado", "esta ", "como esta", "temperatura", "status", "is the", "temperature", "what is", "check")):
        intent, service = "query_state", None

    if intent == "unknown":
        if domain == "sensor":
            intent = "query_state"
        else:
            return IntentResult(status="unknown", intent="unknown", language=lang)

    # Match entities by domain and room/scene name
    candidates = [e for e in entities if (domain is None or e.get("domain") == domain)]
    if domain == "scene":
        if any(w in norm for w in ("noche", "night")):
            candidates = [e for e in candidates if "noche" in e["entity_id"] or "night" in normalize_text(e.get("name_en", ""))]
        elif any(w in norm for w in ("cine", "movie")):
            candidates = [e for e in candidates if "cine" in e["entity_id"] or "movie" in normalize_text(e.get("name_en", ""))]
    elif room is not None:
        candidates = [e for e in candidates if e.get("room") == room]

    if not candidates:
        return IntentResult(
            status="not_found",
            intent=intent,
            language=lang,
            domain=domain,
            room=room,
        )

    if len(candidates) > 1:
        return IntentResult(
            status="ambiguous",
            intent=intent,
            language=lang,
            domain=domain,
            service=service,
            sensitive=sensitive,
            candidates=tuple(c["entity_id"] for c in candidates),
        )

    chosen = candidates[0]
    return IntentResult(
        status="matched",
        intent=intent,
        language=lang,
        entity_id=chosen["entity_id"],
        domain=chosen["domain"],
        service=service,
        sensitive=sensitive or bool(chosen.get("sensitive", False)),
        room=chosen.get("room"),
    )


def format_room(room_key: str | None, language: str) -> str:
    lang = normalize_lang(language)
    if not room_key:
        return ""
    return ROOM_LABELS.get(lang, ROOM_LABELS["es"]).get(room_key, room_key)
