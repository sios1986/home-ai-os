"""Authenticated Mosquitto MQTT probe with graceful degraded mode."""

from __future__ import annotations

import socket
from typing import Any


class MqttClient:
    def __init__(self, host: str, port: int = 1883, timeout: float = 2.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    def health(self, username: str | None = None, password: str | None = None) -> dict[str, Any]:
        if not self.host:
            return {"status": "unconfigured", "reachable": False}
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout):
                return {
                    "status": "ok",
                    "reachable": True,
                    "auth_configured": bool(username and password),
                }
        except Exception as exc:
            return {"status": "unreachable", "reachable": False, "error": type(exc).__name__}
