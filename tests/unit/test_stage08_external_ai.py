"""Unit and API tests for Stage 08 — IA externa (v0.4.1)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "core"
for p in (str(REPO_ROOT), str(CORE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from intelligence.providers import ProviderConfig, build_adapter, validate_provider_url

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage08ProvidersStatic(unittest.TestCase):
    def test_no_hardcoded_external_provider_urls(self) -> None:
        forbidden = (
            "api.openai.com",
            "generativelanguage.googleapis.com",
            "api.anthropic.com",
        )
        for rel in ("intelligence/providers.py", "core/app/api/providers.py"):
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for host in forbidden:
                self.assertNotIn(host, content, f"Hardcoded provider host {host} found in {rel}")

    def test_ssrf_validation(self) -> None:
        self.assertEqual(validate_provider_url("https://provider.example.local/"), "https://provider.example.local")
        for bad in (
            "file:///etc/passwd",
            "http://169.254.169.254/latest/meta-data",
            "https://metadata.google.internal",
            "https://user:pass@provider.example.local",
        ):
            with self.assertRaises(ValueError):
                validate_provider_url(bad)

    def test_all_adapters_build_and_parse(self) -> None:
        cases = [
            ("openai", {"choices": [{"message": {"content": "ok-oai"}}], "usage": {"total_tokens": 12}}, "ok-oai", 12),
            ("openai_compatible", {"choices": [{"message": {"content": "ok-compat"}}], "usage": {"total_tokens": 8}}, "ok-compat", 8),
            ("anthropic", {"content": [{"text": "ok-ant"}], "usage": {"input_tokens": 5, "output_tokens": 7}}, "ok-ant", 12),
            ("gemini", {"candidates": [{"content": {"parts": [{"text": "ok-gem"}]}}], "usageMetadata": {"totalTokenCount": 9}}, "ok-gem", 9),
            ("remote_ollama", {"response": "ok-oll", "prompt_eval_count": 3, "eval_count": 4}, "ok-oll", 7),
        ]
        for adapter_name, resp_body, expected_text, expected_tokens in cases:
            cfg = ProviderConfig(
                id=f"p-{adapter_name}",
                name=adapter_name,
                adapter=adapter_name,
                base_url="https://endpoint.test.local",
                endpoint_path="",
                model="test-model",
            )
            transport = httpx.MockTransport(lambda _req, b=resp_body: httpx.Response(200, json=b))
            text, tokens = build_adapter(adapter_name).generate("hola", "fake-key", cfg, transport=transport)
            self.assertEqual(text, expected_text)
            self.assertEqual(tokens, expected_tokens)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage08ProvidersAPI(unittest.TestCase):
    def test_privacy_quotas_fallback_and_rbac(self) -> None:
        from fastapi.testclient import TestClient

        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.integrations.ollama import OllamaClient
        from app.main import create_app

        def mock_handler(request: httpx.Request) -> httpx.Response:
            if "primary.test.local" in str(request.url):
                return httpx.Response(503, json={"error": "down"})
            if "backup.test.local" in str(request.url):
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "hola desde backup"}}], "usage": {"total_tokens": 15}},
                )
            return httpx.Response(
                200,
                json={"response": "hola desde ollama lan", "prompt_eval_count": 4, "eval_count": 6},
            )

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg = Settings(data_dir=data_dir, ha_url="", mqtt_host="", ollama_url="")
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=OllamaClient(""),
            )
            app.state.provider_transport = httpx.MockTransport(mock_handler)
            with TestClient(app) as client:
                pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                )
                admin_h = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                # Create standard user
                client.post(
                    "/api/v1/users",
                    headers=admin_h,
                    json={"username": "invitado", "password": "UserPassword!1", "role": "usuario"},
                )
                u_login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "invitado", "password": "UserPassword!1"},
                )
                user_h = {"Authorization": f"Bearer {u_login.json()['access_token']}"}

                # Create cloud primary (priority 10), cloud backup (priority 20, limit 1 req/day)
                r1 = client.post(
                    "/api/v1/providers",
                    headers=admin_h,
                    json={
                        "id": "cloud-primary",
                        "name": "Primary Cloud",
                        "adapter": "openai",
                        "base_url": "https://primary.test.local",
                        "model": "m1",
                        "is_cloud": True,
                        "priority": 10,
                        "api_key": "secret-primary-key",
                    },
                )
                self.assertEqual(r1.status_code, 201)
                self.assertNotIn("secret-primary-key", r1.text)
                self.assertTrue(r1.json()["api_key_configured"])

                r2 = client.post(
                    "/api/v1/providers",
                    headers=admin_h,
                    json={
                        "id": "cloud-backup",
                        "name": "Backup Cloud",
                        "adapter": "openai_compatible",
                        "base_url": "https://backup.test.local",
                        "model": "m2",
                        "is_cloud": True,
                        "priority": 20,
                        "daily_request_limit": 1,
                        "api_key": "secret-backup-key",
                    },
                )
                self.assertEqual(r2.status_code, 201)

                # SSRF blocked
                self.assertEqual(
                    client.post(
                        "/api/v1/providers",
                        headers=admin_h,
                        json={
                            "id": "ssrf",
                            "name": "Bad",
                            "adapter": "openai",
                            "base_url": "http://169.254.169.254",
                            "model": "x",
                        },
                    ).status_code,
                    400,
                )

                # RBAC: user cannot change privacy or create providers
                self.assertEqual(
                    client.post("/api/v1/providers/privacy", headers=user_h, json={"allow_cloud_data": True}).status_code,
                    403,
                )

                # Privacy defaults to false -> cloud providers blocked
                gen_blocked = client.post("/api/v1/providers/generate", headers=admin_h, json={"prompt": "hola"})
                self.assertEqual(gen_blocked.status_code, 200)
                self.assertFalse(gen_blocked.json()["ok"])
                self.assertTrue(all(a["status"] == "blocked_privacy" for a in gen_blocked.json()["attempts"]))

                # Enable cloud privacy -> primary fails (503) -> backup succeeds
                client.post("/api/v1/providers/privacy", headers=admin_h, json={"allow_cloud_data": True})
                gen_ok = client.post("/api/v1/providers/generate", headers=admin_h, json={"prompt": "hola"})
                self.assertEqual(gen_ok.status_code, 200)
                self.assertTrue(gen_ok.json()["ok"])
                self.assertEqual(gen_ok.json()["provider_used"], "cloud-backup")
                self.assertEqual(gen_ok.json()["tokens_used"], 15)

                # Quota exceeded on second request (daily_request_limit=1)
                gen_quota = client.post("/api/v1/providers/generate", headers=admin_h, json={"prompt": "hola2"})
                self.assertFalse(gen_quota.json()["ok"])
                statuses = {a["provider_id"]: a["status"] for a in gen_quota.json()["attempts"]}
                self.assertEqual(statuses["cloud-backup"], "blocked_quota")

                # Add LAN remote Ollama (is_cloud=false) -> works even after disabling cloud privacy
                client.post("/api/v1/providers/privacy", headers=admin_h, json={"allow_cloud_data": False})
                client.post(
                    "/api/v1/providers",
                    headers=admin_h,
                    json={
                        "id": "lan-ollama",
                        "name": "Ollama Oficina",
                        "adapter": "remote_ollama",
                        "base_url": "http://192.168.1.50:11434",
                        "model": "qwen2.5:3b",
                        "is_cloud": False,
                        "priority": 30,
                    },
                )
                gen_lan = client.post("/api/v1/providers/generate", headers=admin_h, json={"prompt": "hola lan"})
                self.assertTrue(gen_lan.json()["ok"])
                self.assertEqual(gen_lan.json()["provider_used"], "lan-ollama")

                # Secrets never leak in list
                listed = client.get("/api/v1/providers", headers=user_h)
                self.assertNotIn("secret-primary-key", listed.text)
                self.assertNotIn("secret-backup-key", listed.text)
