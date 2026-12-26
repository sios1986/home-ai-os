"""Unit & API tests for Stage 14 (v0.8.0) — Signed updates, compatibility, rollback, catalogs, and maintenance."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "core"))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from updates.catalog_updater import apply_catalog_update, get_catalog_status, rollback_catalog  # noqa: E402
from updates.checker import check_compatibility, compare_semver, is_within_maintenance_window  # noqa: E402
from updates.manifest import (  # noqa: E402
    canonical_manifest_bytes,
    generate_ed25519_keypair,
    load_trusted_public_keys,
    sign_manifest,
    validate_manifest,
    verify_artifact_sha256,
    verify_manifest_signature,
)


def _sample_manifest(
    *,
    kind: str = "app",
    version: str = "0.8.1",
    channel: str = "stable",
    min_ram_gb: int = 8,
    required_disk_mb: int = 100,
    arch: str = "amd64",
    artifacts: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "release_id": f"homeai-{kind}-{version}",
        "kind": kind,
        "version": version,
        "channel": channel,
        "published_at": "2026-12-26T00:00:00Z",
        "notes_es": "Mejoras de estabilidad y seguridad.",
        "notes_en": "Stability and security improvements.",
        "arch": arch,
        "min_current_version": "0.7.0",
        "min_ram_gb": min_ram_gb,
        "required_disk_mb": required_disk_mb,
        "requires_os_reboot": False,
        "rollback_to": "0.8.0",
        "artifacts": artifacts or [],
    }


class TestStage14UpdatesStatic(unittest.TestCase):
    def test_ed25519_signing_tamper_rotation_and_artifact_sha256(self) -> None:
        priv1, pub1 = generate_ed25519_keypair()
        priv2, pub2 = generate_ed25519_keypair()
        manifest = _sample_manifest()
        sig = sign_manifest(manifest, priv1)

        self.assertTrue(verify_manifest_signature(manifest, sig, [pub1]))
        self.assertTrue(verify_manifest_signature(manifest, sig, [pub2, pub1]))
        self.assertFalse(verify_manifest_signature(manifest, sig, [pub2]))

        tampered = dict(manifest)
        tampered["version"] = "0.9.9"
        self.assertFalse(verify_manifest_signature(tampered, sig, [pub1]))

        sig2 = sign_manifest(manifest, priv2)
        with tempfile.TemporaryDirectory() as tmp:
            keyring = Path(tmp) / "trusted.pem"
            keyring.write_bytes(pub1 + b"\n" + pub2)
            loaded = load_trusted_public_keys(keyring)
            self.assertEqual(len(loaded), 2)
            self.assertTrue(verify_manifest_signature(manifest, sig2, loaded))

            art = Path(tmp) / "bundle.bin"
            art.write_bytes(b"homeai-update-payload")
            digest = hashlib.sha256(b"homeai-update-payload").hexdigest()
            self.assertTrue(verify_artifact_sha256(art, digest))
            self.assertFalse(verify_artifact_sha256(art, "0" * 64))

        bad_path = _sample_manifest(
            artifacts=[{"name": "evil.bin", "sha256": "a" * 64, "size_bytes": 1, "target": "../etc/passwd"}]
        )
        with self.assertRaises(ValueError):
            validate_manifest(bad_path)

    def test_semver_compatibility_and_maintenance_window(self) -> None:
        self.assertEqual(compare_semver("0.8.0", "0.8.1"), -1)
        self.assertEqual(compare_semver("1.0.0-rc.1", "1.0.0"), -1)
        self.assertEqual(compare_semver("0.8.0", "0.8.0"), 0)

        m_ok = validate_manifest(_sample_manifest(version="0.8.1", channel="stable", required_disk_mb=50))
        res_ok = check_compatibility(
            m_ok,
            current_version="0.8.0",
            allowed_channel="stable",
            free_disk_bytes=1024 * 1024 * 1024,
            total_ram_bytes=8 * 1024**3,
            arch="x86_64",
        )
        self.assertTrue(res_ok["compatible"])

        m_beta = validate_manifest(_sample_manifest(version="0.9.0-beta.1", channel="beta"))
        res_beta = check_compatibility(
            m_beta,
            current_version="0.8.0",
            allowed_channel="stable",
            free_disk_bytes=2 * 1024**3,
            total_ram_bytes=8 * 1024**3,
            arch="amd64",
        )
        self.assertFalse(res_beta["compatible"])
        self.assertTrue(any("channel_mismatch" in r for r in res_beta["reasons"]))

        m_big = validate_manifest(_sample_manifest(version="0.8.2", min_ram_gb=16, required_disk_mb=500))
        res_bad = check_compatibility(
            m_big,
            current_version="0.8.0",
            allowed_channel="beta",
            free_disk_bytes=100 * 1024 * 1024,
            total_ram_bytes=8 * 1024**3,
            arch="arm64",
        )
        self.assertFalse(res_bad["compatible"])
        self.assertTrue(any("arch_mismatch" in r for r in res_bad["reasons"]))
        self.assertTrue(any("insufficient_ram" in r for r in res_bad["reasons"]))
        self.assertTrue(any("insufficient_disk" in r for r in res_bad["reasons"]))

        # Overnight window 23:00-04:00 America/Mexico_City (UTC-6)
        self.assertTrue(
            is_within_maintenance_window(
                datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc),  # 00:30 CST
                window_start="23:00",
                window_end="04:00",
                tz_name="America/Mexico_City",
            )
        )
        self.assertFalse(
            is_within_maintenance_window(
                datetime(2026, 12, 26, 18, 0, tzinfo=timezone.utc),  # 12:00 CST
                window_start="23:00",
                window_end="04:00",
                tz_name="America/Mexico_City",
            )
        )

    def test_catalog_updater_atomic_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            udir = Path(tmp)
            cat_v1 = {
                "schema_version": 1,
                "updated_at": "2026-12-26",
                "models": [{"id": "m1", "ollama_tag": "qwen2.5:1.5b-instruct"}],
            }
            cat_v2 = {
                "schema_version": 1,
                "updated_at": "2026-12-27",
                "models": [{"id": "m2", "ollama_tag": "llama3.2:3b-instruct"}],
            }
            r1 = apply_catalog_update(udir, "intelligence", cat_v1)
            self.assertFalse(r1["rollback_available"])
            r2 = apply_catalog_update(udir, "intelligence", cat_v2)
            self.assertTrue(r2["rollback_available"])

            st = get_catalog_status(udir)
            self.assertTrue(st["intelligence"]["override_active"])
            self.assertEqual(st["intelligence"]["updated_at"], "2026-12-27")

            rb = rollback_catalog(udir, "intelligence")
            self.assertTrue(rb["rolled_back"])
            restored = json.loads(Path(rb["path"]).read_text(encoding="utf-8"))
            self.assertEqual(restored["updated_at"], "2026-12-26")

            with self.assertRaises(ValueError):
                apply_catalog_update(udir, "arbitrary", cat_v1)

    def test_apply_update_script_dry_run(self) -> None:
        script = REPO_ROOT / "maintenance" / "apply-update.sh"
        self.assertTrue(script.is_file())
        priv, pub = generate_ed25519_keypair()
        manifest = _sample_manifest()
        sig = sign_manifest(manifest, priv)
        with tempfile.TemporaryDirectory() as tmp:
            mfile = Path(tmp) / "manifest.json"
            sfile = Path(tmp) / "manifest.sig"
            pfile = Path(tmp) / "pub.pem"
            mfile.write_text(json.dumps(manifest), encoding="utf-8")
            sfile.write_text(sig, encoding="utf-8")
            pfile.write_bytes(pub)
            res = subprocess.run(
                [str(script), "--dry-run", "--manifest", str(mfile), "--sig", str(sfile), "--pubkey", str(pfile)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
            self.assertIn("signature_valid=True", res.stdout)


class TestStage14UpdatesAPI(unittest.TestCase):
    def _make_client(self, tmp: str) -> tuple[TestClient, object]:
        base = Path(tmp)
        cfg = Settings(
            data_dir=base / "core",
            backups_dir=base / "backups",
            updates_dir=base / "updates",
            update_mode="mock",
            auth_rate_limit_per_min=30,
        )
        app = create_app(cfg)
        return TestClient(app), app

    def _auth_headers(self, client: TestClient, username: str, password: str) -> dict[str, str]:
        resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        self.assertEqual(resp.status_code, 200, msg=resp.text)
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def test_full_updates_api_rbac_auto_rollback_catalog_and_maintenance(self) -> None:
        priv, pub = generate_ed25519_keypair()
        untrusted_priv, _ = generate_ed25519_keypair()

        with tempfile.TemporaryDirectory() as tmp:
            client, app = self._make_client(tmp)
            with client:
                pair = (Path(tmp) / "core" / "pairing.code").read_text(encoding="utf-8").strip()
                boot = client.post(
                    "/api/v1/auth/bootstrap",
                    json={"pairing_code": pair, "username": "admin", "password": "StrongPassword!123"},
                )
                self.assertEqual(boot.status_code, 201, msg=boot.text)
                admin_hdr = {"Authorization": f"Bearer {boot.json()['access_token']}"}

                for uname, role in (("tech1", "tecnico"), ("user1", "usuario")):
                    r = client.post(
                        "/api/v1/users",
                        headers=admin_hdr,
                        json={"username": uname, "password": "StrongPassword!123", "role": role},
                    )
                    self.assertEqual(r.status_code, 201, msg=r.text)

                tech_hdr = self._auth_headers(client, "tech1", "StrongPassword!123")
                user_hdr = self._auth_headers(client, "user1", "StrongPassword!123")

                # RBAC checks
                self.assertEqual(client.get("/api/v1/updates/status").status_code, 401)
                self.assertEqual(client.get("/api/v1/updates/status", headers=user_hdr).status_code, 403)
                st = client.get("/api/v1/updates/status", headers=tech_hdr)
                self.assertEqual(st.status_code, 200)
                self.assertEqual(st.json()["current_version"], "0.8.0")
                self.assertFalse(st.json()["trusted_keys_configured"])

                # Maintenance config (admin only)
                self.assertEqual(
                    client.put("/api/v1/updates/maintenance", headers=tech_hdr, json={"channel": "beta"}).status_code,
                    403,
                )
                maint = client.put(
                    "/api/v1/updates/maintenance",
                    headers=admin_hdr,
                    json={
                        "enabled": True,
                        "channel": "stable",
                        "window_start": "01:00",
                        "window_end": "03:30",
                        "timezone": "America/Mexico_City",
                        "auto_check": True,
                        "auto_apply_catalogs": False,
                        "auto_apply_apps": False,
                    },
                )
                self.assertEqual(maint.status_code, 200, msg=maint.text)

                # Fail closed when no trusted public keys are configured
                manifest = _sample_manifest(version="0.8.1", channel="stable")
                sig = sign_manifest(manifest, priv)
                app.state.update_free_disk_bytes = 5 * 1024**3
                app.state.update_host_ram_bytes = 8 * 1024**3

                denied_nokey = client.post(
                    "/api/v1/updates/apply",
                    headers=admin_hdr,
                    json={"manifest": manifest, "signature_b64": sig, "dry_run": False},
                )
                self.assertEqual(denied_nokey.status_code, 403)

                # Inject trusted key
                app.state.update_trusted_public_keys = [pub]

                # Dry run succeeds without modifying DB
                dry = client.post(
                    "/api/v1/updates/apply",
                    headers=admin_hdr,
                    json={"manifest": manifest, "signature_b64": sig, "dry_run": True},
                )
                self.assertEqual(dry.status_code, 200, msg=dry.text)
                self.assertTrue(dry.json()["signature_trusted"])
                self.assertTrue(dry.json()["compatibility"]["compatible"])

                # Untrusted signature denied (403)
                bad_sig = sign_manifest(manifest, untrusted_priv)
                denied_sig = client.post(
                    "/api/v1/updates/apply",
                    headers=admin_hdr,
                    json={"manifest": manifest, "signature_b64": bad_sig, "dry_run": False},
                )
                self.assertEqual(denied_sig.status_code, 403)

                # Seed a setting before update to verify real rollback restoration
                client.put("/api/v1/settings/marker_stage14", headers=admin_hdr, json={"value": "before"})

                # Simulate broken update whose healthcheck fails -> automatic rollback (502)
                def _mutate_and_break(_app: object, _m: object) -> None:
                    with app.state.db.session() as conn:
                        conn.execute(
                            "UPDATE settings SET value_json = ? WHERE key = 'marker_stage14'",
                            (json.dumps("corrupted"),),
                        )

                app.state.update_apply_hook = _mutate_and_break
                app.state.update_healthcheck = lambda _app: (False, "simulated_health_failure")
                failed_upd = client.post(
                    "/api/v1/updates/apply",
                    headers=admin_hdr,
                    json={"manifest": manifest, "signature_b64": sig, "dry_run": False},
                )
                self.assertEqual(failed_upd.status_code, 502, msg=failed_upd.text)
                self.assertEqual(failed_upd.json()["status"], "rolled_back")
                self.assertEqual(
                    client.get("/api/v1/settings", headers=admin_hdr).json()["marker_stage14"],
                    "before",
                )

                # Successful apply with encrypted pre-backup + manual rollback
                app.state.update_apply_hook = None
                app.state.update_healthcheck = lambda _app: (True, "ok")
                applied = client.post(
                    "/api/v1/updates/apply",
                    headers=admin_hdr,
                    json={
                        "manifest": manifest,
                        "signature_b64": sig,
                        "backup_passphrase": "BackupPassword!123",
                        "dry_run": False,
                    },
                )
                self.assertEqual(applied.status_code, 200, msg=applied.text)
                upd_id = applied.json()["update_id"]
                self.assertTrue(applied.json()["backup_file"].endswith(".haosbackup"))

                rb = client.post(f"/api/v1/updates/{upd_id}/rollback", headers=admin_hdr)
                self.assertEqual(rb.status_code, 200, msg=rb.text)
                self.assertEqual(rb.json()["status"], "rolled_back")

                # Independent signed catalog apply + SHA-256 tamper rejection + rollback
                cat_payload = {
                    "schema_version": 1,
                    "updated_at": "2026-12-26",
                    "integrations": [{"id": "demo_proto", "display_name": "Demo Proto"}],
                }
                cat_sha = hashlib.sha256(canonical_manifest_bytes(cat_payload)).hexdigest()
                cat_manifest = _sample_manifest(
                    kind="catalog",
                    version="1.0.1",
                    artifacts=[
                        {
                            "name": "integrations.catalog.json",
                            "sha256": cat_sha,
                            "size_bytes": len(canonical_manifest_bytes(cat_payload)),
                            "target": "integrations.catalog.json",
                        }
                    ],
                )
                cat_sig = sign_manifest(cat_manifest, priv)

                # Tampered payload behind valid manifest signature must be rejected (400)
                tampered_cat = dict(cat_payload, updated_at="2099-01-01")
                bad_cat = client.post(
                    "/api/v1/updates/catalog/apply",
                    headers=admin_hdr,
                    json={
                        "manifest": cat_manifest,
                        "signature_b64": cat_sig,
                        "catalog_kind": "integrations",
                        "payload": tampered_cat,
                    },
                )
                self.assertEqual(bad_cat.status_code, 400, msg=bad_cat.text)

                ok_cat1 = client.post(
                    "/api/v1/updates/catalog/apply",
                    headers=admin_hdr,
                    json={
                        "manifest": cat_manifest,
                        "signature_b64": cat_sig,
                        "catalog_kind": "integrations",
                        "payload": cat_payload,
                    },
                )
                self.assertEqual(ok_cat1.status_code, 200, msg=ok_cat1.text)
                self.assertEqual(ok_cat1.json()["kind"], "integrations")

                hist = client.get("/api/v1/updates/history", headers=admin_hdr)
                self.assertEqual(hist.status_code, 200)
                self.assertGreaterEqual(len(hist.json()), 3)
