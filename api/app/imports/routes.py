"""Import and findings endpoints (Stage 05)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from app import db
from app.audit import service as audit
from app.auth.dependencies import get_actor, get_conn, require
from app.auth.sessions import Actor
from app.common.pagination import Page, normalize_limit
from app.config import get_settings
from app.errors import AppError, NotFound
from app.imports import schemas, service

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post(
    "",
    response_model=schemas.ImportCreated,
    status_code=201,
    summary="Upload a synthetic CSV/JSON dataset and process it synchronously (data_engineer)",
    responses={200: {"description": "Identical import already exists (idempotent replay)"},
               413: {"description": "File exceeds the size limit"},
               415: {"description": "Unsupported file extension"},
               422: {"description": "Schema preflight failed; a failed run was recorded (run_id in error)"}},
)
def create_import(
    request: Request,
    file: UploadFile = File(...),
    schema_version: str = Form(..., min_length=1, max_length=64),
    label: str | None = Form(default=None, max_length=200),
    actor: Actor = Depends(require("import:create")),
    conn: psycopg.Connection = Depends(get_conn),
) -> JSONResponse:
    limit = get_settings().max_upload_bytes
    data = file.file.read(limit + 1)
    filename = file.filename or "upload"
    content_type = file.content_type
    try:
        run, replay = service.create_import(
            conn, actor, filename=filename, label=label, schema_version=schema_version,
            content_type=content_type, data=data,
        )
    except AppError as exc:
        with conn.transaction():
            audit.record(conn, actor_id=actor.id, action="import.rejected", target_type="import",
                         target_id=filename[:200], metadata={"code": exc.code, "byte_size": len(data)})
        raise
    if run["status"] == "failed" and run["failure_code"] == "INVALID_SCHEMA":
        problems = conn.execute(
            "SELECT field_path, details FROM validation_finding WHERE run_id = %s AND rule_id = 'SCHEMA' ORDER BY field_path",
            (run["id"],),
        ).fetchall()
        raise AppError(
            "INVALID_SCHEMA",
            "Uploaded file does not match the required schema; a failed run was recorded",
            details=[{"field": p["field_path"], "rule": p["details"].get("preflight_rule", "SCHEMA")} for p in problems],
            extra={"run_id": run["id"]},
        )
    return JSONResponse(status_code=200 if replay else 201, content={"run": run, "idempotent_replay": replay})


@router.get("", response_model=schemas.RunsPage, summary="List import runs (analyst: published runs only)")
def list_imports(
    status: Literal["uploaded", "preflight_passed", "validating", "review_required", "ready_to_publish", "published", "failed"] | None = None,
    source: Literal["csv", "json"] | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor: str | None = None,
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> schemas.RunsPage:
    page: Page = service.list_runs(conn, actor, status=status, source=source, created_from=created_from,
                                  created_to=created_to, limit=normalize_limit(limit), cursor=cursor)
    return schemas.RunsPage(items=page.items, next_cursor=page.next_cursor, count=len(page.items))


@router.get("/{run_id}", response_model=schemas.ImportRun, summary="Run status, counts and source metadata")
def get_import(run_id: str, actor: Actor = Depends(get_actor), conn: psycopg.Connection = Depends(get_conn)) -> dict:
    run = service.visible_run(conn, actor, run_id)
    if actor.role == "analyst":
        run["totals"] = {k: v for k, v in run["totals"].items() if not k.startswith("quarantin")}
    return run


@router.get("/{run_id}/findings", response_model=schemas.FindingsPage, summary="Findings for a run with filters, sorting and cursor pagination")
def get_findings(
    run_id: str,
    rule_id: str | None = Query(default=None, max_length=16),
    severity: Literal["error", "warning", "info"] | None = None,
    record_type: Literal["observation", "report"] | None = None,
    disposition: Literal["incoming", "valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review"] | None = None,
    row_number: int | None = Query(default=None, ge=1),
    sort: Literal["row_number", "severity", "rule_id", "created_at"] = "row_number",
    order: Literal["asc", "desc"] = "asc",
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor: str | None = None,
    actor: Actor = Depends(require("findings:read")),
    conn: psycopg.Connection = Depends(get_conn),
) -> schemas.FindingsPage:
    if service.load_run(conn, run_id) is None:
        raise NotFound("Run not found")
    page = service.list_findings(conn, run_id, rule_id=rule_id, severity=severity, record_type=record_type,
                                 disposition=disposition, row_number=row_number, limit=normalize_limit(limit),
                                 cursor=cursor, sort=sort, order=order)
    return schemas.FindingsPage(items=page.items, next_cursor=page.next_cursor, count=len(page.items),
                                rule_counts=service.rule_counts(conn, run_id))


# Unprefixed router: findings are addressed directly (the decisions route lives in app.review).
finding_router = APIRouter(tags=["imports"])


@finding_router.get("/findings/{finding_id}", response_model=schemas.Finding, summary="One finding with its source row, normalized preview and decision")
def get_finding(
    finding_id: str,
    actor: Actor = Depends(require("findings:read")),
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    items = service.list_findings_by_ids(conn, [finding_id])
    if not items:
        raise NotFound("Finding not found")
    return items[0]
