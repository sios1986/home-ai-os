"""Signed updates, compatibility verification, pre-backup, migration, healthchecks, rollback, and maintenance API."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import run_migrations, utc_now_iso
from app.security.auth import AuthenticatedUser, require_roles
from security.backup import backup_sqlite_consistent, create_encrypted_backup
from updates.catalog_updater import apply_catalog_update, get_catalog_status, rollback_catalog
from updates.checker import check_compatibility, is_within_maintenance_window
from updates.manifest import (
    canonical_manifest_bytes,
    load_trusted_public_keys,
    validate_manifest,
    verify_manifest_signature,
)

router = APIRouter(prefix="/updates", tags=["updates"])

_HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class MaintenanceConfigRequest(BaseModel):
    enabled: bool = True
    channel: str = Field(default="stable", pattern="^(stable|beta)$")
    window_start: str = Field(default="02:00")
    window_end: str = Field(default="04:00")
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    auto_check: bool = True
    auto_apply_catalogs: bool = False
    auto_apply_apps: bool = False


class VerifyUpdateRequest(BaseModel):
    manifest: dict[str, Any]
    signature_b64: str = Field(min_length=1)
    public_key_pem: str | None = None


class ApplyUpdateRequest(BaseModel):
    manifest: dict[str, Any]
    signature_b64: str = Field(min_length=1)
    backup_passphrase: str | None = Field(default=None, min_length=8, max_length=256)
    dry_run: bool = True


class CatalogApplyRequest(BaseModel):
    manifest: dict[str, Any]
    signature_b64: str = Field(min_length=1)
    catalog_kind: str = Field(pattern="^(intelligence|integrations)$")
    payload: dict[str, Any]


def _host_ram_bytes(request: Request) -> int:
    override = getattr(request.app.state, "update_host_ram_bytes", None)
    if override is not None:
        return int(override)
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):
        return 8 * 1024**3


def _host_free_disk_override(request: Request) -> int | None:
    override = getattr(request.app.state, "update_free_disk_bytes", None)
    return int(override) if override is not None else None


def _trusted_keys(request: Request) -> list[bytes]:
    injected = getattr(request.app.state, "update_trusted_public_keys", None)
    if injected is not None:
        return list(injected)
    return load_trusted_public_keys(request.app.state.settings.update_public_keys_file)


def _load_maintenance_row(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM maintenance_config WHERE id = 1").fetchone()
    if row is None:
        return {
            "enabled": True,
            "channel": "stable",
            "window_start": "02:00",
            "window_end": "04:00",
            "timezone": "UTC",
            "auto_check": True,
            "auto_apply_catalogs": False,
            "auto_apply_apps": False,
            "updated_at": "",
        }
    return {
        "enabled": bool(row["enabled"]),
        "channel": row["channel"],
        "window_start": row["window_start"],
        "window_end": row["window_end"],
        "timezone": row["timezone"],
        "auto_check": bool(row["auto_check"]),
        "auto_apply_catalogs": bool(row["auto_apply_catalogs"]),
        "auto_apply_apps": bool(row["auto_apply_apps"]),
        "updated_at": row["updated_at"],
    }


def _restore_sqlite_snapshot(snapshot_db: Path, live_db: Path) -> None:
    backup_sqlite_consistent(snapshot_db, live_db)


def _run_healthcheck(request: Request) -> tuple[bool, str]:
    checker = getattr(request.app.state, "update_healthcheck", None)
    if callable(checker):
        res = checker(request.app)
        if isinstance(res, tuple):
            return bool(res[0]), str(res[1])
        return bool(res), "ok" if res else "healthcheck_failed"
    with request.app.state.db.session() as conn:
        val = conn.execute("SELECT 1 AS ok").fetchone()
    return (bool(val and val["ok"] == 1), "sqlite_ok")


def _safe_snapshot_dir(backups_dir: Path, raw_dir: str) -> Path:
    root = (backups_dir / "update-snapshots").resolve()
    cand = Path(raw_dir).resolve()
    if not cand.is_dir() or not cand.is_relative_to(root):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot directory not found")
    return cand


@router.get("/status")
def updates_status(
    request: Request,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    with request.app.state.db.session() as conn:
        maint = _load_maintenance_row(conn)
        last = conn.execute(
            "SELECT * FROM update_history ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    in_window = False
    try:
        in_window = maint["enabled"] and is_within_maintenance_window(
            datetime.now(timezone.utc),
            window_start=maint["window_start"],
            window_end=maint["window_end"],
            tz_name=maint["timezone"],
        )
    except Exception:
        in_window = False

    return {
        "current_version": cfg.app_version,
        "update_mode": cfg.update_mode,
        "trusted_keys_configured": len(_trusted_keys(request)) > 0,
        "maintenance": maint,
        "within_maintenance_window": in_window,
        "catalogs": get_catalog_status(cfg.updates_dir),
        "last_update": dict(last) if last else None,
        "os_recovery_doc": "updates/OS_RECOVERY.md",
    }


@router.get("/history")
def updates_history(
    request: Request,
    limit: int = 50,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> list[dict[str, Any]]:
    capped = max(1, min(limit, 200))
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            "SELECT * FROM update_history ORDER BY created_at DESC LIMIT ?",
            (capped,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json", "{}") or "{}")
        out.append(item)
    return out


@router.get("/maintenance")
def get_maintenance(
    request: Request,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    with request.app.state.db.session() as conn:
        return _load_maintenance_row(conn)


@router.put("/maintenance")
def put_maintenance(
    payload: MaintenanceConfigRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, Any]:
    if not _HHMM_RE.match(payload.window_start) or not _HHMM_RE.match(payload.window_end):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="window_start and window_end must use HH:MM format",
        )
    try:
        ZoneInfo(payload.timezone)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid timezone: {payload.timezone}",
        ) from exc

    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO maintenance_config (
                id, enabled, channel, window_start, window_end, timezone,
                auto_check, auto_apply_catalogs, auto_apply_apps, updated_by, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                enabled = excluded.enabled,
                channel = excluded.channel,
                window_start = excluded.window_start,
                window_end = excluded.window_end,
                timezone = excluded.timezone,
                auto_check = excluded.auto_check,
                auto_apply_catalogs = excluded.auto_apply_catalogs,
                auto_apply_apps = excluded.auto_apply_apps,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (
                int(payload.enabled),
                payload.channel,
                payload.window_start,
                payload.window_end,
                payload.timezone,
                int(payload.auto_check),
                int(payload.auto_apply_catalogs),
                int(payload.auto_apply_apps),
                admin.id,
                now,
            ),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="updates.maintenance.put",
            target=payload.channel,
            result="ok",
            details={
                "window": f"{payload.window_start}-{payload.window_end}",
                "timezone": payload.timezone,
                "auto_apply_apps": payload.auto_apply_apps,
                "auto_apply_catalogs": payload.auto_apply_catalogs,
            },
        )
        return _load_maintenance_row(conn)


@router.post("/verify")
def verify_update(
    payload: VerifyUpdateRequest,
    request: Request,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    try:
        manifest = validate_manifest(payload.manifest)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    trusted_keys = _trusted_keys(request)
    trusted_sig = verify_manifest_signature(payload.manifest, payload.signature_b64, trusted_keys)
    provided_sig_valid = False
    if payload.public_key_pem:
        provided_sig_valid = verify_manifest_signature(
            payload.manifest,
            payload.signature_b64,
            [payload.public_key_pem.encode("utf-8")],
        )

    with request.app.state.db.session() as conn:
        maint = _load_maintenance_row(conn)

    compat = check_compatibility(
        manifest,
        current_version=cfg.app_version,
        allowed_channel=maint["channel"],
        free_disk_bytes=_host_free_disk_override(request),
        total_ram_bytes=_host_ram_bytes(request),
        disk_probe_path=cfg.updates_dir if cfg.updates_dir.exists() else cfg.data_dir,
    )
    return {
        "release_id": manifest.release_id,
        "kind": manifest.kind,
        "version": manifest.version,
        "channel": manifest.channel,
        "notes_es": manifest.notes_es,
        "notes_en": manifest.notes_en,
        "signature_trusted": trusted_sig,
        "signature_valid_with_provided_key": provided_sig_valid,
        "compatibility": compat,
    }


@router.post("/apply")
def apply_update(
    payload: ApplyUpdateRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> Any:
    cfg = request.app.state.settings
    try:
        manifest = validate_manifest(payload.manifest)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    with request.app.state.db.session() as conn:
        maint = _load_maintenance_row(conn)

    compat = check_compatibility(
        manifest,
        current_version=cfg.app_version,
        allowed_channel=maint["channel"],
        free_disk_bytes=_host_free_disk_override(request),
        total_ram_bytes=_host_ram_bytes(request),
        disk_probe_path=cfg.updates_dir if cfg.updates_dir.exists() else cfg.data_dir,
    )

    trusted_keys = _trusted_keys(request)
    sig_ok = verify_manifest_signature(payload.manifest, payload.signature_b64, trusted_keys)

    if payload.dry_run:
        return {
            "dry_run": True,
            "release_id": manifest.release_id,
            "version": manifest.version,
            "channel": manifest.channel,
            "signature_trusted": sig_ok,
            "trusted_keys_configured": len(trusted_keys) > 0,
            "compatibility": compat,
        }

    # Fail closed on missing keyring or invalid signature
    if not trusted_keys:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.apply",
                target=manifest.release_id,
                result="denied",
                details={"reason": "no_trusted_public_keys"},
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No trusted update public keys configured",
        )

    if not sig_ok:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.apply",
                target=manifest.release_id,
                result="denied",
                details={"reason": "invalid_signature"},
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Ed25519 manifest signature",
        )

    if not compat["compatible"]:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.apply",
                target=manifest.release_id,
                result="denied",
                details={"reasons": compat["reasons"]},
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Update compatibility check failed", "reasons": compat["reasons"]},
        )

    update_id = f"upd-{uuid.uuid4().hex[:12]}"
    started_at = utc_now_iso()
    snap_dir = cfg.backups_dir / "update-snapshots" / update_id
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_db = snap_dir / "homeai.db"
    backup_sqlite_consistent(cfg.resolved_db_path, snap_db)
    os.chmod(snap_db, 0o600)

    backup_file_name = ""
    if payload.backup_passphrase:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_file = cfg.backups_dir / f"homeai-preupdate-{manifest.version}-{ts}.haosbackup"
        create_encrypted_backup(
            output_file=out_file,
            passphrase=payload.backup_passphrase,
            sqlite_db=cfg.resolved_db_path,
            app_version=cfg.app_version,
        )
        backup_file_name = out_file.name

    state_meta = {
        "update_id": update_id,
        "from_version": cfg.app_version,
        "to_version": manifest.version,
        "release_id": manifest.release_id,
        "channel": manifest.channel,
        "created_at": started_at,
    }
    state_file = snap_dir / "state.json"
    state_file.write_text(json.dumps(state_meta, indent=2), encoding="utf-8")
    os.chmod(state_file, 0o600)

    # Apply migration step and optional runtime hook
    newly_applied: list[str] = []
    with request.app.state.db.session() as conn:
        newly_applied = run_migrations(conn)

    apply_hook = getattr(request.app.state, "update_apply_hook", None)
    if callable(apply_hook):
        apply_hook(request.app, manifest)

    healthy, hc_detail = _run_healthcheck(request)
    finished_at = utc_now_iso()

    if not healthy:
        # Automatic rollback of SQLite state to consistent pre-update snapshot
        _restore_sqlite_snapshot(snap_db, cfg.resolved_db_path)
        details = {
            "healthcheck": hc_detail,
            "migrations_applied": newly_applied,
            "auto_rollback": True,
        }
        with request.app.state.db.session() as conn:
            conn.execute(
                """
                INSERT INTO update_history (
                    update_id, kind, release_id, from_version, to_version, channel,
                    status, snapshot_dir, backup_file, details_json, actor_user_id, created_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'rolled_back', ?, ?, ?, ?, ?, ?)
                """,
                (
                    update_id,
                    manifest.kind,
                    manifest.release_id,
                    cfg.app_version,
                    manifest.version,
                    manifest.channel,
                    str(snap_dir),
                    backup_file_name,
                    json.dumps(details),
                    admin.id,
                    started_at,
                    finished_at,
                ),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.apply",
                target=manifest.release_id,
                result="rolled_back",
                details=details,
            )
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "detail": "Post-update healthcheck failed; automatic rollback completed",
                "update_id": update_id,
                "status": "rolled_back",
                "healthcheck": hc_detail,
            },
        )

    details = {
        "healthcheck": hc_detail,
        "migrations_applied": newly_applied,
        "mode": cfg.update_mode,
        "requires_os_reboot": manifest.requires_os_reboot,
    }
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO update_history (
                update_id, kind, release_id, from_version, to_version, channel,
                status, snapshot_dir, backup_file, details_json, actor_user_id, created_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'applied', ?, ?, ?, ?, ?, ?)
            """,
            (
                update_id,
                manifest.kind,
                manifest.release_id,
                cfg.app_version,
                manifest.version,
                manifest.channel,
                str(snap_dir),
                backup_file_name,
                json.dumps(details),
                admin.id,
                started_at,
                finished_at,
            ),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="updates.apply",
            target=manifest.release_id,
            result="ok",
            details=details,
        )

    return {
        "update_id": update_id,
        "status": "applied",
        "release_id": manifest.release_id,
        "from_version": cfg.app_version,
        "to_version": manifest.version,
        "backup_file": backup_file_name or None,
        "snapshot_available": True,
        "details": details,
    }


@router.post("/catalog/apply")
def apply_signed_catalog(
    payload: CatalogApplyRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    try:
        manifest = validate_manifest(payload.manifest)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if manifest.kind != "catalog":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Manifest kind must be 'catalog'",
        )

    trusted_keys = _trusted_keys(request)
    if not trusted_keys or not verify_manifest_signature(
        payload.manifest, payload.signature_b64, trusted_keys
    ):
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.catalog.apply",
                target=payload.catalog_kind,
                result="denied",
                details={"reason": "invalid_or_untrusted_signature"},
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or untrusted Ed25519 manifest signature",
        )

    expected_target = f"{payload.catalog_kind}.catalog.json"
    matching = [a for a in manifest.artifacts if a.target == expected_target]
    payload_sha = hashlib.sha256(canonical_manifest_bytes(payload.payload)).hexdigest()
    if not matching or matching[0].sha256 != payload_sha:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.catalog.apply",
                target=payload.catalog_kind,
                result="denied",
                details={"reason": "catalog_payload_sha256_mismatch"},
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Catalog payload SHA-256 does not match signed manifest artifact",
        )

    try:
        result = apply_catalog_update(cfg.updates_dir, payload.catalog_kind, payload.payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    update_id = f"cat-{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    details = {"catalog_kind": payload.catalog_kind, "sha256": result["sha256"]}
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO update_history (
                update_id, kind, release_id, from_version, to_version, channel,
                status, snapshot_dir, backup_file, details_json, actor_user_id, created_at, finished_at
            ) VALUES (?, 'catalog', ?, ?, ?, ?, 'applied', '', '', ?, ?, ?, ?)
            """,
            (
                update_id,
                manifest.release_id,
                cfg.app_version,
                manifest.version,
                manifest.channel,
                json.dumps(details),
                admin.id,
                now,
                now,
            ),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="updates.catalog.apply",
            target=payload.catalog_kind,
            result="ok",
            details=details,
        )

    return {"update_id": update_id, "status": "applied", **result}


@router.post("/{update_id}/rollback")
def rollback_update(
    update_id: str,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    with request.app.state.db.session() as conn:
        row = conn.execute(
            "SELECT * FROM update_history WHERE update_id = ?", (update_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Update record not found")

    details = json.loads(row["details_json"] or "{}")
    if row["kind"] == "catalog":
        cat_kind = str(details.get("catalog_kind", ""))
        try:
            rb_res = rollback_catalog(cfg.updates_dir, cat_kind)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        with request.app.state.db.session() as conn:
            conn.execute(
                "UPDATE update_history SET status = 'rolled_back', finished_at = ? WHERE update_id = ?",
                (utc_now_iso(), update_id),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="updates.rollback",
                target=update_id,
                result="ok",
                details=rb_res,
            )
        return {"update_id": update_id, "status": "rolled_back", **rb_res}

    snap_dir = _safe_snapshot_dir(cfg.backups_dir, str(row["snapshot_dir"]))
    snap_db = snap_dir / "homeai.db"
    if not snap_db.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot database missing")

    _restore_sqlite_snapshot(snap_db, cfg.resolved_db_path)
    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO update_history (
                update_id, kind, release_id, from_version, to_version, channel,
                status, snapshot_dir, backup_file, details_json, actor_user_id, created_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'rolled_back', ?, ?, ?, ?, ?, ?)
            ON CONFLICT(update_id) DO UPDATE SET status = 'rolled_back', finished_at = excluded.finished_at
            """,
            (
                update_id,
                row["kind"],
                row["release_id"],
                row["from_version"],
                row["to_version"],
                row["channel"],
                row["snapshot_dir"],
                row["backup_file"],
                json.dumps({**details, "manual_rollback": True}),
                admin.id,
                row["created_at"],
                now,
            ),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="updates.rollback",
            target=update_id,
            result="ok",
            details={"restored_from": row["from_version"]},
        )

    return {
        "update_id": update_id,
        "status": "rolled_back",
        "restored_from_version": row["from_version"],
    }
