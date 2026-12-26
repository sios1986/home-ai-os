"""Unit and API tests for Stage 06 — Asistente inicial (v0.3.0)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "core"
for p in (str(REPO_ROOT), str(CORE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage06SetupStatic(unittest.TestCase):
    def test_stage06_files_exist(self) -> None:
        required = [
            "core/app/api/setup.py",
            "frontend/package.json",
            "frontend/vite.config.ts",
            "frontend/tsconfig.json",
            "frontend/index.html",
            "frontend/README.md",
            "frontend/src/App.tsx",
            "frontend/src/api.ts",
            "frontend/src/components/StepIndicator.tsx",
            "frontend/src/data/timezones.ts",
            "frontend/public/osvn-innova-logo.png",
        ]
        for rel in required:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

    def test_caddy_and_frontend_security(self) -> None:
        caddy = (REPO_ROOT / "infrastructure/caddy/Caddyfile").read_text(encoding="utf-8")
        compose = (REPO_ROOT / "infrastructure/compose.yaml").read_text(encoding="utf-8")
        app_code = "\n".join(
            line
            for line in (REPO_ROOT / "frontend/src/App.tsx").read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("//")
        )
        api_code = "\n".join(
            line
            for line in (REPO_ROOT / "frontend/src/api.ts").read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("//")
        )

        self.assertIn("handle_path /setup/*", caddy)
        self.assertIn("/srv/homeai-frontend", compose)
        self.assertNotIn("docker.sock", app_code)
        self.assertNotIn("localStorage", app_code)
        self.assertNotIn("localStorage", api_code)
        self.assertNotIn("api.openai.com", app_code)
        self.assertNotIn("api.anthropic.com", app_code)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage06SetupAPI(unittest.TestCase):
    def test_setup_wizard_full_flow_and_close(self) -> None:
        from fastapi.testclient import TestClient

        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.integrations.ollama import OllamaClient
        from app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg = Settings(data_dir=data_dir, ha_url="", mqtt_host="", ollama_url="")
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=OllamaClient(""),
            )
            with TestClient(app) as client:
                # 1. Public status before bootstrap
                st = client.get("/api/v1/setup/status")
                self.assertEqual(st.status_code, 200)
                self.assertFalse(st.json()["bootstrap_completed"])
                self.assertFalse(st.json()["setup_completed"])

                # 2. Bootstrap admin
                pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                )
                admin_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                # 3. Standard user cannot modify setup steps
                client.post(
                    "/api/v1/users",
                    headers=admin_headers,
                    json={"username": "invitado", "password": "UserPassword!1", "role": "usuario"},
                )
                login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "invitado", "password": "UserPassword!1"},
                )
                user_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/home",
                        headers=user_headers,
                        json={"data": {"home_name": "Hack"}},
                    ).status_code,
                    403,
                )

                # 4. Admin saves wizard steps (HA token encrypted, AI later, brands skipped)
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/home",
                        headers=admin_headers,
                        json={"data": {"home_name": "Casa Norte", "locale": "es-MX", "timezone": "America/Mexico_City"}},
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/network",
                        headers=admin_headers,
                        json={"data": {"mode": "server", "hostname": "homeai-casa"}},
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/homeassistant",
                        headers=admin_headers,
                        json={"data": {"skipped": False, "url": "http://homeassistant:8123", "token": "ha_secret_xyz"}},
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/ai",
                        headers=admin_headers,
                        json={"data": {"mode": "later"}},
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.put(
                        "/api/v1/setup/step/brands",
                        headers=admin_headers,
                        json={"data": {"skipped": True, "selected": []}},
                    ).status_code,
                    200,
                )

                # 5. State never leaks plaintext HA token
                state = client.get("/api/v1/setup/state", headers=admin_headers)
                self.assertEqual(state.status_code, 200)
                self.assertNotIn("ha_secret_xyz", state.text)
                self.assertTrue(state.json()["data"]["homeassistant"]["token_configured"])
                self.assertTrue(state.json()["data"]["brands"]["skipped"])

                # 6. Complete setup permanently -> subsequent edits return 409
                done = client.post("/api/v1/setup/complete", headers=admin_headers)
                self.assertEqual(done.status_code, 200)
                self.assertTrue(done.json()["setup_completed"])

                locked = client.put(
                    "/api/v1/setup/step/home",
                    headers=admin_headers,
                    json={"data": {"home_name": "Otro"}},
                )
                self.assertEqual(locked.status_code, 409)
