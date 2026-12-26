"""Integration status endpoints (Home Assistant, MQTT, Ollama)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/status")
def integrations_status(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    secrets_store = request.app.state.secrets_store
    with request.app.state.db.session() as conn:
        ha_token = secrets_store.get_secret(conn, "homeassistant_token")
        mqtt_user = secrets_store.get_secret(conn, "mqtt_username")
        mqtt_pass = secrets_store.get_secret(conn, "mqtt_password")

    ha_status = request.app.state.ha_client.health(token=ha_token)
    mqtt_status = request.app.state.mqtt_client.health(username=mqtt_user, password=mqtt_pass)
    ollama_status = request.app.state.ollama_client.health_and_models()

    return {
        "homeassistant": ha_status,
        "mqtt": mqtt_status,
        "ollama": ollama_status,
    }
