"""Read-only FHIR R4 subset endpoints (FR-17). Errors use the MedLattice error envelope (ADR-010)."""
from __future__ import annotations

from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.auth.dependencies import get_actor, get_conn
from app.auth.sessions import Actor
from app.common.pagination import normalize_limit
from app.errors import NotFound
from app.fhir import service

router = APIRouter(prefix="/fhir", tags=["fhir"])
ResourceType = Literal["Patient", "Observation", "DiagnosticReport"]


def _base(request: Request) -> str:
    return f"{request.url.scheme}://{request.url.netloc}/api/v1"


@router.get("/capabilities", summary="Supported FHIR R4 subset and explicit non-claims")
def get_capabilities(actor: Actor = Depends(get_actor)) -> dict:
    return service.capabilities()


@router.get("/resources", summary="Provenance index of published resources for a snapshot")
def list_resources(
    snapshot_id: str | None = Query(default=None, max_length=64),
    resource_type: ResourceType | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor: str | None = None,
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    page = service.list_resources(conn, snapshot_id, resource_type, normalize_limit(limit), cursor)
    return {"items": page.items, "next_cursor": page.next_cursor, "count": len(page.items)}


@router.get("/Bundle", summary="Paged FHIR Bundle (type collection) export for a published snapshot")
def get_bundle(
    request: Request,
    snapshot_id: str = Query(max_length=64),
    resource_type: ResourceType | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor: str | None = None,
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    return service.bundle(conn, snapshot_id, resource_type, normalize_limit(limit), cursor, _base(request))


@router.get("/{resource_type}/{resource_id}", summary="Read one published resource")
def read_resource(
    resource_type: str,
    resource_id: str,
    snapshot_id: str | None = Query(default=None, max_length=64),
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> Response:
    if resource_type not in service.RESOURCE_TYPES:
        raise NotFound("Unsupported resource type")
    result = service.read_resource(conn, resource_type, resource_id, snapshot_id)
    return JSONResponse(
        content=result["resource"],
        headers={
            "X-MedLattice-Snapshot-Id": result["provenance"]["snapshot_id"],
            "X-MedLattice-Run-Id": result["provenance"]["run_id"],
            "X-MedLattice-Source-Row": str(result["provenance"]["source_row_number"] or ""),
        },
    )
