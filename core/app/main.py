"""FastAPI application factory for Home AI Core."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from agent.service import AgentBackend, build_agent_backend
from app.api import audit, auth, health, integrations, services, settings as settings_api, users
from app.config import Settings, load_settings
from app.db.database import Database
from app.db.migrations import run_migrations, seed_default_services
from app.integrations.homeassistant import HomeAssistantClient
from app.integrations.mqtt import MqttClient
from app.integrations.ollama import OllamaClient
from app.security.auth import ensure_bootstrap_pairing_code
from app.security.secrets_store import SecretsStore


def create_app(
    settings: Settings | None = None,
    *,
    agent_backend: AgentBackend | None = None,
    ha_client: HomeAssistantClient | None = None,
    mqtt_client: MqttClient | None = None,
    ollama_client: OllamaClient | None = None,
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
        app.state.agent = agent_backend or build_agent_backend(
            cfg.agent_mode, cfg.agent_url, cfg.agent_token
        )
        app.state.ha_client = ha_client or HomeAssistantClient(cfg.ha_url)
        app.state.mqtt_client = mqtt_client or MqttClient(cfg.mqtt_host, cfg.mqtt_port)
        app.state.ollama_client = ollama_client or OllamaClient(cfg.ollama_url)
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

    @application.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    prefix = "/api/v1"
    application.include_router(health.router, prefix=prefix)
    application.include_router(auth.router, prefix=prefix)
    application.include_router(users.router, prefix=prefix)
    application.include_router(settings_api.router, prefix=prefix)
    application.include_router(services.router, prefix=prefix)
    application.include_router(integrations.router, prefix=prefix)
    application.include_router(audit.router, prefix=prefix)

    return application


app = create_app()
