"""FastAPI dependencies: request-scoped connection, authenticated actor, permission guards."""
from __future__ import annotations

from typing import Iterator

import psycopg
from fastapi import Depends, Request

from app import db
from app.auth import rbac
from app.auth.sessions import Actor, resolve_session
from app.errors import Forbidden, Unauthenticated


def get_conn() -> Iterator[psycopg.Connection]:
    with db.connection() as conn:
        yield conn


def get_actor(request: Request, conn: psycopg.Connection = Depends(get_conn)) -> Actor:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthenticated("Bearer token required")
    actor = resolve_session(conn, token.strip())
    if actor is None:
        raise Unauthenticated("Session is invalid or expired")
    return actor


def require(permission: str):
    def guard(actor: Actor = Depends(get_actor)) -> Actor:
        if not rbac.can(actor.role, permission):
            raise Forbidden()
        return actor

    return guard
