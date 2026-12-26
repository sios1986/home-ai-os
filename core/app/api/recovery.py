"""Security posture, per-installation identity, encrypted backup/restore, and factory-reset API."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.security.auth import AuthenticatedUser, require_roles
from security.audit_repo import run_audit
from security.backup import create_encrypted_backup, restore_encrypted_backup
from security.identity import ensure_instance_identity

router = APIRouter(prefix="/recovery", tags=["recovery"])

_SAFE_BACKUP_NAME = re.compile(r"^[a-zA-Z0-9._-]+\.haosbackup$")


class BackupRequest(BaseModel):
    passphrase: str = Field(min_length=8, max_length=256)
    label: str = Field(default="manual", min_length=1, max_length=40)


class RestoreRequest(BaseModel):
    backup_name: str = Field(min_length=5, max_length=128)
    passphrase: str = Field(min_length=8, max_length=256)
    target_subdir: str = Field(default="restored", min_length=1, max_length=64)


class FactoryResetRequest(BaseModel):
    confirm: str
    backup_passphrase: str = Field(min_length=8, max_length=256)
    dry_run: bool = True


def _validate_backup_name(name: str) -> str:
    if not _SAFE_BACKUP_NAME.match(name) or ".." in name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid backup filename")
    return name


@router.get("/identity")
def get_identity(
    request: Request,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, Any]:
    return ensure_instance_identity(request.app.state.settings.data_dir / "instance.json")


@router.get("/security-check")
def security_check(
    request: Request,
    _actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        row = conn.execute("SELECT value_json FROM settings WHERE key = 'ai_allow_cloud_data'").fetchone()
        cloud_allowed = bool(json.loads(row["value_json"])) if row else False
        secrets_count = int(conn.execute("SELECT COUNT(*) AS c FROM secrets").fetchone()["c"])
    repo_report = run_audit()
    return {
        "instance_identity_present": (request.app.state.settings.data_dir / "instance.json").is_file(),
        "secret_key_present": request.app.state.settings.resolved_secret_key_file.is_file(),
        "encrypted_secrets_count": secrets_count,
        "cloud_data_allowed": cloud_allowed,
        "repo_hygiene_ok": repo_report["ok"],
        "repo_findings": repo_report["findings"],
    }


@router.get("/backups")
def list_backups(
    request: Request,
    _admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> list[dict[str, object]]:
    bdir: Path = request.app.state.settings.backups_dir
    if not bdir.is_dir():
        return []
    out: list[dict[str, object]] = []
    for p in sorted(bdir.glob("*.haosbackup"), reverse=True):
        stat = p.stat()
        out.append({"name": p.name, "size_bytes": stat.st_size})
    return out


@router.post("/backup", status_code=status.HTTP_201_CREATED)
def run_backup(
    payload: BackupRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "", payload.label) or "manual"
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_file = cfg.backups_dir / f"homeai-{safe_label}-{ts}.haosbackup"
    meta = create_encrypted_backup(
        output_file=out_file,
        passphrase=payload.passphrase,
        sqlite_db=cfg.resolved_db_path,
        app_version=cfg.app_version,
    )
    meta["name"] = out_file.name
    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="recovery.backup",
            target=out_file.name,
            result="ok",
            details={"sha256": meta["sha256"], "file_count": meta["file_count"]},
        )
    return meta


@router.post("/restore")
def run_restore(
    payload: RestoreRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    name = _validate_backup_name(payload.backup_name)
    archive = (cfg.backups_dir / name).resolve()
    if not archive.is_file() or not archive.is_relative_to(cfg.backups_dir.resolve()):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup file not found")

    sub = re.sub(r"[^a-zA-Z0-9_-]", "", payload.target_subdir) or "restored"
    target = cfg.backups_dir / "restore-staging" / sub
    try:
        res = restore_encrypted_backup(
            backup_file=archive,
            target_dir=target,
            passphrase=payload.passphrase,
        )
    except (PermissionError, ValueError) as exc:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="recovery.restore",
                target=name,
                result="denied",
                details={"reason": str(exc)},
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="recovery.restore",
            target=name,
            result="ok",
        )
    return res


@router.post("/factory-reset")
def factory_reset(
    payload: FactoryResetRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    if payload.confirm != "RESET":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirm='RESET' is required",
        )
    cfg = request.app.state.settings
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    pre_backup = create_encrypted_backup(
        output_file=cfg.backups_dir / f"pre-reset-{ts}.haosbackup",
        passphrase=payload.backup_passphrase,
        sqlite_db=cfg.resolved_db_path,
        app_version=cfg.app_version,
    )
    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="recovery.factory_reset",
            target="system",
            result="dry_run" if payload.dry_run else "scheduled",
            details={"pre_backup_sha256": pre_backup["sha256"]},
        )
    return {
        "status": "dry_run" if payload.dry_run else "scheduled",
        "pre_backup": pre_backup,
        "message": "Pre-reset encrypted backup created safely; no live data wiped in dry_run mode.",
    }
