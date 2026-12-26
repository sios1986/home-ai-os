"""Signed update manifests (Ed25519) and SHA-256 artifact verification.

Zero private keys are stored in the repository or ISO images.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_KINDS = frozenset({"app", "catalog"})
ALLOWED_CHANNELS = frozenset({"stable", "beta"})
_PEM_PUB_RE = re.compile(
    rb"-----BEGIN PUBLIC KEY-----.*?-----END PUBLIC KEY-----",
    re.DOTALL,
)


@dataclass(frozen=True)
class UpdateArtifact:
    name: str
    sha256: str
    size_bytes: int
    target: str


@dataclass(frozen=True)
class UpdateManifest:
    schema_version: int
    release_id: str
    kind: str
    version: str
    channel: str
    published_at: str
    notes_es: str
    notes_en: str
    arch: str
    min_current_version: str
    min_ram_gb: int
    required_disk_mb: int
    requires_os_reboot: bool
    rollback_to: str
    artifacts: tuple[UpdateArtifact, ...]
    raw: dict[str, Any]


def _is_safe_rel_target(target: str) -> bool:
    if not target or target.startswith("/") or target.startswith("\\"):
        return False
    if "\\" in target or "\x00" in target:
        return False
    parts = target.split("/")
    return all(part not in {"", ".", ".."} for part in parts)


def validate_manifest(data: dict[str, Any]) -> UpdateManifest:
    """Validate manifest schema strictly and return a typed UpdateManifest."""
    if not isinstance(data, dict):
        raise ValueError("Manifest must be a JSON object")

    schema_version = data.get("schema_version")
    if schema_version != 1:
        raise ValueError(f"Unsupported manifest schema_version: {schema_version}")

    release_id = str(data.get("release_id", "")).strip()
    if not release_id or not re.match(r"^[a-zA-Z0-9._-]+$", release_id):
        raise ValueError("Invalid or missing release_id")

    kind = str(data.get("kind", "")).strip().lower()
    if kind not in ALLOWED_KINDS:
        raise ValueError(f"Invalid manifest kind '{kind}' (allowed: app, catalog)")

    version = str(data.get("version", "")).strip()
    if not SEMVER_RE.match(version):
        raise ValueError(f"Invalid SemVer version: '{version}'")

    channel = str(data.get("channel", "")).strip().lower()
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"Invalid channel '{channel}' (allowed: stable, beta)")

    min_current = str(data.get("min_current_version", "")).strip()
    if min_current and not SEMVER_RE.match(min_current):
        raise ValueError(f"Invalid min_current_version: '{min_current}'")

    rollback_to = str(data.get("rollback_to", "")).strip()
    if rollback_to and not SEMVER_RE.match(rollback_to):
        raise ValueError(f"Invalid rollback_to version: '{rollback_to}'")

    min_ram_gb = int(data.get("min_ram_gb", 8))
    if min_ram_gb < 1 or min_ram_gb > 512:
        raise ValueError("min_ram_gb out of allowed range (1..512)")

    required_disk_mb = int(data.get("required_disk_mb", 0))
    if required_disk_mb < 0:
        raise ValueError("required_disk_mb must be non-negative")

    raw_artifacts = data.get("artifacts", [])
    if not isinstance(raw_artifacts, list):
        raise ValueError("artifacts must be a list")

    artifacts: list[UpdateArtifact] = []
    for item in raw_artifacts:
        if not isinstance(item, dict):
            raise ValueError("Each artifact entry must be an object")
        name = str(item.get("name", "")).strip()
        sha = str(item.get("sha256", "")).strip().lower()
        size_bytes = int(item.get("size_bytes", -1))
        target = str(item.get("target", "")).strip()
        if not name or "/" in name or "\\" in name or ".." in name:
            raise ValueError(f"Invalid artifact name: '{name}'")
        if not SHA256_RE.match(sha):
            raise ValueError(f"Invalid artifact sha256 for '{name}'")
        if size_bytes < 0:
            raise ValueError(f"Invalid artifact size_bytes for '{name}'")
        if not _is_safe_rel_target(target):
            raise ValueError(f"Unsafe artifact target path: '{target}'")
        artifacts.append(
            UpdateArtifact(name=name, sha256=sha, size_bytes=size_bytes, target=target)
        )

    return UpdateManifest(
        schema_version=1,
        release_id=release_id,
        kind=kind,
        version=version,
        channel=channel,
        published_at=str(data.get("published_at", "")).strip(),
        notes_es=str(data.get("notes_es", "")).strip(),
        notes_en=str(data.get("notes_en", "")).strip(),
        arch=str(data.get("arch", "amd64")).strip().lower(),
        min_current_version=min_current,
        min_ram_gb=min_ram_gb,
        required_disk_mb=required_disk_mb,
        requires_os_reboot=bool(data.get("requires_os_reboot", False)),
        rollback_to=rollback_to,
        artifacts=tuple(artifacts),
        raw=dict(data),
    )


def canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    """Deterministic UTF-8 canonical JSON representation for signing and verifying."""
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def generate_ed25519_keypair() -> tuple[bytes, bytes]:
    """Generate an ephemeral Ed25519 (private_pem, public_pem) pair."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv_pem, pub_pem


def sign_manifest(manifest: dict[str, Any], private_key_pem: bytes) -> str:
    """Sign canonical manifest bytes with an Ed25519 private key and return base64 signature."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    validate_manifest(manifest)
    key = serialization.load_pem_private_key(private_key_pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Signing key must be Ed25519")
    sig = key.sign(canonical_manifest_bytes(manifest))
    return base64.b64encode(sig).decode("ascii")


def verify_manifest_signature(
    manifest: dict[str, Any],
    signature_b64: str,
    trusted_public_keys_pem: list[bytes],
) -> bool:
    """Verify Ed25519 signature against any trusted public key (supports key rotation)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not signature_b64 or not trusted_public_keys_pem:
        return False
    try:
        sig = base64.b64decode(signature_b64.strip(), validate=True)
        payload = canonical_manifest_bytes(manifest)
    except Exception:
        return False

    for pem in trusted_public_keys_pem:
        try:
            pub = serialization.load_pem_public_key(pem)
            if not isinstance(pub, Ed25519PublicKey):
                continue
            pub.verify(sig, payload)
            return True
        except (InvalidSignature, ValueError, TypeError):
            continue
    return False


def load_trusted_public_keys(path: Path | None) -> list[bytes]:
    """Load one or more PEM-encoded public keys from an external keyring file."""
    if path is None or not Path(path).is_file():
        return []
    raw = Path(path).read_bytes()
    return [m.group(0) for m in _PEM_PUB_RE.finditer(raw)]


def verify_artifact_sha256(file_path: Path, expected_sha256: str) -> bool:
    """Stream-verify file SHA-256 digest in constant-ish safe chunks."""
    exp = expected_sha256.strip().lower()
    if not SHA256_RE.match(exp) or not Path(file_path).is_file():
        return False
    h = hashlib.sha256()
    with Path(file_path).open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest() == exp
