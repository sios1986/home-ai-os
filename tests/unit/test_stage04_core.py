"""Unit and API tests for Stage 04 — Home AI Core (v0.2.0)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "core"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from agent.policy import PolicyError, validate_operation
from app.db.database import Database
from app.db.migrations import run_migrations, seed_default_services
from app.security.passwords import hash_password, hash_token, verify_password
from app.security.secrets_store import SecretsStore

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage04CoreStaticAndSecurity(unittest.TestCase):
    def test_stage04_files_exist(self) -> None:
        required = [
            "core/requirements.txt",
            "core/Dockerfile",
            "core/README.md",
            "core/app/main.py",
            "core/app/config.py",
            "core/app/audit.py",
            "core/app/db/database.py",
            "core/app/db/migrations.py",
            "core/app/security/passwords.py",
            "core/app/security/secrets_store.py",
            "core/app/security/auth.py",
            "core/agent/policy.py",
            "core/agent/service.py",
            "core/app/integrations/homeassistant.py",
            "core/app/integrations/mqtt.py",
            "core/app/integrations/ollama.py",
            "core/app/api/health.py",
            "core/app/api/auth.py",
            "core/app/api/users.py",
            "core/app/api/settings.py",
            "core/app/api/services.py",
            "core/app/api/integrations.py",
            "core/app/api/audit.py",
        ]
        for rel in required:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

    def test_compose_core_has_no_docker_socket_and_caddy_routes_api(self) -> None:
        compose = (REPO_ROOT / "infrastructure/compose.yaml").read_text(encoding="utf-8")
        non_comment = "\n".join(
            line for line in compose.splitlines() if not line.lstrip().startswith("#")
        )
        caddy = (REPO_ROOT / "infrastructure/caddy/Caddyfile").read_text(encoding="utf-8")
        dockerfile = (REPO_ROOT / "core/Dockerfile").read_text(encoding="utf-8")
        deploy = (REPO_ROOT / "installer/deploy-stack.sh").read_text(encoding="utf-8")
        self.assertIn("container_name: homeai-core", non_comment)
        self.assertNotIn("/var/run/docker.sock", non_comment)
        self.assertIn("handle /api/v1/*", caddy)
        self.assertIn("reverse_proxy core:8000", caddy)
        self.assertIn("--uid 1000", dockerfile)
        self.assertIn('"${DATA_DIR}/core"', deploy)

    def test_password_hashing_and_token_hash(self) -> None:
        hashed = hash_password("SuperSecure!123")
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(verify_password("SuperSecure!123", hashed))
        self.assertFalse(verify_password("WrongPassword", hashed))
        self.assertEqual(len(hash_token("abc")), 64)

    def test_migrations_are_idempotent_and_seed_services(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.db")
            with db.session() as conn:
                first = run_migrations(conn)
                seed_default_services(conn)
                second = run_migrations(conn)
                count = conn.execute("SELECT COUNT(*) AS c FROM services").fetchone()["c"]
            self.assertIn("001_initial_schema", first)
            self.assertIn("002_hardware_samples", first)
            self.assertIn("003_setup_state", first)
            self.assertIn("004_model_manager", first)
            self.assertIn("005_ai_providers", first)
            self.assertIn("006_assistant_actions", first)
            self.assertIn("007_integrations", first)
            self.assertEqual(second, [])
            self.assertGreaterEqual(count, 8)

    def test_secrets_are_encrypted_at_rest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = Database(tmp_path / "test.db")
            store = SecretsStore(tmp_path / "secret.key")
            secret_value = "ha_ultra_secret_token_xyz"
            with db.session() as conn:
                run_migrations(conn)
                store.set_secret(conn, "homeassistant_token", secret_value, None)
                raw = conn.execute(
                    "SELECT ciphertext FROM secrets WHERE name = 'homeassistant_token'"
                ).fetchone()["ciphertext"]
                decrypted = store.get_secret(conn, "homeassistant_token")
                meta = store.list_secret_metadata(conn)
            self.assertNotIn(secret_value, raw)
            self.assertEqual(decrypted, secret_value)
            self.assertEqual(meta[0]["masked"], True)

    def test_agent_policy_allowlist(self) -> None:
        validate_operation("service.list")
        validate_operation("service.status", "homeassistant")
        validate_operation("service.restart", "nodered")
        with self.assertRaises(PolicyError):
            validate_operation("shell.exec", "whoami")
        with self.assertRaises(PolicyError):
            validate_operation("service.restart", "docker-host")


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage04CoreAPI(unittest.TestCase):
    def test_full_api_flow_rbac_audit_and_openapi(self) -> None:
        from fastapi.testclient import TestClient

        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.integrations.ollama import OllamaClient
        from app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg = Settings(
                data_dir=data_dir,
                ha_url="",
                mqtt_host="",
                ollama_url="",
                agent_mode="mock",
            )
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=OllamaClient(""),
            )
            with TestClient(app) as client:
                # 1. Public healthz and OpenAPI
                r = client.get("/api/v1/healthz")
                self.assertEqual(r.status_code, 200)
                expected_version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
                self.assertEqual(r.json()["version"], expected_version)
                openapi = client.get("/openapi.json")
                self.assertEqual(openapi.status_code, 200)
                self.assertIn("/api/v1/auth/bootstrap", openapi.json()["paths"])

                # 2. Protected route rejects unauthenticated access
                self.assertEqual(client.get("/api/v1/services").status_code, 401)

                # 3. Bootstrap first admin with pairing code; second attempt fails
                pairing_code = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={
                        "pairing_code": pairing_code,
                        "username": "admin",
                        "password": "AdminPassword!1",
                    },
                )
                self.assertEqual(boot.status_code, 201)
                self.assertFalse((data_dir / "pairing.code").exists())
                admin_token = boot.json()["access_token"]
                admin_headers = {"Authorization": f"Bearer {admin_token}"}

                boot_again = client.post(
                    "/api/v1/auth/bootstrap",
                    json={
                        "pairing_code": pairing_code,
                        "username": "admin2",
                        "password": "AdminPassword!2",
                    },
                )
                self.assertEqual(boot_again.status_code, 403)

                # 4. Create standard user and verify RBAC restrictions
                created = client.post(
                    "/api/v1/users",
                    headers=admin_headers,
                    json={"username": "maria", "password": "UserPassword!1", "role": "usuario"},
                )
                self.assertEqual(created.status_code, 201)
                user_login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "maria", "password": "UserPassword!1"},
                )
                self.assertEqual(user_login.status_code, 200)
                user_headers = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

                self.assertEqual(client.get("/api/v1/users", headers=user_headers).status_code, 403)
                self.assertEqual(
                    client.post("/api/v1/services/nodered/restart", headers=user_headers).status_code,
                    403,
                )

                # 5. Secrets stored encrypted, never returned in plaintext
                put_sec = client.put(
                    "/api/v1/secrets/ha_token",
                    headers=admin_headers,
                    json={"value": "super_secret_12345"},
                )
                self.assertEqual(put_sec.status_code, 200)
                listed = client.get("/api/v1/secrets", headers=admin_headers)
                self.assertEqual(listed.status_code, 200)
                self.assertNotIn("super_secret_12345", listed.text)

                # 6. Privileged agent allowlist & audit
                ok_restart = client.post("/api/v1/services/nodered/restart", headers=admin_headers)
                self.assertEqual(ok_restart.status_code, 200)
                denied = client.post(
                    "/api/v1/services/agent/execute",
                    headers=admin_headers,
                    json={"operation": "shell.exec", "target": "rm -rf /"},
                )
                self.assertEqual(denied.status_code, 403)

                # 7. Degraded integrations status
                integ = client.get("/api/v1/integrations/status", headers=user_headers)
                self.assertEqual(integ.status_code, 200)
                self.assertEqual(integ.json()["ollama"]["status"], "disabled")

                # 8. Audit trail recorded actions
                audit_resp = client.get("/api/v1/audit", headers=admin_headers)
                self.assertEqual(audit_resp.status_code, 200)
                actions = {ev["action"] for ev in audit_resp.json()}
                self.assertIn("auth.bootstrap", actions)
                self.assertIn("agent.service.restart", actions)
                self.assertIn("agent.shell.exec", actions)

                # 9. Logout revokes session
                self.assertEqual(client.post("/api/v1/auth/logout", headers=user_headers).status_code, 200)
                self.assertEqual(client.get("/api/v1/auth/me", headers=user_headers).status_code, 401)
