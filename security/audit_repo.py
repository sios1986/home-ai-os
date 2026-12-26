"""Read-only repository security & ISO hygiene audit (CLI: python3 -m security.audit_repo)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_TRACKED_RE = re.compile(
    r"(^|/)\.env($|\.(?!example$))|\.(pem|key|p12|pfx|iso|qcow2|img|db)$"
)

# Built from parts so this scanner itself never contains literal provider hosts
DISALLOWED_PROVIDER_HOSTS = (
    "api." + "openai.com",
    "generativelanguage." + "googleapis.com",
    "api." + "anthropic.com",
)


def run_audit(repo_root: Path = REPO_ROOT) -> dict[str, object]:
    findings: list[str] = []

    try:
        res = subprocess.run(
            ["git", "ls-files"],
            cwd=str(repo_root),
            check=True,
            capture_output=True,
            text=True,
        )
        tracked = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except Exception as exc:
        return {"ok": False, "findings": [f"git ls-files failed: {exc}"]}

    for rel in tracked:
        if FORBIDDEN_TRACKED_RE.search(rel):
            findings.append(f"Forbidden sensitive/binary file tracked: {rel}")
        if rel.startswith("models/") and rel not in {"models/.gitkeep", "models/README.md"}:
            findings.append(f"Model artifact tracked inside models/: {rel}")

    compose_path = repo_root / "infrastructure/compose.yaml"
    if compose_path.is_file():
        non_comment = "\n".join(
            l for l in compose_path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")
        )
        if "/var/run/docker.sock" in non_comment:
            findings.append("docker.sock mount detected in infrastructure/compose.yaml")
        if ":latest" in non_comment:
            findings.append("Unpinned :latest image tag detected in infrastructure/compose.yaml")

    for scan_dir in ("core", "intelligence"):
        base = repo_root / scan_dir
        if not base.is_dir():
            continue
        for py in base.rglob("*.py"):
            if ".venv" in py.parts:
                continue
            text = py.read_text(encoding="utf-8", errors="ignore")
            for host in DISALLOWED_PROVIDER_HOSTS:
                if host in text:
                    findings.append(f"Hardcoded external provider host '{host}' in {py.relative_to(repo_root)}")

    return {"ok": len(findings) == 0, "findings": findings}


def main() -> int:
    report = run_audit()
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
