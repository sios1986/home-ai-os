"""FastAPI application factory for Home AI Core."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agent.service import AgentBackend, build_agent_backend
from app.actions.backends import (
    DomoticsBackend,
    HomeAssistantDomoticsBackend,
    SimulatedDomoticsBackend,
)
from app.actions.engine import ActionEngine
from app.api import (
    assistant,
    audit,
    auth,
    catalog_integrations,
    hardware,
    health,
    integrations,
    models,
    providers,
    recovery,
    services,
    settings as settings_api,
    setup,
    updates,
    users,
    voice,
)
from intelligence.voice import VoiceBackend, build_voice_backend
from app.config import Settings, load_settings
from app.db.database import Database
from app.db.migrations import run_migrations, seed_default_services
from app.integrations.homeassistant import HomeAssistantClient
from app.integrations.mqtt import MqttClient
from app.integrations.ollama import OllamaClient
from app.security.auth import ensure_bootstrap_pairing_code
from app.security.rate_limit import SlidingWindowRateLimiter
from app.security.secrets_store import SecretsStore
from security.identity import ensure_instance_identity


def create_app(
    settings: Settings | None = None,
    *,
    agent_backend: AgentBackend | None = None,
    ha_client: HomeAssistantClient | None = None,
    mqtt_client: MqttClient | None = None,
    ollama_client: OllamaClient | None = None,
    domotics_backend: DomoticsBackend | None = None,
    voice_backend: VoiceBackend | None = None,
) -> FastAPI:
    cfg = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.resolved_db_path)
        with db.session() as conn:
            run_migrations(conn)
            seed_default_services(conn)
            ensure_bootstrap_pairing_code(conn, cfg.resolved_pairing_code_file)

        app.state.settings = cfg
        app.state.db = db
        app.state.secrets_store = SecretsStore(cfg.resolved_secret_key_file)
        app.state.rate_limiter = SlidingWindowRateLimiter(
            max_requests=cfg.auth_rate_limit_per_min, window_seconds=60
        )
        app.state.update_trusted_public_keys = None
        app.state.update_healthcheck = None
        ensure_instance_identity(cfg.data_dir / "instance.json")
        app.state.agent = agent_backend or build_agent_backend(
            cfg.agent_mode, cfg.agent_url, cfg.agent_token
        )
        app.state.ha_client = ha_client or HomeAssistantClient(cfg.ha_url)
        app.state.mqtt_client = mqtt_client or MqttClient(cfg.mqtt_host, cfg.mqtt_port)
        app.state.ollama_client = ollama_client or OllamaClient(cfg.ollama_url)
        if domotics_backend is not None:
            backend = domotics_backend
        elif cfg.domotics_mode == "homeassistant":
            def _ha_token_getter() -> str | None:
                with db.session() as conn:
                    return app.state.secrets_store.get_secret(conn, "homeassistant_token")

            backend = HomeAssistantDomoticsBackend(app.state.ha_client, _ha_token_getter)
        else:
            backend = SimulatedDomoticsBackend()
        app.state.domotics_backend = backend
        app.state.action_engine = ActionEngine(backend)
        app.state.voice_backend = voice_backend or build_voice_backend(
            cfg.voice_mode, cfg.stt_url, cfg.tts_url
        )
        yield

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="API autenticada de Home AI OS (Etapa 04 — Core, RBAC, secretos, agente privilegiado e integraciones).",
        lifespan=lifespan,
    )

    if cfg.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.cors_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    # Edge security headers (X-Content-Type-Options, X-Frame-Options, Referrer-Policy)
    # are set by Caddy to avoid duplicate headers on proxied responses.

    prefix = "/api/v1"
    application.include_router(health.router, prefix=prefix)
    application.include_router(auth.router, prefix=prefix)
    application.include_router(users.router, prefix=prefix)
    application.include_router(settings_api.router, prefix=prefix)
    application.include_router(services.router, prefix=prefix)
    application.include_router(hardware.router, prefix=prefix)
    application.include_router(models.router, prefix=prefix)
    application.include_router(providers.router, prefix=prefix)
    application.include_router(assistant.router, prefix=prefix)
    application.include_router(voice.router, prefix=prefix)
    application.include_router(setup.router, prefix=prefix)
    application.include_router(integrations.router, prefix=prefix)
    application.include_router(catalog_integrations.router, prefix=prefix)
    application.include_router(recovery.router, prefix=prefix)
    application.include_router(updates.router, prefix=prefix)
    application.include_router(audit.router, prefix=prefix)

    return application


app = create_app()
