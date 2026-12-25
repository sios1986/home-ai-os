import json
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestStage02BaseSystem(unittest.TestCase):
    def test_stage02_files_exist(self) -> None:
        expected = [
            "installer/apt/sources.list.trixie",
            "installer/apt/packages-base.txt",
            "installer/apt/packages-kiosk.txt",
            "installer/config/avahi/homeai.service",
            "installer/config/nftables/homeai.nft",
            "installer/config/profiles/server.conf",
            "installer/config/profiles/kiosk.conf",
            "installer/systemd/homeai-baseline.service",
            "installer/base-system.sh",
            "maintenance/measure-baseline.sh",
        ]
        for rel in expected:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing file: {rel}")

    def test_base_packages_are_headless(self) -> None:
        pkgs = [
            line.strip()
            for line in (REPO_ROOT / "installer/apt/packages-base.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        for desktop_pkg in ("xfce4", "gnome", "kde-plasma-desktop", "chromium", "lightdm"):
            self.assertNotIn(desktop_pkg, pkgs)
        for required in ("network-manager", "avahi-daemon", "nftables", "openssh-server"):
            self.assertIn(required, pkgs)

    def test_sources_list_targets_debian_trixie(self) -> None:
        content = (REPO_ROOT / "installer/apt/sources.list.trixie").read_text(
            encoding="utf-8"
        )
        self.assertIn("deb https://deb.debian.org/debian trixie ", content)
        self.assertIn("trixie-updates", content)
        self.assertIn("trixie-security", content)

    def test_nftables_is_default_drop_and_allows_required_ports(self) -> None:
        content = (REPO_ROOT / "installer/config/nftables/homeai.nft").read_text(
            encoding="utf-8"
        )
        self.assertIn("policy drop;", content)
        self.assertIn("tcp dport 22 accept", content)
        self.assertIn("tcp dport { 80, 443 } accept", content)
        self.assertIn("udp dport 5353 accept", content)

    def test_base_system_dry_run_server_and_kiosk(self) -> None:
        script = str(REPO_ROOT / "installer/base-system.sh")
        for profile in ("server", "kiosk"):
            res = subprocess.run(
                [script, "--dry-run", "--profile", profile],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn(f"Profile:  {profile}", res.stdout)
            self.assertIn("[DRY-RUN]", res.stdout)
            if profile == "server":
                self.assertNotIn("Optional kiosk packages", res.stdout)
            else:
                self.assertIn("Optional kiosk packages", res.stdout)

    def test_measure_baseline_json_formula(self) -> None:
        script = str(REPO_ROOT / "maintenance/measure-baseline.sh")
        res = subprocess.run(
            [script, "--json"],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(res.stdout)
        mem = data["memory_bytes"]
        r = mem["total"]
        s = mem["used_estimated"]
        gib = 1024 ** 3
        expected_m = max(2 * gib, int(0.25 * r))
        expected_b = max(0, min(int(0.45 * r), r - s - expected_m))
        self.assertEqual(mem["ai_margin_M"], expected_m)
        self.assertEqual(mem["ai_budget_B"], expected_b)
        self.assertGreater(r, 0)


if __name__ == "__main__":
    unittest.main()
