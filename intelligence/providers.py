"""Configurable external and remote AI provider contracts, SSRF guard, and fallback router.

NO external provider URLs or credentials are hardcoded anywhere in this module.
Every base_url, endpoint_path, model, and API key must be supplied by admin config.
"""

from __future__ import annotations

import ipaddress
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

ALLOWED_ADAPTERS = frozenset(
    {"openai", "gemini", "anthropic", "openai_compatible", "remote_ollama"}
)

ALLOWED_HEADERS = frozenset(
    {"Authorization", "x-api-key", "anthropic-version", "Content-Type", "x-goog-api-key"}
)

BLOCKED_HOSTNAMES = frozenset({"metadata.google.internal", "metadata.internal"})


@dataclass(frozen=True)
class ProviderConfig:
    id: str
    name: str
    adapter: str
    base_url: str
    endpoint_path: str
    model: str
    is_cloud: bool = True
    priority: int = 100
    enabled: bool = True
    timeout_s: float = 15.0
    max_tokens: int = 512
    temperature: float = 0.2
    daily_request_limit: int = 0  # 0 = unlimited
    daily_token_limit: int = 0  # 0 = unlimited
    secret_name: str | None = None


def validate_provider_url(base_url: str) -> str:
    """Validate configurable endpoint URL against SSRF and unsafe schemes."""
    raw = base_url.strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Provider base_url must use http or https scheme")
    if parsed.username or parsed.password:
        raise ValueError("Provider base_url must not contain embedded credentials")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Provider base_url must include a valid hostname")
    if host in BLOCKED_HOSTNAMES:
        raise ValueError("Provider host is blocked by SSRF policy")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise ValueError("Provider IP range is blocked by SSRF policy")
    except ValueError as exc:
        if "blocked by SSRF policy" in str(exc):
            raise
    return raw


def _filter_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k in ALLOWED_HEADERS and v}


def _join_url(base_url: str, endpoint_path: str) -> str:
    clean_base = validate_provider_url(base_url)
    path = endpoint_path.strip()
    if not path.startswith("/"):
        path = "/" + path
    return f"{clean_base}{path}"


class LLMProviderAdapter(ABC):
    @abstractmethod
    def build_request(
        self, prompt: str, api_key: str | None, config: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def parse_response(self, body: dict[str, Any]) -> tuple[str, int]:
        raise NotImplementedError

    def generate(
        self,
        prompt: str,
        api_key: str | None,
        config: ProviderConfig,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> tuple[str, int]:
        url, headers, payload = self.build_request(prompt, api_key, config)
        safe_headers = _filter_headers(headers)
        with httpx.Client(timeout=config.timeout_s, transport=transport) as client:
            resp = client.post(url, headers=safe_headers, json=payload)
            resp.raise_for_status()
            return self.parse_response(resp.json())

    def test_auth(
        self,
        api_key: str | None,
        config: ProviderConfig,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> dict[str, Any]:
        text, tokens = self.generate("ping", api_key, config, transport=transport)
        return {"ok": True, "tokens_used": tokens, "preview": text[:64]}


class OpenAIAdapter(LLMProviderAdapter):
    def build_request(
        self, prompt: str, api_key: str | None, config: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        path = config.endpoint_path or "/v1/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": config.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
        }
        return _join_url(config.base_url, path), headers, payload

    def parse_response(self, body: dict[str, Any]) -> tuple[str, int]:
        choices = body.get("choices") or []
        text = ""
        if choices:
            msg = choices[0].get("message") or {}
            text = str(msg.get("content", ""))
        usage = body.get("usage") or {}
        tokens = int(usage.get("total_tokens") or 0)
        return text, tokens


class OpenAICompatibleAdapter(OpenAIAdapter):
    """Generic adapter for self-hosted or third-party compatible HTTP endpoints."""


class AnthropicAdapter(LLMProviderAdapter):
    def build_request(
        self, prompt: str, api_key: str | None, config: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        path = config.endpoint_path or "/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["x-api-key"] = api_key
        payload = {
            "model": config.model,
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        return _join_url(config.base_url, path), headers, payload

    def parse_response(self, body: dict[str, Any]) -> tuple[str, int]:
        blocks = body.get("content") or []
        text = "".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))
        usage = body.get("usage") or {}
        tokens = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
        return text, tokens


class GeminiAdapter(LLMProviderAdapter):
    def build_request(
        self, prompt: str, api_key: str | None, config: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        path = config.endpoint_path or f"/v1beta/models/{config.model}:generateContent"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["x-goog-api-key"] = api_key
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": config.max_tokens,
                "temperature": config.temperature,
            },
        }
        return _join_url(config.base_url, path), headers, payload

    def parse_response(self, body: dict[str, Any]) -> tuple[str, int]:
        candidates = body.get("candidates") or []
        text = ""
        if candidates:
            parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        meta = body.get("usageMetadata") or {}
        tokens = int(meta.get("totalTokenCount") or 0)
        return text, tokens


class RemoteOllamaAdapter(LLMProviderAdapter):
    def build_request(
        self, prompt: str, api_key: str | None, config: ProviderConfig
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        path = config.endpoint_path or "/api/generate"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": config.max_tokens,
                "temperature": config.temperature,
            },
        }
        return _join_url(config.base_url, path), headers, payload

    def parse_response(self, body: dict[str, Any]) -> tuple[str, int]:
        text = str(body.get("response", ""))
        tokens = int(body.get("prompt_eval_count") or 0) + int(body.get("eval_count") or 0)
        return text, tokens


def build_adapter(adapter_name: str) -> LLMProviderAdapter:
    if adapter_name == "openai":
        return OpenAIAdapter()
    if adapter_name == "openai_compatible":
        return OpenAICompatibleAdapter()
    if adapter_name == "anthropic":
        return AnthropicAdapter()
    if adapter_name == "gemini":
        return GeminiAdapter()
    if adapter_name == "remote_ollama":
        return RemoteOllamaAdapter()
    raise ValueError(f"Unsupported provider adapter '{adapter_name}'")


def select_and_invoke_with_fallback(
    configs: list[ProviderConfig],
    *,
    prompt: str,
    cloud_allowed: bool,
    get_secret: Callable[[str | None], str | None],
    check_quota: Callable[[ProviderConfig], tuple[bool, str]],
    record_usage: Callable[[str, int], None],
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Try enabled providers in ascending priority order with privacy & quota checks."""
    ordered = sorted((c for c in configs if c.enabled), key=lambda c: (c.priority, c.id))
    attempts: list[dict[str, Any]] = []

    for cfg in ordered:
        if cfg.is_cloud and not cloud_allowed:
            attempts.append({"provider_id": cfg.id, "status": "blocked_privacy"})
            continue
        allowed, quota_reason = check_quota(cfg)
        if not allowed:
            attempts.append({"provider_id": cfg.id, "status": "blocked_quota", "reason": quota_reason})
            continue
        api_key = get_secret(cfg.secret_name)
        adapter = build_adapter(cfg.adapter)
        try:
            text, tokens = adapter.generate(prompt, api_key, cfg, transport=transport)
            record_usage(cfg.id, tokens)
            attempts.append({"provider_id": cfg.id, "status": "ok"})
            return {
                "ok": True,
                "provider_used": cfg.id,
                "model": cfg.model,
                "text": text,
                "tokens_used": tokens,
                "attempts": attempts,
            }
        except Exception as exc:
            attempts.append({"provider_id": cfg.id, "status": "error", "error": type(exc).__name__})

    return {
        "ok": False,
        "provider_used": None,
        "text": "",
        "tokens_used": 0,
        "attempts": attempts,
    }
