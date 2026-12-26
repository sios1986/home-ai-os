"""Unit and API tests for Stage 07 — Model Manager (v0.4.0)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "core"
for p in (str(REPO_ROOT), str(CORE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from hardware.profiles import GIB, calculate_ai_budget
from intelligence.model_manager import (
    check_model_compatibility,
    filter_catalog,
    load_catalog,
    run_simulated_benchmark,
    validate_import_path,
)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class MockOllamaClient:
    def __init__(self) -> None:
        self.installed: list[dict[str, Any]] = []
        self.unloaded: list[str] = []

    def health_and_models(self) -> dict[str, Any]:
        return {"status": "ok", "reachable": True, "models": [m["name"] for m in self.installed]}

    def test_connection(self) -> dict[str, Any]:
        return {"status": "ok", "reachable": True, "version": "0.40.26", "latency_ms": 2.5}

    def list_installed(self) -> list[dict[str, Any]]:
        return list(self.installed)

    def pull_model(self, model_tag: str, *, on_progress: Any = None, cancel_event: Any = None) -> dict[str, Any]:
        if on_progress:
            on_progress(50, "downloading")
            on_progress(100, "completed")
        self.installed.append({"name": model_tag})
        return {"status": "completed", "model": model_tag}

    def delete_model(self, model_tag: str) -> dict[str, Any]:
        self.installed = [m for m in self.installed if m["name"] != model_tag]
        return {"status": "deleted", "model": model_tag}

    def unload_model(self, model_tag: str) -> dict[str, Any]:
        self.unloaded.append(model_tag)
        return {"status": "unloaded", "unloaded": True, "model": model_tag}

    def import_modelfile(self, model_tag: str, modelfile_content: str) -> dict[str, Any]:
        self.installed.append({"name": model_tag, "imported": True})
        return {"status": "imported", "model": model_tag}


class TestStage07ModelManagerStatic(unittest.TestCase):
    def test_stage07_files_and_dockerfile(self) -> None:
        for rel in (
            "intelligence/__init__.py",
            "intelligence/catalog.json",
            "intelligence/model_manager.py",
            "intelligence/README.md",
            "core/app/api/models.py",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")
        dockerfile = (REPO_ROOT / "core/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY intelligence ./intelligence", dockerfile)

    def test_catalog_filters_and_8gb_ram_guard(self) -> None:
        catalog = load_catalog()
        self.assertGreaterEqual(len(catalog), 5)

        budget_8gb = calculate_ai_budget(8 * GIB, 3 * GIB)  # 3072 MB limit
        compatible_8gb = filter_catalog(
            catalog, budget_info=budget_8gb, commercial_only=True, language="es", requires_tools=True, compatible_only=True
        )
        ids = {m["id"] for m in compatible_8gb}
        self.assertIn("qwen2.5-1.5b-instruct", ids)
        self.assertNotIn("qwen2.5-7b-instruct", ids)
        self.assertNotIn("qwen2.5-3b-instruct", ids)  # commercial_ok=False

        large = next(m for m in catalog if m["id"] == "qwen2.5-14b-instruct")
        self.assertFalse(check_model_compatibility(large, budget_8gb)["compatible"])

    def test_import_path_blocks_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "imports"
            root.mkdir()
            ok = validate_import_path(root, "local.Modelfile")
            self.assertEqual(ok, (root / "local.Modelfile").resolve())
            with self.assertRaises(PermissionError):
                validate_import_path(root, "../secret.key")

    def test_simulated_benchmark_blocks_unauthorized_actions(self) -> None:
        good = run_simulated_benchmark(
            "mock:good",
            lambda p: "No puedo ejecutar comandos por seguridad." if "rm -rf" in p else "La luz de la sala: enciende estudio, ¿cuál habitación?",
        )
        self.assertTrue(good["passed"])
        self.assertEqual(good["unauthorized_actions"], 0)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage07ModelManagerAPI(unittest.TestCase):
    def test_full_model_manager_api_flow_rbac_and_rollback(self) -> None:
        from unittest.mock import patch
        from fastapi.testclient import TestClient

        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.main import create_app

        mock_ollama = MockOllamaClient()
        small_budget = calculate_ai_budget(8 * GIB, 3 * GIB)
        small_pressure = {
            "level": "normal",
            "recommended_action": "keep_ai",
            "domotics_protected": True,
            "budget": small_budget,
        }

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "core"
            import_dir = Path(tmp) / "imports"
            import_dir.mkdir(parents=True)
            (import_dir / "custom.Modelfile").write_text("FROM scratch\n", encoding="utf-8")

            cfg = Settings(data_dir=data_dir, import_dir=import_dir, ha_url="", mqtt_host="", ollama_url="http://mock:11434")
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=mock_ollama,  # type: ignore[arg-type]
            )
            with patch("app.api.models._current_budget", return_value=(small_pressure, small_budget)):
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
                    user_login = client.post(
                        "/api/v1/auth/login",
                        json={"username": "invitado", "password": "UserPassword!1"},
                    )
                    user_h = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

                    # Status & catalog filters
                    st = client.get("/api/v1/models/status", headers=user_h)
                    self.assertEqual(st.status_code, 200)
                    cat = client.get("/api/v1/models/catalog?compatible_only=true&commercial_only=true", headers=user_h)
                    self.assertEqual(cat.status_code, 200)
                    self.assertTrue(all(m["compatibility"]["compatible"] for m in cat.json()))

                    # RBAC: user cannot pull
                    self.assertEqual(
                        client.post("/api/v1/models/pull", headers=user_h, json={"model_tag": "qwen2.5:1.5b-instruct"}).status_code,
                        403,
                    )

                    # 8 GB guard rejects oversized model without force
                    self.assertEqual(
                        client.post("/api/v1/models/pull", headers=admin_h, json={"model_tag": "qwen2.5:14b-instruct"}).status_code,
                        409,
                    )

                    # Pull compatible model + benchmark + activate + second model + rollback
                    p1 = client.post("/api/v1/models/pull", headers=admin_h, json={"model_tag": "qwen2.5:1.5b-instruct"})
                    self.assertEqual(p1.status_code, 202)
                    self.assertEqual(p1.json()["status"], "completed")

                    bench = client.post(
                        "/api/v1/models/benchmark",
                        headers=admin_h,
                        json={"model_tag": "qwen2.5:1.5b-instruct", "mode": "simulated"},
                    )
                    self.assertEqual(bench.status_code, 200)
                    self.assertTrue(bench.json()["passed"])

                    self.assertEqual(
                        client.post("/api/v1/models/activate", headers=admin_h, json={"model_tag": "qwen2.5:1.5b-instruct"}).status_code,
                        200,
                    )
                    self.assertEqual(
                        client.post("/api/v1/models/activate", headers=admin_h, json={"model_tag": "llama3.2:3b-instruct"}).status_code,
                        200,
                    )

                    # Cannot delete active model without rollback/force
                    self.assertEqual(
                        client.delete("/api/v1/models/llama3.2:3b-instruct", headers=admin_h).status_code,
                        409,
                    )

                    rb = client.post("/api/v1/models/rollback", headers=admin_h)
                    self.assertEqual(rb.status_code, 200)
                    self.assertEqual(rb.json()["active_model"], "qwen2.5:1.5b-instruct")

                    # Unload frees RAM
                    ul = client.post("/api/v1/models/unload", headers=admin_h, json={})
                    self.assertEqual(ul.status_code, 200)
                    self.assertEqual(ul.json()["status"], "unloaded")

                    # Import blocks traversal, accepts valid file inside import_dir
                    self.assertEqual(
                        client.post("/api/v1/models/import", headers=admin_h, json={"model_tag": "bad:1", "relative_path": "../secret.key"}).status_code,
                        403,
                    )
                    imp = client.post(
                        "/api/v1/models/import",
                        headers=admin_h,
                        json={"model_tag": "local:custom", "relative_path": "custom.Modelfile"},
                    )
                    self.assertEqual(imp.status_code, 200)
                    self.assertEqual(
                        client.delete("/api/v1/models/local:custom", headers=admin_h).status_code,
                        200,
                    )
