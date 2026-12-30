"""Authentication endpoints: login, logout and current identity."""
from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.audit import service as audit
from app.auth import rbac, sessions, throttle
from app.auth.dependencies import get_actor, get_conn
from app.auth.passwords import verify_password
from app.auth.sessions import Actor
from app.config import get_settings
from app.errors import AppError, Unauthenticated

router = APIRouter(prefix="/auth", tags=["auth"])

_LOGIN_FAILED = "Username or password is incorrect"


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_]+$")
    password: str = Field(min_length=1, max_length=200)


class User(BaseModel):
    id: str
    username: str
    role: str
    display_name: str
    capabilities: list[str]


class LoginResponse(BaseModel):
    token: str
    token_type: str = "Bearer"
    expires_at: str
    user: User


def _user(actor: Actor) -> User:
    return User(**actor.to_public(), capabilities=rbac.permissions_for(actor.role))


@router.post("/login", summary="Obtain a short-lived demo session token")
def login(body: LoginRequest, request: Request, conn: psycopg.Connection = Depends(get_conn)) -> LoginResponse:
    limit = get_settings().login_max_failures_per_minute
    client = request.client.host if request.client else "unknown"
    key = (body.username, client)
    if throttle.failures(key) >= limit:
        audit.record(conn, actor_id=None, action="auth.login.throttled", target_type="user",
                     target_id=body.username, metadata={"client": client})
        raise AppError("RATE_LIMITED", "Too many failed attempts; retry after one minute",
                       headers={"Retry-After": "60"})
    row = conn.execute(
        "SELECT id, username, role, display_name, password_hash FROM app_user WHERE username = %s",
        (body.username,),
    ).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        throttle.record_failure(key)
        audit.record(conn, actor_id=None, action="auth.login.failed", target_type="user",
                     target_id=body.username, metadata={"client": client})
        raise Unauthenticated(_LOGIN_FAILED)
    token, expires = sessions.issue_session(conn, row["id"], get_settings().session_ttl_minutes)
    audit.record(conn, actor_id=str(row["id"]), action="auth.login", target_type="user",
                 target_id=body.username, metadata={"client": client, "role": row["role"]})
    actor = Actor(str(row["id"]), row["username"], row["role"], row["display_name"], "")
    return LoginResponse(token=token, expires_at=expires.isoformat(), user=_user(actor))


@router.post("/logout", summary="Revoke the current session")
def logout(request: Request, actor: Actor = Depends(get_actor), conn: psycopg.Connection = Depends(get_conn)) -> dict:
    sessions.revoke_session(conn, actor.session_hash)
    audit.record(conn, actor_id=actor.id, action="auth.logout", target_type="user", target_id=actor.username)
    return {"revoked": True}


@router.get("/me", summary="Current role and capabilities")
def me(actor: Actor = Depends(get_actor)) -> User:
    return _user(actor)
