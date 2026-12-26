"""Unit and API tests for Stage 13 — Seguridad y recuperación (v0.7.0)."""

from __future__ import annotations

import importlib.util
import sqlite3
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

from security.audit_repo import run_audit
from security.backup import create_encrypted_backup, restore_encrypted_backup
from security.identity import ensure_instance_identity

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestStage13SecurityStatic(unittest.TestCase):
    def test_unique_instance_identity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            id1 = ensure_instance_identity(Path(tmp) / "a/instance.json")
            id1_again = ensure_instance_identity(Path(tmp) / "a/instance.json")
            id2 = ensure_instance_identity(Path(tmp) / "b/instance.json")
            self.assertEqual(id1["instance_id"], id1_again["instance_id"])
            self.assertNotEqual(id1["instance_id"], id2["instance_id"])
            self.assertNotEqual(id1["fingerprint"], id2["fingerprint"])

    def test_encrypted_backup_restore_on_other_host_and_wrong_passphrase(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "src/homeai.db"
            db_path.parent.mkdir(parents=True)
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE items (k TEXT PRIMARY KEY, v TEXT)")
            conn.execute("INSERT INTO items VALUES ('home', 'casa-norte')")
            conn.commit()
            conn.close()

            ha_dir = root / "src/ha"
            ha_dir.mkdir()
            (ha_dir / "configuration.yaml").write_text("default_config:\n", encoding="utf-8")

            archive = root / "backups/test.haosbackup"
            meta = create_encrypted_backup(
                output_file=archive,
                passphrase="StrongPassphrase!2026",
                sqlite_db=db_path,
                extra_dirs={"homeassistant": ha_dir},
            )
            self.assertGreater(meta["size_bytes"], 0)
            self.assertEqual(meta["file_count"], 2)
            # Plaintext never appears inside encrypted archive
            self.assertNotIn(b"casa-norte", archive.read_bytes())

            # Wrong passphrase rejected
            with self.assertRaises(PermissionError):
                restore_encrypted_backup(
                    backup_file=archive,
                    target_dir=root / "bad_restore",
                    passphrase="WrongPassphrase!99",
                )

            # Valid restore onto separate directory with SHA-256 verification
            res = restore_encrypted_backup(
                backup_file=archive,
                target_dir=root / "other_host",
                passphrase="StrongPassphrase!2026",
            )
            self.assertTrue(res["verified"])
            r_conn = sqlite3.connect(str(root / "other_host/core/homeai.db"))
            val = r_conn.execute("SELECT v FROM items WHERE k = 'home'").fetchone()[0]
            r_conn.close()
            self.assertEqual(val, "casa-norte")

    def test_repo_audit_clean_and_network_rollback_dry_run(self) -> None:
        report = run_audit(REPO_ROOT)
        self.assertTrue(report["ok"], f"Audit findings: {report['findings']}")

        script = REPO_ROOT / "security/network-rollback.sh"
        self.assertTrue(script.is_file())
        out = subprocess.run(
            ["bash", str(script), "--dry-run", "--timeout-sec", "45"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("DRY-RUN", out.stdout)
        self.assertIn("45s", out.stdout)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in current Python environment")
class TestStage13RecoveryAndRateLimitAPI(unittest.TestCase):
    def test_rate_limit_backup_restore_factory_reset_and_rbac(self) -> None:
        from fastapi.testclient import TestClient

        from app.config import Settings
        from app.integrations.homeassistant import HomeAssistantClient
        from app.integrations.mqtt import MqttClient
        from app.integrations.ollama import OllamaClient
        from app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "core"
            backups_dir = Path(tmp) / "backups"
            cfg = Settings(
                data_dir=data_dir,
                backups_dir=backups_dir,
                auth_rate_limit_per_min=5,
                ha_url="",
                mqtt_host="",
                ollama_url="",
            )
            app = create_app(
                cfg,
                ha_client=HomeAssistantClient(""),
                mqtt_client=MqttClient(""),
                ollama_client=OllamaClient(""),
            )
            with TestClient(app) as client:
                pairing = (data_dir / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pairing, "username": "admin", "password": "AdminPassword!1"},
                )
                admin_h = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                # Identity & security check
                ident = client.get("/api/v1/recovery/identity", headers=admin_h)
                self.assertEqual(ident.status_code, 200)
                self.assertIn("fingerprint", ident.json())

                sec = client.get("/api/v1/recovery/security-check", headers=admin_h)
                self.assertEqual(sec.status_code, 200)
                self.assertTrue(sec.json()["repo_hygiene_ok"])

                # Encrypted backup & restore via API
                bkp = client.post(
                    "/api/v1/recovery/backup",
                    headers=admin_h,
                    json={"passphrase": "BackupPassword!2026", "label": "ci"},
                )
                self.assertEqual(bkp.status_code, 201)
                b_name = bkp.json()["name"]

                rest = client.post(
                    "/api/v1/recovery/restore",
                    headers=admin_h,
                    json={"backup_name": b_name, "passphrase": "BackupPassword!2026", "target_subdir": "verify"},
                )
                self.assertEqual(rest.status_code, 200)
                self.assertTrue(rest.json()["verified"])

                # Factory reset requires exact confirm='RESET'
                self.assertEqual(
                    client.post(
                        "/api/v1/recovery/factory-reset",
                        headers=admin_h,
                        json={"confirm": "NO", "backup_passphrase": "ResetPassword!2026"},
                    ).status_code,
                    400,
                )
                fr = client.post(
                    "/api/v1/recovery/factory-reset",
                    headers=admin_h,
                    json={"confirm": "RESET", "backup_passphrase": "ResetPassword!2026", "dry_run": True},
                )
                self.assertEqual(fr.status_code, 200)
                self.assertEqual(fr.json()["status"], "dry_run")

                # Rate limiter returns 429 after exceeding max_requests (5)
                codes = [
                    client.post(
                        "/api/v1/auth/login",
                        json={"username": "admin", "password": "wrong-password"},
                    ).status_code
                    for _ in range(7)
                ]
                self.assertIn(429, codes)
