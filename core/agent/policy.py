"""Allowlist policy for privileged agent operations."""

from __future__ import annotations

ALLOWED_OPERATIONS = frozenset(
    {
        "service.list",
        "service.status",
        "service.restart",
        "system.health",
    }
)

ALLOWED_SERVICES = frozenset(
    {
        "caddy",
        "homeassistant",
        "mosquitto",
        "nodered",
        "ollama",
        "prometheus",
        "grafana",
        "zigbee2mqtt",
    }
)


class PolicyError(PermissionError):
    """Raised when an operation or target violates the agent allowlist."""


def validate_operation(operation: str, target: str | None = None) -> None:
    if operation not in ALLOWED_OPERATIONS:
        raise PolicyError(f"Operation '{operation}' is not permitted by agent policy")
    if operation in {"service.status", "service.restart"}:
        if not target or target not in ALLOWED_SERVICES:
            raise PolicyError(f"Target service '{target}' is not permitted by agent policy")
