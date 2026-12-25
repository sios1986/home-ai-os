import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

REQUIRED_DIRS = [
    ".aidlc",
    ".agents/rules",
    ".cursor/rules",
    ".github/workflows",
    "aidlc-docs/work-items",
    "documentation",
    "iso",
    "installer",
    "infrastructure",
    "core",
    "intelligence",
    "hardware",
    "integrations",
    "frontend",
    "maintenance",
    "security",
    "templates",
    "tests/unit",
    "models",
    "LICENSES",
]

REQUIRED_FILES = [
    "VERSION",
    ".gitignore",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "README.md",
    "ARCHITECTURE.md",
    "REQUIREMENTS.md",
    "ROADMAP.md",
    "SECURITY.md",
    "TESTING.md",
    "PROGRESS.md",
    "CHANGELOG.md",
    "documentation/HomeAI-OS-Plan-Completo.md",
    "templates/env.example",
    "installer/dev-setup.sh",
    ".github/workflows/ci.yml",
    ".agents/rules/home-ai-os.md",
    ".cursor/rules/home-ai-os.mdc",
    "aidlc-docs/aidlc-state.md",
    "aidlc-docs/developer-handoff.md",
    "aidlc-docs/audit.md",
    "aidlc-docs/work-items/WI-001.md",
    "models/README.md",
]

AIDLC_FILES = [
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".agents/AGENTS.md",
    ".agents/rules/aidlc.md",
    ".aidlc/Rules/common/adaptive-mcp-selection.md",
    ".aidlc/Rules/common/artifact-maintenance.md",
    ".aidlc/Rules/common/completion-gate.md",
    ".aidlc/Rules/common/composite-work-item-planning.md",
    ".aidlc/Rules/common/evidence-budget.md",
    ".aidlc/Rules/common/investigation-budget.md",
    ".aidlc/Rules/common/production-debug-budget.md",
    ".aidlc/Rules/common/tool-execution-budget.md",
    ".aidlc/Rules/common/validation-budget.md",
    ".aidlc/Rules/common/work-item-profiles.md",
    ".aidlc/Rules/common/work-item-record.md",
    ".aidlc/Rules/construction/build-and-test.md",
    ".aidlc/Rules/extensions/security.md",
    ".aidlc/Rules/inception/requirements-analysis.md",
    ".aidlc/Rules/operations/deploy.md",
    ".aidlc/workspace/core-workflow.md",
    ".aidlc/workspace/request-admission.md",
]


class TestRepositoryStructure(unittest.TestCase):
    def test_required_directories_exist(self) -> None:
        for rel in REQUIRED_DIRS:
            path = REPO_ROOT / rel
            self.assertTrue(path.is_dir(), f"Missing directory: {rel}")

    def test_required_files_exist(self) -> None:
        for rel in REQUIRED_FILES:
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing file: {rel}")

    def test_aidlc_files_present(self) -> None:
        for rel in AIDLC_FILES:
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing AI-DLC file: {rel}")

    def test_agents_md_keeps_preflight_and_links_domain_rules(self) -> None:
        content = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("AI-DLC PRE-FLIGHT . <WI|PENDING-ID>", content)
        self.assertIn(".agents/rules/home-ai-os.md", content)

    def test_version_is_valid_semver(self) -> None:
        version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_models_directory_has_no_model_weights(self) -> None:
        entries = {p.name for p in (REPO_ROOT / "models").iterdir()}
        self.assertTrue(
            entries.issubset({".gitkeep", "README.md"}),
            f"Unexpected files in models/: {sorted(entries)}",
        )

    def test_no_forbidden_tracked_files_in_git(self) -> None:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        forbidden = re.compile(
            r"(^|/)\.env($|\.(?!example$))|\.(pem|key|p12|pfx|iso|img|qcow2)$"
        )
        offenders = [
            line for line in result.stdout.splitlines() if forbidden.search(line)
        ]
        self.assertEqual(offenders, [], f"Forbidden tracked files: {offenders}")


if __name__ == "__main__":
    unittest.main()
