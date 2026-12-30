"""Opaque server-side sessions stored as SHA-256 digests (ADR-003)."""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import psycopg

from app.common.canonical import sha256_hex


@dataclass(frozen=True)
class Actor:
    id: str
    username: str
    role: str
    display_name: str
    session_hash: str

    def to_public(self) -> dict:
        return {"id": self.id, "username": self.username, "role": self.role, "display_name": self.display_name}


def issue_session(conn: psycopg.Connection, user_id: str, ttl_minutes: int) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    digest = sha256_hex(token)
    expires = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
    conn.execute(
        "INSERT INTO auth_session (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
        (digest, user_id, expires),
    )
    return token, expires


def resolve_session(conn: psycopg.Connection, token: str) -> Actor | None:
    if not token or len(token) > 200:
        return None
    row = conn.execute(
        """
        SELECT u.id, u.username, u.role, u.display_name, s.token_hash, s.expires_at, s.revoked_at
        FROM auth_session s JOIN app_user u ON u.id = s.user_id
        WHERE s.token_hash = %s
        """,
        (sha256_hex(token),),
    ).fetchone()
    if row is None or row["revoked_at"] is not None:
        return None
    if row["expires_at"] <= datetime.now(timezone.utc):
        return None
    return Actor(str(row["id"]), row["username"], row["role"], row["display_name"], row["token_hash"])


def revoke_session(conn: psycopg.Connection, token_hash: str) -> None:
    conn.execute(
        "UPDATE auth_session SET revoked_at = now() WHERE token_hash = %s AND revoked_at IS NULL",
        (token_hash,),
    )


def expire_session(conn: psycopg.Connection, token_hash: str) -> None:
    """Test helper: force a session's expiry into the past."""
    conn.execute(
        "UPDATE auth_session SET created_at = now() - interval '2 hours', expires_at = now() - interval '1 hour' "
        "WHERE token_hash = %s",
        (token_hash,),
    )
