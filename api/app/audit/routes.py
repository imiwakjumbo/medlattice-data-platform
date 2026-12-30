"""Sanitized audit event index (FR-27, W04)."""
from __future__ import annotations

from datetime import datetime

import psycopg
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app import db
from app.auth.dependencies import get_actor, get_conn
from app.auth.rbac import can
from app.auth.sessions import Actor
from app.common.pagination import normalize_limit, encode_cursor
from app.errors import AppError, Forbidden

router = APIRouter(prefix="/audit-events", tags=["audit"])


class AuditEvent(BaseModel):
    id: str
    occurred_at: str
    actor: dict | None
    action: str
    target_type: str
    target_id: str | None
    request_id: str
    run_id: str | None
    rule_version: str | None
    metadata: dict


class AuditPage(BaseModel):
    items: list[AuditEvent]
    next_cursor: str | None
    count: int
    scope: str


@router.get("", response_model=AuditPage, summary="Audit events (reviewer: all; engineer: own activities; analyst: denied)")
def list_events(
    run_id: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=64),
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    cursor: str | None = None,
    actor: Actor = Depends(get_actor),
    conn: psycopg.Connection = Depends(get_conn),
) -> AuditPage:
    if can(actor.role, "audit:read:any"):
        scope = "all"
    elif can(actor.role, "audit:read:own"):
        scope = "own"
    else:
        raise Forbidden()
    clauses, params = [], []
    if scope == "own":
        clauses.append("e.actor_id = %s")
        params.append(actor.id)
    if run_id:
        clauses.append("e.run_id = %s")
        params.append(run_id)
    if action:
        clauses.append("e.action = %s")
        params.append(action)
    if occurred_from:
        clauses.append("e.occurred_at >= %s")
        params.append(occurred_from)
    if occurred_to:
        clauses.append("e.occurred_at <= %s")
        params.append(occurred_to)
    if cursor:
        from app.common.pagination import decode_cursor

        parts = decode_cursor(cursor)
        clauses.append("(e.occurred_at, e.id) > (%s, %s)")
        params.extend([parts["t"], parts["id"]])
    where = (" WHERE " + " AND ".join(f"({c})" for c in clauses)) if clauses else ""
    page_size = normalize_limit(limit)
    rows = conn.execute(
        f"""
        SELECT e.*, u.username AS actor_username, u.display_name AS actor_display
        FROM audit_event e LEFT JOIN app_user u ON u.id = e.actor_id
        {where} ORDER BY e.occurred_at, e.id LIMIT %s
        """,
        (*params, page_size + 1),
    ).fetchall()
    items = [
        AuditEvent(
            id=str(r["id"]), occurred_at=r["occurred_at"].isoformat(),
            actor={"username": r["actor_username"], "display_name": r["actor_display"]} if r["actor_username"] else None,
            action=r["action"], target_type=r["target_type"], target_id=r["target_id"], request_id=r["request_id"],
            run_id=str(r["run_id"]) if r["run_id"] else None, rule_version=r["rule_version"], metadata=dict(r["metadata"]),
        )
        for r in rows
    ]
    next_cursor = None
    if len(items) > page_size:
        last = rows[page_size - 1]
        items = items[:page_size]
        next_cursor = encode_cursor(t=last["occurred_at"].isoformat(), id=str(last["id"]))
    return AuditPage(items=items, next_cursor=next_cursor, count=len(items), scope=scope)
