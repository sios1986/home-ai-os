"""Independent atomic updater for declarative catalogs (models & integrations)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

ALLOWED_CATALOG_KINDS = frozenset({"intelligence", "integrations"})


def _catalog_paths(updates_dir: Path, kind: str) -> tuple[Path, Path]:
    if kind not in ALLOWED_CATALOG_KINDS:
        raise ValueError(f"Unsupported catalog kind '{kind}' (allowed: intelligence, integrations)")
    cat_dir = Path(updates_dir) / "catalogs"
    return cat_dir / f"{kind}.catalog.json", cat_dir / f"{kind}.prev.json"


def _validate_catalog_payload(kind: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise ValueError("Catalog payload must be a JSON object")
    if payload.get("schema_version") != 1:
        raise ValueError("Catalog schema_version must be 1")

    if kind == "intelligence":
        models = payload.get("models")
        if not isinstance(models, list) or not models:
            raise ValueError("Intelligence catalog must contain a non-empty 'models' list")
        for m in models:
            if not isinstance(m, dict) or not m.get("id") or not m.get("ollama_tag"):
                raise ValueError("Each model entry requires 'id' and 'ollama_tag'")
    elif kind == "integrations":
        items = payload.get("integrations")
        if not isinstance(items, list) or not items:
            raise ValueError("Integrations catalog must contain a non-empty 'integrations' list")
        for it in items:
            if not isinstance(it, dict) or not it.get("id") or not it.get("display_name"):
                raise ValueError("Each integration entry requires 'id' and 'display_name'")


def _atomic_write_json(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".cat-", suffix=".tmp", dir=str(target.parent))
    try:
        os.write(fd, data)
        os.fsync(fd)
        os.close(fd)
        fd = -1
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        if fd >= 0:
            os.close(fd)
        Path(tmp_name).unlink(missing_ok=True)
        raise


def apply_catalog_update(updates_dir: Path, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Atomically install a validated catalog bundle keeping the previous copy for rollback."""
    active_path, prev_path = _catalog_paths(updates_dir, kind)
    _validate_catalog_payload(kind, payload)
    encoded = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")

    had_previous = active_path.is_file()
    if had_previous:
        prev_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(active_path, prev_path)

    _atomic_write_json(active_path, encoded)
    return {
        "kind": kind,
        "path": str(active_path),
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "rollback_available": had_previous,
        "updated_at": payload.get("updated_at", ""),
    }


def rollback_catalog(updates_dir: Path, kind: str) -> dict[str, Any]:
    """Atomically restore the previous catalog file for the given kind."""
    active_path, prev_path = _catalog_paths(updates_dir, kind)
    if not prev_path.is_file():
        raise FileNotFoundError(f"No previous catalog backup available for '{kind}'")
    raw = prev_path.read_bytes()
    _atomic_write_json(active_path, raw)
    return {
        "kind": kind,
        "path": str(active_path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "rolled_back": True,
    }


def get_catalog_status(updates_dir: Path) -> dict[str, dict[str, Any]]:
    status: dict[str, dict[str, Any]] = {}
    for kind in sorted(ALLOWED_CATALOG_KINDS):
        active_path, prev_path = _catalog_paths(updates_dir, kind)
        if active_path.is_file():
            raw = active_path.read_bytes()
            try:
                parsed = json.loads(raw.decode("utf-8"))
                updated_at = parsed.get("updated_at", "")
            except Exception:
                updated_at = ""
            status[kind] = {
                "override_active": True,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "updated_at": updated_at,
                "rollback_available": prev_path.is_file(),
            }
        else:
            status[kind] = {
                "override_active": False,
                "sha256": "",
                "updated_at": "",
                "rollback_available": prev_path.is_file(),
            }
    return status
