import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestStage03Infrastructure(unittest.TestCase):
    def test_stage03_files_exist(self) -> None:
        expected = [
            "infrastructure/compose.yaml",
            "infrastructure/caddy/Caddyfile",
            "infrastructure/mosquitto/mosquitto.conf",
            "infrastructure/.env.example",
            "installer/install-docker.sh",
            "installer/deploy-stack.sh",
        ]
        for rel in expected:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing file: {rel}")

    def test_compose_has_no_latest_or_docker_socket(self) -> None:
        raw = (REPO_ROOT / "infrastructure/compose.yaml").read_text(encoding="utf-8")
        non_comment = "\n".join(
            line for line in raw.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertNotIn(":latest", non_comment)
        self.assertNotIn("/var/run/docker.sock", non_comment)
        self.assertIn("restart: unless-stopped", non_comment)
        self.assertIn("healthcheck:", non_comment)
        self.assertIn("mem_limit:", non_comment)
        self.assertIn('profiles: ["ai"]', non_comment)
        self.assertIn('profiles: ["monitoring"]', non_comment)
        self.assertIn('profiles: ["protocols"]', non_comment)

    def test_mosquitto_requires_auth(self) -> None:
        content = (REPO_ROOT / "infrastructure/mosquitto/mosquitto.conf").read_text(
            encoding="utf-8"
        )
        self.assertIn("allow_anonymous false", content)
        self.assertIn("password_file /mosquitto/config/passwd", content)

    def test_caddy_has_healthz_and_security_headers(self) -> None:
        content = (REPO_ROOT / "infrastructure/caddy/Caddyfile").read_text(
            encoding="utf-8"
        )
        self.assertIn("/healthz", content)
        self.assertIn("X-Content-Type-Options", content)
        self.assertIn("X-Frame-Options", content)

    def test_scripts_dry_run(self) -> None:
        for script in ("installer/install-docker.sh", "installer/deploy-stack.sh"):
            res = subprocess.run(
                [str(REPO_ROOT / script), "--dry-run"],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("[DRY-RUN]", res.stdout)

    def test_docker_compose_config_valid(self) -> None:
        if not shutil.which("docker"):
            self.skipTest("docker CLI not installed")
        res = subprocess.run(
            [
                "docker",
                "compose",
                "-f",
                str(REPO_ROOT / "infrastructure/compose.yaml"),
                "--env-file",
                str(REPO_ROOT / "infrastructure/.env.example"),
                "config",
                "--quiet",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"compose config failed: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
