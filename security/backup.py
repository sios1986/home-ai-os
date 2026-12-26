"""Consistent SQLite backups and portable PBKDF2+Fernet encrypted archives with SHA-256 checks."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

_MAGIC = b"HAOSBAK1"
_SALT_LEN = 16
_KDF_ITERS = 390_000


def _derive_fernet(passphrase: str, salt: bytes) -> Fernet:
    if not passphrase or len(passphrase) < 8:
        raise ValueError("Backup passphrase must be at least 8 characters")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_KDF_ITERS,
    )
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def backup_sqlite_consistent(src_db: Path, dst_db: Path) -> None:
    """Create a transactionally consistent snapshot safe under SQLite WAL mode."""
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(src_db), timeout=10.0)
    dst = sqlite3.connect(str(dst_db), timeout=10.0)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()


def create_encrypted_backup(
    *,
    output_file: Path,
    passphrase: str,
    sqlite_db: Path | None = None,
    extra_dirs: dict[str, Path] | None = None,
    app_version: str = "0.7.0",
) -> dict[str, Any]:
    """Bundle consistent SQLite snapshot + optional config dirs into an encrypted .haosbackup archive."""
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    file_hashes: dict[str, str] = {}
    buf = io.BytesIO()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            if sqlite_db and sqlite_db.is_file():
                snap = tmp_path / "homeai.db"
                backup_sqlite_consistent(sqlite_db, snap)
                raw = snap.read_bytes()
                arcname = "core/homeai.db"
                file_hashes[arcname] = _sha256_bytes(raw)
                info = tarfile.TarInfo(name=arcname)
                info.size = len(raw)
                tar.addfile(info, io.BytesIO(raw))

            for label, dir_path in (extra_dirs or {}).items():
                root = Path(dir_path)
                if not root.is_dir():
                    continue
                for fpath in sorted(root.rglob("*")):
                    if not fpath.is_file():
                        continue
                    rel = fpath.relative_to(root).as_posix()
                    arcname = f"{label}/{rel}"
                    raw = fpath.read_bytes()
                    file_hashes[arcname] = _sha256_bytes(raw)
                    info = tarfile.TarInfo(name=arcname)
                    info.size = len(raw)
                    tar.addfile(info, io.BytesIO(raw))

            manifest = {
                "schema_version": 1,
                "app_version": app_version,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "files": file_hashes,
            }
            m_bytes = json.dumps(manifest, indent=2).encode("utf-8")
            m_info = tarfile.TarInfo(name="manifest.json")
            m_info.size = len(m_bytes)
            tar.addfile(m_info, io.BytesIO(m_bytes))

    salt = os.urandom(_SALT_LEN)
    fernet = _derive_fernet(passphrase, salt)
    encrypted = _MAGIC + salt + fernet.encrypt(buf.getvalue())

    fd = os.open(str(output_file), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, encrypted)
    finally:
        os.close(fd)

    return {
        "backup_file": str(output_file),
        "size_bytes": len(encrypted),
        "sha256": _sha256_bytes(encrypted),
        "file_count": len(file_hashes),
        "created_at": manifest["created_at"],
    }


def _safe_extract_path(target_root: Path, member_name: str) -> Path:
    if not member_name or member_name.startswith("/") or "\x00" in member_name:
        raise PermissionError(f"Unsafe archive member path: {member_name}")
    root_resolved = target_root.resolve()
    dest = (root_resolved / member_name).resolve()
    if not dest.is_relative_to(root_resolved):
        raise PermissionError(f"Archive path traversal blocked: {member_name}")
    return dest


def restore_encrypted_backup(
    *,
    backup_file: Path,
    target_dir: Path,
    passphrase: str,
) -> dict[str, Any]:
    """Decrypt, verify every SHA-256 checksum, guard against traversal, and restore."""
    blob = Path(backup_file).read_bytes()
    if len(blob) < len(_MAGIC) + _SALT_LEN or not blob.startswith(_MAGIC):
        raise ValueError("Invalid backup archive format")

    salt = blob[len(_MAGIC) : len(_MAGIC) + _SALT_LEN]
    token = blob[len(_MAGIC) + _SALT_LEN :]
    fernet = _derive_fernet(passphrase, salt)
    try:
        archive_bytes = fernet.decrypt(token)
    except InvalidToken as exc:
        raise PermissionError("Invalid backup passphrase or corrupted archive") from exc

    target_root = Path(target_dir)
    target_root.mkdir(parents=True, exist_ok=True)
    extracted: dict[str, bytes] = {}

    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            _safe_extract_path(target_root, member.name)
            fh = tar.extractfile(member)
            if fh is None:
                continue
            extracted[member.name] = fh.read()

    if "manifest.json" not in extracted:
        raise ValueError("Backup archive missing manifest.json")
    manifest = json.loads(extracted.pop("manifest.json").decode("utf-8"))
    expected_hashes: dict[str, str] = dict(manifest.get("files", {}))

    for arcname, expected_sha in expected_hashes.items():
        if arcname not in extracted:
            raise ValueError(f"Backup archive missing expected file: {arcname}")
        actual_sha = _sha256_bytes(extracted[arcname])
        if actual_sha != expected_sha:
            raise ValueError(f"SHA-256 mismatch for {arcname}")

    for arcname, content in extracted.items():
        dest = _safe_extract_path(target_root, arcname)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)

    return {
        "restored_to": str(target_root),
        "file_count": len(extracted),
        "manifest_version": manifest.get("app_version"),
        "verified": True,
    }
