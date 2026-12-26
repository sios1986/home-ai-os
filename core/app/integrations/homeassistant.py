"""Home Assistant REST and Assist adapter with graceful degraded mode."""

from __future__ import annotations

from typing import Any

import httpx


class HomeAssistantClient:
    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self, token: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def health(self, token: str | None = None) -> dict[str, Any]:
        if not self.base_url:
            return {"status": "unconfigured", "reachable": False}
        url = f"{self.base_url}/api/" if token else f"{self.base_url}/manifest.json"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, headers=self._headers(token))
            return {
                "status": "ok" if resp.status_code < 400 else "degraded",
                "reachable": resp.status_code < 500,
                "http_status": resp.status_code,
            }
        except Exception as exc:
            return {"status": "unreachable", "reachable": False, "error": type(exc).__name__}

    def list_states(self, token: str | None = None) -> list[dict[str, Any]]:
        if not self.base_url:
            return []
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/api/states", headers=self._headers(token))
            if resp.status_code >= 400:
                return []
            return list(resp.json())
        except Exception:
            return []

    def get_state(self, entity_id: str, token: str | None = None) -> dict[str, Any] | None:
        if not self.base_url:
            return None
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    f"{self.base_url}/api/states/{entity_id}", headers=self._headers(token)
                )
            if resp.status_code >= 400:
                return None
            return dict(resp.json())
        except Exception:
            return None

    def call_service(
        self, domain: str, service: str, data: dict[str, Any], token: str | None = None
    ) -> bool:
        if not self.base_url:
            return False
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/api/services/{domain}/{service}",
                    headers=self._headers(token),
                    json=data,
                )
            return resp.status_code < 400
        except Exception:
            return False

    def process_conversation(
        self, text: str, language: str = "es", token: str | None = None
    ) -> dict[str, Any] | None:
        if not self.base_url:
            return None
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/api/conversation/process",
                    headers=self._headers(token),
                    json={"text": text, "language": language},
                )
            if resp.status_code >= 400:
                return None
            return dict(resp.json())
        except Exception:
            return None
