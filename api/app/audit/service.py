"""Append-only audit events (FR-27). Metadata is sanitized: never raw rows or secrets."""
from __future__ import annotations

from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from app.request_id import current_request_id


def record(
    conn: psycopg.Connection,
    *,
    actor_id: str | None,
    action: str,
    target_type: str,
    target_id: str | None = None,
    run_id: str | None = None,
    rule_version: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> str:
    row = conn.execute(
        """
        INSERT INTO audit_event (actor_id, action, target_type, target_id, request_id, run_id, rule_version, metadata)
        VALUES (%(actor)s, %(action)s, %(target_type)s, %(target_id)s, %(request_id)s, %(run_id)s, %(rule_version)s, %(metadata)s)
        RETURNING id
        """,
        {
            "actor": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id)[:128] if target_id is not None else None,
            "request_id": current_request_id() or "",
            "run_id": run_id,
            "rule_version": rule_version,
            "metadata": Jsonb(metadata or {}),
        },
    ).fetchone()
    return str(row["id"])
