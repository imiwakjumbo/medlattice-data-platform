"""Authentication and authorization tests (FR-26, NFR-04)."""
from __future__ import annotations

import pytest

from app import db
from app.auth import throttle
from tests.conftest import DEMO_ACCOUNTS, as_role, fixture_bytes, login, upload, users  # noqa: F401


def test_login_returns_token_and_capabilities(client, users):
    response = client.post("/api/v1/auth/login", json={"username": "demo_engineer", "password": "Engine-Pass-123456"})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer" and len(body["token"]) >= 40
    assert body["user"]["role"] == "data_engineer"
    assert "import:create" in body["user"]["capabilities"] and "audit:read:any" not in body["user"]["capabilities"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200 and me.json()["username"] == "demo_engineer"


def test_token_is_not_stored_in_plaintext(client, users):
    token = login(client, "data_engineer")
    with db.connection() as conn:
        stored = conn.execute("SELECT token_hash FROM auth_session").fetchone()["token_hash"]
    assert token not in stored and len(stored) == 64


def test_wrong_password_and_unknown_user_give_same_response(client, users):
    throttle.reset()
    wrong = client.post("/api/v1/auth/login", json={"username": "demo_engineer", "password": "not-the-password"})
    unknown = client.post("/api/v1/auth/login", json={"username": "nobody_here", "password": "whatever-pass"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "UNAUTHENTICATED"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_login_throttle_returns_429_after_limit(client, users):
    throttle.reset()
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"username": "demo_analyst", "password": "bad-pass"})
    blocked = client.post("/api/v1/auth/login", json={"username": "demo_analyst", "password": "Analyst-Pass-123456"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.headers["Retry-After"] == "60"
    throttle.reset()


@pytest.mark.parametrize("token", ["", "not-a-real-token", "a" * 64])
def test_missing_or_tampered_token_is_rejected(client, users, token):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.get("/api/v1/imports", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_tampered_valid_token_is_rejected(client, users):
    token = login(client, "data_engineer")
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert client.get("/api/v1/imports", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


def test_expired_session_is_rejected(client, users):
    token = login(client, "data_engineer")
    from app.common.canonical import sha256_hex

    from app.auth.sessions import expire_session

    with db.connection() as conn:
        expire_session(conn, sha256_hex(token))
    assert client.get("/api/v1/imports", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_revokes_session(client, users):
    headers = as_role(client, "data_engineer")
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/imports", headers=headers).status_code == 401


@pytest.mark.parametrize("role", ["analyst", "reviewer_admin"])
def test_only_engineer_can_import(client, users, role):
    response = upload(client, as_role(client, role), "csv/fixture_clean.csv")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM import_run").fetchone()["n"] == 0


def test_analyst_cannot_read_findings_or_unpublished_runs(client, users):
    engineer = as_role(client, "data_engineer")
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    analyst = as_role(client, "analyst")
    assert client.get(f"/api/v1/imports/{run_id}/findings", headers=analyst).status_code == 403
    assert client.get(f"/api/v1/imports/{run_id}", headers=analyst).status_code == 404
    assert client.get("/api/v1/imports", headers=analyst).json()["items"] == []


def test_analyst_cannot_publish(client, users):
    engineer = as_role(client, "data_engineer")
    run_id = upload(client, engineer, "csv/fixture_clean.csv").json()["run"]["id"]
    response = client.post(f"/api/v1/imports/{run_id}/publish", headers=as_role(client, "analyst"))
    assert response.status_code in (403, 404)
    assert response.json()["error"]["code"] in ("FORBIDDEN", "NOT_FOUND")
