"""Home Assistant REST adapter with graceful degraded mode."""

from __future__ import annotations

from typing import Any

import httpx


class HomeAssistantClient:
    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health(self, token: str | None = None) -> dict[str, Any]:
        if not self.base_url:
            return {"status": "unconfigured", "reachable": False}
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        url = f"{self.base_url}/api/" if token else f"{self.base_url}/manifest.json"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, headers=headers)
            return {
                "status": "ok" if resp.status_code < 400 else "degraded",
                "reachable": resp.status_code < 500,
                "http_status": resp.status_code,
            }
        except Exception as exc:
            return {"status": "unreachable", "reachable": False, "error": type(exc).__name__}
