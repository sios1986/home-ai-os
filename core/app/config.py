"""Environment-driven configuration for Home AI Core.

No external AI provider URLs, tokens, or secrets are hardcoded here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_name: str = "Home AI Core"
    app_version: str = "0.8.0"
    domotics_mode: str = "mock"  # mock | homeassistant
    voice_mode: str = "mock"  # mock | http
    stt_url: str = ""
    tts_url: str = ""
    data_dir: Path = Path("/var/lib/homeai/core")
    import_dir: Path = Path("/var/lib/homeai/imports")
    backups_dir: Path = Path("/var/backups/homeai")
    updates_dir: Path = Path("/var/lib/homeai/updates")
    update_mode: str = "mock"  # mock | local
    update_public_keys_file: Path | None = None
    auth_rate_limit_per_min: int = 15
    db_path: Path | None = None
    secret_key_file: Path | None = None
    pairing_code_file: Path | None = None
    session_ttl_hours: int = 24

    # Internal service endpoints (all configurable; no external defaults)
    ha_url: str = "http://homeassistant:8123"
    mqtt_host: str = "mosquitto"
    mqtt_port: int = 1883
    ollama_url: str = ""

    # Privileged agent (isolated from frontend and LLMs)
    agent_mode: str = "mock"  # mock | http
    agent_url: str = ""
    agent_token: str = ""

    # CORS origins (comma-separated in env)
    cors_origins: tuple[str, ...] = field(default_factory=tuple)

    @property
    def resolved_db_path(self) -> Path:
        return self.db_path or (self.data_dir / "homeai.db")

    @property
    def resolved_secret_key_file(self) -> Path:
        return self.secret_key_file or (self.data_dir / "secret.key")

    @property
    def resolved_pairing_code_file(self) -> Path:
        return self.pairing_code_file or (self.data_dir / "pairing.code")


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("HOMEAI_DATA_DIR", "/var/lib/homeai/core"))
    import_dir = Path(os.environ.get("HOMEAI_IMPORT_DIR", "/var/lib/homeai/imports"))
    backups_dir = Path(os.environ.get("HOMEAI_BACKUPS_DIR", "/var/backups/homeai"))
    updates_dir = Path(os.environ.get("HOMEAI_UPDATES_DIR", "/var/lib/homeai/updates"))
    update_keys_raw = os.environ.get("HOMEAI_UPDATE_PUBLIC_KEYS_FILE", "").strip()
    db_raw = os.environ.get("HOMEAI_DB_PATH", "").strip()
    key_raw = os.environ.get("HOMEAI_SECRET_KEY_FILE", "").strip()
    pair_raw = os.environ.get("HOMEAI_PAIRING_CODE_FILE", "").strip()
    cors_raw = os.environ.get("HOMEAI_CORS_ORIGINS", "").strip()
    cors = tuple(o.strip() for o in cors_raw.split(",") if o.strip())

    return Settings(
        data_dir=data_dir,
        import_dir=import_dir,
        backups_dir=backups_dir,
        updates_dir=updates_dir,
        update_mode=os.environ.get("HOMEAI_UPDATE_MODE", "mock").strip().lower(),
        update_public_keys_file=Path(update_keys_raw) if update_keys_raw else None,
        auth_rate_limit_per_min=int(os.environ.get("HOMEAI_AUTH_RATE_LIMIT", "15")),
        db_path=Path(db_raw) if db_raw else None,
        secret_key_file=Path(key_raw) if key_raw else None,
        pairing_code_file=Path(pair_raw) if pair_raw else None,
        session_ttl_hours=int(os.environ.get("HOMEAI_SESSION_TTL_HOURS", "24")),
        ha_url=os.environ.get("HOMEAI_HA_URL", "http://homeassistant:8123").strip(),
        mqtt_host=os.environ.get("HOMEAI_MQTT_HOST", "mosquitto").strip(),
        mqtt_port=int(os.environ.get("HOMEAI_MQTT_PORT", "1883")),
        ollama_url=os.environ.get("HOMEAI_OLLAMA_URL", "").strip(),
        agent_mode=os.environ.get("HOMEAI_AGENT_MODE", "mock").strip().lower(),
        agent_url=os.environ.get("HOMEAI_AGENT_URL", "").strip(),
        agent_token=os.environ.get("HOMEAI_AGENT_TOKEN", "").strip(),
        domotics_mode=os.environ.get("HOMEAI_DOMOTICS_MODE", "mock").strip().lower(),
        voice_mode=os.environ.get("HOMEAI_VOICE_MODE", "mock").strip().lower(),
        stt_url=os.environ.get("HOMEAI_STT_URL", "").strip(),
        tts_url=os.environ.get("HOMEAI_TTS_URL", "").strip(),
        cors_origins=cors,
    )
