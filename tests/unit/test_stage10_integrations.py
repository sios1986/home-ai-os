"""Unit and API tests for Stage 10 — Integraciones (v0.5.0)."""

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

from integrations.manager import (
    check_integration_readiness,
    detect_controllers,
    filter_catalog,
    load_catalog,
)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage10IntegrationsStatic(unittest.TestCase):
    def test_catalog_contains_required_brands_and_protocols(self) -> None:
        ids = {item["id"] for item in load_catalog()}
        required_brands = {
            "tuya", "smart_life", "sonoff", "tapo", "shelly",
            "hue", "aqara", "xiaomi", "ikea", "alexa", "google_home",
        }
        required_protocols = {
            "zigbee2mqtt", "zwave_js", "matter", "thread", "bluetooth", "onvif_rtsp",
        }
        self.assertTrue(required_brands.issubset(ids))
        self.assertTrue(required_protocols.issubset(ids))

    def test_filters_and_controller_detection(self) -> None:
        catalog = load_catalog()
        local_brands = filter_catalog(catalog, kind="brand", local_only=True)
        local_ids = {i["id"] for i in local_brands}
        self.assertIn("shelly", local_ids)
        self.assertNotIn("alexa", local_ids)

        controllers = detect_controllers(
            [
                {"bus_id": "1-1", "vendor_id": "10c4", "product_id": "ea60", "name": "Sonoff Dongle"},
                {"bus_id": "1-2", "vendor_id": "0658", "product_id": "0200", "name": "Aeotec Stick"},
            ],
            [{"name": "wlan0", "type": "wifi", "state": "up"}],
        )
        kinds = {c["kind"] for c in controllers}
        self.assertIn("zigbee_or_zwave", kinds)
        self.assertIn("zwave", kinds)
        self.assertIn("network", kinds)

        z2m = next(i for i in catalog if i["id"] == "zigbee2mqtt")
        self.assertTrue(check_integration_readiness(z2m, controllers, 4096)["ready"])
        self.assertFalse(check_integration_readiness(z2m, [], 4096)["hardware_ok"])
        self.assertFalse(check_integration_readiness(z2m, controllers, 300)["ram_ok"])

    def test_dockerfile_bundles_integrations(self) -> None:
        dockerfile = (REPO_ROOT / "core/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY integrations ./integrations", dockerfile)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage10IntegrationsAPI(unittest.TestCase):
    def test_enable_disable_isolated_and_rbac(self) -> None:
        from unittest.mock import patch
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
            with patch("app.api.catalog_integrations._detect_host_controllers", return_value=[]):
                with TestClient(app) as client:
                    pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                    boot = client.post(
                        "/api/v1/auth/bootstrap",
                        json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                    )
                    admin_h = {"Authorization": f"Bearer {boot.json()['access_token']}"}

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

                    # List & filter
                    listed = client.get("/api/v1/catalog/integrations?kind=brand&local_only=true", headers=user_h)
                    self.assertEqual(listed.status_code, 200)
                    self.assertTrue(all(i["local_control"] for i in listed.json()))

                    # RBAC: user cannot enable
                    self.assertEqual(
                        client.post("/api/v1/catalog/integrations/shelly/enable", headers=user_h, json={}).status_code,
                        403,
                    )

                    # Hardware prerequisite enforced without force
                    self.assertEqual(
                        client.post("/api/v1/catalog/integrations/zigbee2mqtt/enable", headers=admin_h, json={}).status_code,
                        409,
                    )

                    # Isolated enable/disable on Shelly does not affect Hue
                    self.assertEqual(
                        client.post("/api/v1/catalog/integrations/shelly/enable", headers=admin_h, json={}).status_code,
                        200,
                    )
                    all_items = {i["id"]: i for i in client.get("/api/v1/catalog/integrations", headers=user_h).json()}
                    self.assertTrue(all_items["shelly"]["enabled"])
                    self.assertFalse(all_items["hue"]["enabled"])

                    self.assertEqual(
                        client.post("/api/v1/catalog/integrations/shelly/disable", headers=admin_h).status_code,
                        200,
                    )
                    all_after = {i["id"]: i for i in client.get("/api/v1/catalog/integrations", headers=user_h).json()}
                    self.assertFalse(all_after["shelly"]["enabled"])
