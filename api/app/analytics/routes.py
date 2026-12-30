"""Analytics, quality report and canonical export endpoints (FR-18, FR-20 … FR-23)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response

from app.analytics import service as analytics
from app.auth.dependencies import get_actor, get_conn
from app.auth.sessions import Actor
from app.fhir import service as fhir
from app.imports import service as imports

router = APIRouter(tags=["analytics"])


def _visible(conn, actor, run_id: str) -> dict:
    return imports.visible_run(conn, actor, run_id)


@router.get("/runs/{run_id}/metrics", summary="Quality metrics with denominators for a run")
def run_metrics(run_id: str, actor: Actor = Depends(get_actor), conn: psycopg.Connection = Depends(get_conn)) -> dict:
    run = _visible(conn, actor, run_id)
    return analytics.run_metrics(conn, run)


@router.get("/runs/{run_id}/quality-report", summary="Downloadable quality report (JSON or CSV)")
def quality_report(
    run_id: str,
    format: Literal["json", "csv"] = "json",
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> Response:
    run = _visible(conn, actor, run_id)
    report = analytics.quality_report(conn, run)
    if format == "csv":
        return Response(
            content=analytics.quality_report_csv(report),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="quality-report-{run_id}.csv"'},
        )
    return JSONResponse(content=report, headers={"Content-Disposition": f'attachment; filename="quality-report-{run_id}.json"'})


@router.get("/runs/{run_id}/export", summary="Canonical FHIR export of the published snapshot (sha256 equals output_hash)")
def canonical_export(run_id: str, actor: Actor = Depends(get_actor), conn: psycopg.Connection = Depends(get_conn)) -> dict:
    _visible(conn, actor, run_id)
    return fhir.canonical_export(conn, run_id)


@router.get("/analytics/overview", summary="Cross-run totals and recent runs")
def overview(
    source: Literal["csv", "json"] | None = None,
    record_type: Literal["observation", "report"] | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    return analytics.overview(conn, role=actor.role, source=source, record_type=record_type,
                              created_from=created_from, created_to=created_to)
