"""Privileged agent backends and client wrapper.

In development and unit tests, MockAgentBackend is used by default.
HttpAgentBackend delegates to an isolated host-side agent authenticated via
an internal shared token (X-HomeAI-Agent-Token). Home AI Core itself never
mounts /var/run/docker.sock.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from agent.policy import ALLOWED_SERVICES, PolicyError, validate_operation


class AgentBackend(ABC):
    @abstractmethod
    def execute(self, operation: str, target: str | None = None) -> dict[str, Any]:
        raise NotImplementedError


class MockAgentBackend(AgentBackend):
    """Safe in-memory backend for development and automated tests."""

    def __init__(self) -> None:
        self._statuses: dict[str, str] = {
            name: ("running" if name in {"caddy", "homeassistant", "mosquitto", "nodered"} else "stopped")
            for name in sorted(ALLOWED_SERVICES)
        }

    def execute(self, operation: str, target: str | None = None) -> dict[str, Any]:
        validate_operation(operation, target)
        if operation == "system.health":
            return {"status": "ok", "backend": "mock"}
        if operation == "service.list":
            return {
                "services": [
                    {"name": name, "status": status}
                    for name, status in sorted(self._statuses.items())
                ]
            }
        assert target is not None
        if operation == "service.status":
            return {"service": target, "status": self._statuses[target]}
        if operation == "service.restart":
            self._statuses[target] = "running"
            return {"service": target, "status": "running", "restarted": True}
        raise PolicyError(f"Unhandled operation '{operation}'")


class HttpAgentBackend(AgentBackend):
    """Client for an isolated privileged agent service using an internal token."""

    def __init__(self, base_url: str, token: str, timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def execute(self, operation: str, target: str | None = None) -> dict[str, Any]:
        validate_operation(operation, target)
        if not self.base_url or not self.token:
            raise RuntimeError("HttpAgentBackend requires agent_url and agent_token")
        headers = {"X-HomeAI-Agent-Token": self.token}
        payload: dict[str, Any] = {"operation": operation}
        if target is not None:
            payload["target"] = target
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/execute", json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()


def build_agent_backend(mode: str, agent_url: str, agent_token: str) -> AgentBackend:
    if mode == "http":
        return HttpAgentBackend(base_url=agent_url, token=agent_token)
    return MockAgentBackend()
