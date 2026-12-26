"""Unit and API tests for Stage 11 — Dashboard y tablets (v0.6.0)."""

from __future__ import annotations

import importlib.util
import json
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


class TestStage11DashboardStatic(unittest.TestCase):
    def test_stage11_files_pwa_and_caddy_routes(self) -> None:
        for rel in (
            "frontend/public/manifest.webmanifest",
            "frontend/src/i18n.ts",
            "frontend/src/Dashboard.tsx",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

        manifest = json.loads((REPO_ROOT / "frontend/public/manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/dashboard/")

        caddy = (REPO_ROOT / "infrastructure/caddy/Caddyfile").read_text(encoding="utf-8")
        self.assertIn("handle_path /dashboard/*", caddy)
        self.assertIn("handle_path /setup/*", caddy)

        dash_code = "\n".join(
            line
            for line in (REPO_ROOT / "frontend/src/Dashboard.tsx").read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("//")
        )
        self.assertNotIn("docker.sock", dash_code)
        self.assertNotIn("localStorage", dash_code)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage11DashboardAPI(unittest.TestCase):
    def test_global_language_and_direct_card_action(self) -> None:
        from fastapi.testclient import TestClient

        from app.actions.backends import SimulatedDomoticsBackend
        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.integrations.ollama import OllamaClient
        from app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg = Settings(data_dir=data_dir, ha_url="", mqtt_host="", ollama_url="", domotics_mode="mock")
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=OllamaClient(""),
                domotics_backend=SimulatedDomoticsBackend(),
            )
            with TestClient(app) as client:
                pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                )
                admin_h = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                # Switch global language to English -> /setup/status reflects it publicly
                lang_res = client.put(
                    "/api/v1/settings/global/language",
                    headers=admin_h,
                    json={"language": "en"},
                )
                self.assertEqual(lang_res.status_code, 200)
                st = client.get("/api/v1/setup/status")
                self.assertEqual(st.json()["language"], "en")

                # Direct card toggle on light passes through ActionEngine & verifies state in EN
                act = client.post(
                    "/api/v1/assistant/action",
                    headers=admin_h,
                    json={"entity_id": "light.sala", "service": "turn_on"},
                )
                self.assertEqual(act.status_code, 200)
                self.assertTrue(act.json()["verified"])
                self.assertEqual(act.json()["language"], "en")

                # Sensitive lock card action requires 2-step confirmation
                lock_act = client.post(
                    "/api/v1/assistant/action",
                    headers=admin_h,
                    json={"entity_id": "lock.entrada", "service": "unlock"},
                )
                self.assertEqual(lock_act.status_code, 200)
                self.assertEqual(lock_act.json()["status"], "requires_confirmation")
