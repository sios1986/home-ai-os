"""Unit and API tests for Stage 05 — Hardware y recursos (v0.2.1)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "core"
for p in (str(REPO_ROOT), str(CORE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from hardware.detector import detect_hardware
from hardware.profiles import (
    GIB,
    MIB,
    calculate_ai_budget,
    evaluate_memory_pressure,
    list_profiles,
    select_profile,
)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage05HardwareProfilesAndDetector(unittest.TestCase):
    def test_stage05_files_exist(self) -> None:
        required = [
            "hardware/__init__.py",
            "hardware/detector.py",
            "hardware/profiles.py",
            "hardware/cli.py",
            "hardware/README.md",
            "core/app/api/hardware.py",
        ]
        for rel in required:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

    def test_detect_hardware_schema(self) -> None:
        hw = detect_hardware()
        for key in ("timestamp_utc", "hostname", "kernel", "cpu", "memory", "gpus", "disk", "network", "usb", "temperatures"):
            self.assertIn(key, hw)
        self.assertGreater(hw["cpu"]["threads"], 0)
        self.assertGreater(hw["memory"]["total_bytes"], 0)
        self.assertGreater(hw["disk"]["total_bytes"], 0)

    def test_cli_json_output(self) -> None:
        res = subprocess.run(
            [sys.executable, "-m", "hardware.cli", "--json"],
            cwd=str(REPO_ROOT),
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(res.stdout)
        self.assertIn("hardware", data)
        self.assertIn("profile", data)
        self.assertIn("pressure", data)

    def test_profiles_8_16_32_64_and_budget_formula(self) -> None:
        self.assertEqual([p["id"] for p in list_profiles()], ["8gb", "16gb", "32gb", "64gb"])
        self.assertEqual(select_profile(8 * GIB)["id"], "8gb")
        self.assertEqual(select_profile(16 * GIB)["id"], "16gb")
        self.assertEqual(select_profile(32 * GIB)["id"], "32gb")
        self.assertEqual(select_profile(64 * GIB)["id"], "64gb")

        # Master plan example: R = 8 GiB, S = 3 GiB -> M = 2 GiB, B = 3 GiB
        b8 = calculate_ai_budget(8 * GIB, 3 * GIB)
        self.assertEqual(b8["safety_margin_gib"], 2.0)
        self.assertEqual(b8["ai_budget_gib"], 3.0)
        self.assertEqual(b8["effective_ollama_limit_mb"], 3072)

        # R = 16 GiB, S = 4 GiB -> M = 4 GiB, min(7.2, 8) = 7.2 GiB
        b16 = calculate_ai_budget(16 * GIB, 4 * GIB)
        self.assertEqual(b16["safety_margin_gib"], 4.0)
        self.assertAlmostEqual(b16["ai_budget_gib"], 7.2, places=2)

    def test_memory_pressure_protects_domotics(self) -> None:
        normal = evaluate_memory_pressure(
            {
                "total_bytes": 16 * GIB,
                "available_bytes": 10 * GIB,
                "used_bytes": 6 * GIB,
                "swap_used_bytes": 0,
            }
        )
        self.assertEqual(normal["level"], "normal")
        self.assertEqual(normal["recommended_action"], "keep_ai")
        self.assertTrue(normal["domotics_protected"])

        warning_swap = evaluate_memory_pressure(
            {
                "total_bytes": 8 * GIB,
                "available_bytes": 3 * GIB,
                "used_bytes": 5 * GIB,
                "swap_used_bytes": 600 * MIB,
            }
        )
        self.assertEqual(warning_swap["level"], "warning")
        self.assertEqual(warning_swap["recommended_action"], "throttle_ai")
        self.assertTrue(warning_swap["swap_sustained_detected"])

        critical = evaluate_memory_pressure(
            {
                "total_bytes": 8 * GIB,
                "available_bytes": 800 * MIB,
                "used_bytes": int(7.2 * GIB),
                "swap_used_bytes": 1024 * MIB,
            }
        )
        self.assertEqual(critical["level"], "critical")
        self.assertEqual(critical["recommended_action"], "unload_ai_protect_domotics")
        self.assertTrue(critical["domotics_protected"])

    def test_dockerfile_bundles_hardware_and_keeps_uid_1000(self) -> None:
        dockerfile = (REPO_ROOT / "core/Dockerfile").read_text(encoding="utf-8")
        compose = (REPO_ROOT / "infrastructure/compose.yaml").read_text(encoding="utf-8")
        self.assertIn("COPY hardware ./hardware", dockerfile)
        self.assertIn("--uid 1000", dockerfile)
        self.assertIn("dockerfile: core/Dockerfile", compose)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage05HardwareAPI(unittest.TestCase):
    def test_hardware_endpoints_and_sampling_rbac(self) -> None:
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
                self.assertEqual(client.get("/api/v1/hardware/summary").status_code, 401)
                pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                )
                admin_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                summary = client.get("/api/v1/hardware/summary", headers=admin_headers)
                self.assertEqual(summary.status_code, 200)
                self.assertIn("budget", summary.json()["pressure"])

                metrics = client.get("/api/v1/hardware/metrics", headers=admin_headers)
                self.assertEqual(metrics.status_code, 200)
                self.assertTrue(metrics.json()["pressure"]["domotics_protected"])

                profiles = client.get("/api/v1/hardware/profiles", headers=admin_headers)
                self.assertEqual(profiles.status_code, 200)
                self.assertEqual(len(profiles.json()["profiles"]), 4)

                # Create standard user -> forbidden from recording samples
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
                    client.post("/api/v1/hardware/sample", headers=user_headers, json={"label": "nope"}).status_code,
                    403,
                )

                # Admin records sample and retrieves it
                sample = client.post(
                    "/api/v1/hardware/sample",
                    headers=admin_headers,
                    json={"label": "baseline-dev"},
                )
                self.assertEqual(sample.status_code, 201)
                samples = client.get("/api/v1/hardware/samples", headers=user_headers)
                self.assertEqual(samples.status_code, 200)
                self.assertEqual(samples.json()[0]["label"], "baseline-dev")
