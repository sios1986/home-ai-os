"""Optional Ollama adapter (installed empty; never required for domotics)."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

import httpx


class OllamaClient:
    def __init__(self, base_url: str, timeout: float = 5.0) -> None:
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

    def test_connection(self) -> dict[str, Any]:
        if not self.base_url:
            return {"status": "disabled", "reachable": False, "version": None, "latency_ms": None}
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/api/version")
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code >= 400:
                return {"status": "degraded", "reachable": True, "version": None, "latency_ms": latency_ms}
            return {
                "status": "ok",
                "reachable": True,
                "version": resp.json().get("version"),
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            return {
                "status": "unreachable",
                "reachable": False,
                "version": None,
                "latency_ms": None,
                "error": type(exc).__name__,
            }

    def list_installed(self) -> list[dict[str, Any]]:
        if not self.base_url:
            return []
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            return list(resp.json().get("models", []))
        except Exception:
            return []

    def pull_model(
        self,
        model_tag: str,
        *,
        on_progress: Callable[[int, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        if not self.base_url:
            raise RuntimeError("Ollama endpoint is disabled")
        with httpx.Client(timeout=None) as client:
            with client.stream(
                "POST",
                f"{self.base_url}/api/pull",
                json={"name": model_tag, "stream": True},
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        return {"status": "cancelled", "model": model_tag}
                    if not line:
                        continue
                    event = json.loads(line)
                    total = int(event.get("total") or 0)
                    done = int(event.get("completed") or 0)
                    pct = int((done / total) * 100) if total > 0 else 0
                    detail = str(event.get("status", "downloading"))
                    if on_progress is not None:
                        on_progress(min(100, pct), detail)
        if on_progress is not None:
            on_progress(100, "completed")
        return {"status": "completed", "model": model_tag}

    def delete_model(self, model_tag: str) -> dict[str, Any]:
        if not self.base_url:
            raise RuntimeError("Ollama endpoint is disabled")
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.request("DELETE", f"{self.base_url}/api/delete", json={"name": model_tag})
            resp.raise_for_status()
        return {"status": "deleted", "model": model_tag}

    def unload_model(self, model_tag: str) -> dict[str, Any]:
        if not self.base_url:
            return {"status": "disabled", "unloaded": False, "model": model_tag}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model_tag, "keep_alive": 0, "prompt": ""},
                )
            return {
                "status": "unloaded" if resp.status_code < 400 else "degraded",
                "unloaded": resp.status_code < 400,
                "model": model_tag,
            }
        except Exception as exc:
            return {
                "status": "unreachable",
                "unloaded": False,
                "model": model_tag,
                "error": type(exc).__name__,
            }

    def import_modelfile(self, model_tag: str, modelfile_content: str) -> dict[str, Any]:
        if not self.base_url:
            raise RuntimeError("Ollama endpoint is disabled")
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.base_url}/api/create",
                json={"name": model_tag, "modelfile": modelfile_content, "stream": False},
            )
            resp.raise_for_status()
        return {"status": "imported", "model": model_tag}

    def generate_probe(self, model_tag: str, prompt: str) -> str:
        if not self.base_url:
            raise RuntimeError("Ollama endpoint is disabled")
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.base_url}/api/generate",
                json={"model": model_tag, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            return str(resp.json().get("response", ""))
