"""Optional Ollama adapter (installed empty; never required for domotics)."""

from __future__ import annotations

from typing import Any

import httpx


class OllamaClient:
    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health_and_models(self) -> dict[str, Any]:
        if not self.base_url:
            return {"status": "disabled", "reachable": False, "models": []}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/api/tags")
            if resp.status_code >= 400:
                return {"status": "degraded", "reachable": True, "models": []}
            data = resp.json()
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            return {"status": "ok", "reachable": True, "models": models}
        except Exception as exc:
            return {
                "status": "unreachable",
                "reachable": False,
                "models": [],
                "error": type(exc).__name__,
            }
