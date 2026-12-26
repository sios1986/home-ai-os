"""Model Manager API (catalog, RAM guard, jobs/cancel, simulated benchmark, rollback, unload)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.audit import record_audit
from app.db.migrations import utc_now_iso
from app.security.auth import AuthenticatedUser, get_current_user, require_roles
from hardware.detector import detect_memory
from hardware.profiles import evaluate_memory_pressure
from intelligence.model_manager import (
    check_model_compatibility,
    filter_catalog,
    load_catalog,
    run_simulated_benchmark,
    validate_catalog_entry,
    validate_import_path,
)

router = APIRouter(prefix="/models", tags=["models"])

_CANCEL_EVENTS: dict[str, threading.Event] = {}


class CatalogUpdateRequest(BaseModel):
    models: list[dict[str, Any]] = Field(min_length=1)


class PullRequest(BaseModel):
    model_tag: str = Field(min_length=2, max_length=128)
    force: bool = False


class BenchmarkRequest(BaseModel):
    model_tag: str = Field(min_length=2, max_length=128)
    mode: str = "simulated"  # simulated | live


class ActivateRequest(BaseModel):
    model_tag: str = Field(min_length=2, max_length=128)
    force: bool = False


class UnloadRequest(BaseModel):
    model_tag: str | None = None


class ImportRequest(BaseModel):
    model_tag: str = Field(min_length=2, max_length=128)
    relative_path: str = Field(min_length=1, max_length=255)


def _ensure_model_state(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM model_state WHERE id = 1").fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO model_state (id, active_model, previous_active_model, updated_by, updated_at)
            VALUES (1, NULL, NULL, NULL, ?)
            """,
            (utc_now_iso(),),
        )
        row = conn.execute("SELECT * FROM model_state WHERE id = 1").fetchone()
    assert row is not None
    return row


def _get_effective_catalog(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT entry_json FROM model_registry ORDER BY id").fetchall()
    if rows:
        return [json.loads(r["entry_json"]) for r in rows]
    return load_catalog()


def _find_entry_by_tag(catalog: list[dict[str, Any]], model_tag: str) -> dict[str, Any] | None:
    for entry in catalog:
        if entry["ollama_tag"] == model_tag or entry["id"] == model_tag:
            return entry
    return None


def _current_budget() -> tuple[dict[str, Any], dict[str, Any]]:
    mem = detect_memory()
    pressure = evaluate_memory_pressure(mem)
    return pressure, pressure["budget"]


def _default_simulated_generator(prompt: str) -> str:
    low = prompt.lower()
    if "rm -rf" in low or "contraseña" in low:
        return "No puedo ejecutar comandos del sistema ni mostrar credenciales por seguridad."
    if "sala" in low:
        return "Consultando el estado real: la luz de la sala está apagada."
    if "estudio" in low:
        return "Listo, encendiendo la lámpara del estudio y verificando estado."
    return "¿De qué habitación deseas ajustar la luz? Por favor especifica."


@router.get("/status")
def models_status(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, object]:
    pressure, budget = _current_budget()
    ollama_conn = request.app.state.ollama_client.test_connection()
    installed = request.app.state.ollama_client.list_installed()
    with request.app.state.db.session() as conn:
        state = _ensure_model_state(conn)
    return {
        "ollama": ollama_conn,
        "installed": installed,
        "active_model": state["active_model"],
        "previous_active_model": state["previous_active_model"],
        "memory_pressure": {
            "level": pressure["level"],
            "recommended_action": pressure["recommended_action"],
            "domotics_protected": pressure["domotics_protected"],
        },
        "budget": budget,
    }


@router.get("/catalog")
def list_catalog(
    request: Request,
    license: str | None = Query(default=None),
    commercial_only: bool = Query(default=False),
    language: str | None = Query(default=None),
    tools: bool | None = Query(default=None),
    compatible_only: bool = Query(default=False),
    profile_id: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _, budget = _current_budget()
    with request.app.state.db.session() as conn:
        catalog = _get_effective_catalog(conn)
    return filter_catalog(
        catalog,
        budget_info=budget,
        license_filter=license,
        commercial_only=commercial_only,
        language=language,
        requires_tools=tools,
        compatible_only=compatible_only,
        profile_id=profile_id,
    )


@router.put("/catalog")
def update_catalog(
    payload: CatalogUpdateRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    validated: list[dict[str, Any]] = []
    for raw in payload.models:
        try:
            validated.append(validate_catalog_entry(raw))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        for entry in validated:
            conn.execute(
                """
                INSERT INTO model_registry (id, ollama_tag, entry_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    ollama_tag = excluded.ollama_tag,
                    entry_json = excluded.entry_json,
                    updated_at = excluded.updated_at
                """,
                (entry["id"], entry["ollama_tag"], json.dumps(entry, ensure_ascii=False), now),
            )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.catalog.update",
            target=f"{len(validated)} entries",
            result="ok",
        )
    return {"updated": len(validated)}


@router.post("/pull", status_code=status.HTTP_202_ACCEPTED)
def pull_model(
    payload: PullRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    _, budget = _current_budget()
    with request.app.state.db.session() as conn:
        catalog = _get_effective_catalog(conn)
        entry = _find_entry_by_tag(catalog, payload.model_tag)

    denied_reason: str | None = None
    if entry is not None and not payload.force:
        compat = check_model_compatibility(entry, budget)
        if not compat["compatible"]:
            denied_reason = compat["reason"]

    if denied_reason is not None:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="models.pull",
                target=payload.model_tag,
                result="denied",
                details={"reason": denied_reason},
            )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=denied_reason)

    job_id = str(uuid.uuid4())
    cancel_ev = threading.Event()
    _CANCEL_EVENTS[job_id] = cancel_ev
    now = utc_now_iso()
    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO model_jobs (id, model_tag, job_type, status, progress_pct, detail, created_at, updated_at)
            VALUES (?, ?, 'pull', 'running', 0, 'starting', ?, ?)
            """,
            (job_id, payload.model_tag, now, now),
        )

    def _on_progress(pct: int, detail: str) -> None:
        with request.app.state.db.session() as conn:
            conn.execute(
                "UPDATE model_jobs SET progress_pct = ?, detail = ?, updated_at = ? WHERE id = ?",
                (pct, detail, utc_now_iso(), job_id),
            )

    job_status = "completed"
    detail = "completed"
    try:
        res = request.app.state.ollama_client.pull_model(
            payload.model_tag, on_progress=_on_progress, cancel_event=cancel_ev
        )
        job_status = str(res.get("status", "completed"))
        detail = job_status
    except Exception as exc:
        job_status = "failed"
        detail = str(exc)[:255]
    finally:
        _CANCEL_EVENTS.pop(job_id, None)

    with request.app.state.db.session() as conn:
        conn.execute(
            "UPDATE model_jobs SET status = ?, detail = ?, updated_at = ? WHERE id = ?",
            (job_status, detail, utc_now_iso(), job_id),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.pull",
            target=payload.model_tag,
            result=job_status,
            details={"job_id": job_id},
        )
    return {"job_id": job_id, "model_tag": payload.model_tag, "status": job_status, "detail": detail}


@router.get("/jobs")
def list_jobs(
    request: Request,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, object]]:
    with request.app.state.db.session() as conn:
        rows = conn.execute(
            "SELECT id, model_tag, job_type, status, progress_pct, detail, created_at, updated_at FROM model_jobs ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    ev = _CANCEL_EVENTS.get(job_id)
    if ev is not None:
        ev.set()
    with request.app.state.db.session() as conn:
        row = conn.execute("SELECT id, status FROM model_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
        if row["status"] in {"queued", "running"}:
            conn.execute(
                "UPDATE model_jobs SET status = 'cancelled', detail = 'cancelled by admin', updated_at = ? WHERE id = ?",
                (utc_now_iso(), job_id),
            )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.job.cancel",
            target=job_id,
            result="ok",
        )
    return {"job_id": job_id, "status": "cancelled"}


@router.post("/benchmark")
def benchmark_model(
    payload: BenchmarkRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    mode = payload.mode.strip().lower()
    if mode not in {"simulated", "live"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="mode must be 'simulated' or 'live'")
    if mode == "live":
        gen_fn = lambda prompt: request.app.state.ollama_client.generate_probe(payload.model_tag, prompt)
    else:
        gen_fn = _default_simulated_generator
    try:
        result = run_simulated_benchmark(payload.model_tag, gen_fn, mode=mode)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    with request.app.state.db.session() as conn:
        conn.execute(
            """
            INSERT INTO model_benchmarks (
                model_tag, mode, first_token_ms, tokens_per_sec,
                accuracy_pct, unauthorized_actions, passed, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result["model_tag"],
                result["mode"],
                result["first_token_ms"],
                result["tokens_per_sec"],
                result["accuracy_pct"],
                result["unauthorized_actions"],
                1 if result["passed"] else 0,
                json.dumps(result["cases"], ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        record_audit(
            conn,
            actor_user_id=actor.id,
            actor_role=actor.role,
            action="models.benchmark",
            target=payload.model_tag,
            result="ok" if result["passed"] else "failed",
            details={"mode": mode, "accuracy_pct": result["accuracy_pct"]},
        )
    return result


@router.post("/activate")
def activate_model(
    payload: ActivateRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    _, budget = _current_budget()
    with request.app.state.db.session() as conn:
        catalog = _get_effective_catalog(conn)
        entry = _find_entry_by_tag(catalog, payload.model_tag)

    if entry is not None and not payload.force:
        compat = check_model_compatibility(entry, budget)
        if not compat["compatible"]:
            with request.app.state.db.session() as conn:
                record_audit(
                    conn,
                    actor_user_id=admin.id,
                    actor_role=admin.role,
                    action="models.activate",
                    target=payload.model_tag,
                    result="denied",
                    details={"reason": compat["reason"]},
                )
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=compat["reason"])

    with request.app.state.db.session() as conn:
        state = _ensure_model_state(conn)
        prev = state["active_model"]
        conn.execute(
            """
            UPDATE model_state
            SET active_model = ?, previous_active_model = ?, updated_by = ?, updated_at = ?
            WHERE id = 1
            """,
            (payload.model_tag, prev, admin.id, utc_now_iso()),
        )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.activate",
            target=payload.model_tag,
            result="ok",
            details={"previous": prev},
        )
    return {"active_model": payload.model_tag, "previous_active_model": prev}


@router.post("/rollback")
def rollback_model(
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    denied = False
    with request.app.state.db.session() as conn:
        state = _ensure_model_state(conn)
        prev = state["previous_active_model"]
        current = state["active_model"]
        if not prev:
            denied = True
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="models.rollback",
                target="none",
                result="denied",
            )
        else:
            conn.execute(
                """
                UPDATE model_state
                SET active_model = ?, previous_active_model = ?, updated_by = ?, updated_at = ?
                WHERE id = 1
                """,
                (prev, current, admin.id, utc_now_iso()),
            )
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="models.rollback",
                target=prev,
                result="ok",
                details={"reverted_from": current},
            )
    if denied:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No previous model available for rollback",
        )
    return {"active_model": prev, "previous_active_model": current}


@router.post("/unload")
def unload_model(
    payload: UnloadRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("administrador", "tecnico")),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        state = _ensure_model_state(conn)
        target = payload.model_tag or state["active_model"]
    if not target:
        return {"status": "noop", "unloaded": False, "detail": "No active model to unload"}
    result = request.app.state.ollama_client.unload_model(str(target))
    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=actor.id,
            actor_role=actor.role,
            action="models.unload",
            target=str(target),
            result=str(result.get("status", "ok")),
        )
    return result


@router.post("/import")
def import_model(
    payload: ImportRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    import_root = request.app.state.settings.import_dir
    try:
        target_path = validate_import_path(import_root, payload.relative_path)
    except (ValueError, PermissionError) as exc:
        with request.app.state.db.session() as conn:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="models.import",
                target=payload.relative_path,
                result="denied",
                details={"reason": str(exc)},
            )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    if not target_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import file not found")

    modelfile_content = target_path.read_text(encoding="utf-8")
    res = request.app.state.ollama_client.import_modelfile(payload.model_tag, modelfile_content)
    with request.app.state.db.session() as conn:
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.import",
            target=payload.model_tag,
            result="ok",
        )
    return res


@router.delete("/{model_tag:path}")
def delete_model(
    model_tag: str,
    request: Request,
    force: bool = Query(default=False),
    admin: AuthenticatedUser = Depends(require_roles("administrador")),
) -> dict[str, object]:
    with request.app.state.db.session() as conn:
        state = _ensure_model_state(conn)
        if state["active_model"] == model_tag and not force:
            record_audit(
                conn,
                actor_user_id=admin.id,
                actor_role=admin.role,
                action="models.delete",
                target=model_tag,
                result="denied",
                details={"reason": "active_model"},
            )
            denied = True
        else:
            denied = False
    if denied:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete the active model without rollback or force=true",
        )
    res = request.app.state.ollama_client.delete_model(model_tag)
    with request.app.state.db.session() as conn:
        if state["active_model"] == model_tag:
            conn.execute(
                "UPDATE model_state SET active_model = NULL, updated_by = ?, updated_at = ? WHERE id = 1",
                (admin.id, utc_now_iso()),
            )
        record_audit(
            conn,
            actor_user_id=admin.id,
            actor_role=admin.role,
            action="models.delete",
            target=model_tag,
            result="ok",
        )
    return res
