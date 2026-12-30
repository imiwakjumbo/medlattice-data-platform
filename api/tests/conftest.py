"""Shared pytest fixtures.

Integration tests need a dedicated PostgreSQL database supplied through
``TEST_DATABASE_URL``. Without it they are skipped (never reported as passed).
"""
from __future__ import annotations

import os

import pytest

from app import db
from app.config import Settings, set_settings
from app.migrations.runner import apply_migrations

APP_TABLES = (
    "audit_event",
    "fhir_resource",
    "report_observation",
    "diagnostic_report",
    "observation",
    "patient",
    "published_snapshot",
    "review_decision",
    "validation_finding",
    "raw_record",
    "import_run",
    "source_dataset",
    "auth_session",
    "app_user",
)


def _test_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or None


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = _test_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; PostgreSQL-dependent tests skipped")
    return url


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> str:
    """Apply all migrations once to the test database."""
    import psycopg

    with psycopg.connect(test_database_url, autocommit=True) as conn:
        apply_migrations(conn)
    return test_database_url


@pytest.fixture
def settings(migrated_database: str) -> Settings:
    config = Settings(
        database_url=migrated_database,
        database_test_url=migrated_database,
        max_upload_bytes=5 * 1024 * 1024,
        session_ttl_minutes=60,
        cors_origins=("http://testserver",),
        login_max_failures_per_minute=5,
    )
    set_settings(config)
    return config


@pytest.fixture
def pool(settings: Settings):
    pool = db.open_pool(settings.database_url, min_size=1, max_size=8)
    try:
        yield pool
    finally:
        db.close_pool()


@pytest.fixture
def clean_db(pool):
    """Empty every application table while keeping migration history."""
    with db.connection() as conn:
        conn.execute(f"TRUNCATE {', '.join(APP_TABLES)} RESTART IDENTITY CASCADE")
    return pool


@pytest.fixture
def client(clean_db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def conn(clean_db):
    with db.connection() as connection:
        yield connection


# ---------------------------------------------------------------------------- demo identities
import uuid as _uuid

from app.auth.passwords import hash_password as _hash

DEMO_ACCOUNTS = {
    "data_engineer": ("demo_engineer", "Engine-Pass-123456"),
    "analyst": ("demo_analyst", "Analyst-Pass-123456"),
    "reviewer_admin": ("demo_reviewer", "Reviewer-Pass-123456"),
}


@pytest.fixture
def users(clean_db):
    """Insert the three demo identities with known test passwords."""
    ids = {}
    with db.connection() as conn:
        for role, (username, password) in DEMO_ACCOUNTS.items():
            uid = _uuid.uuid4()
            conn.execute(
                "INSERT INTO app_user (id, username, password_hash, role, display_name) VALUES (%s, %s, %s, %s, %s)",
                (uid, username, _hash(password), role, f"Demo {role}"),
            )
            ids[role] = str(uid)
    return ids


def login(client, role: str) -> str:
    username, password = DEMO_ACCOUNTS[role]
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def as_role(client, role: str) -> dict:
    return {"Authorization": f"Bearer {login(client, role)}"}


FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fixtures")


def fixture_bytes(name: str) -> bytes:
    with open(os.path.join(FIXTURES, name), "rb") as handle:
        return handle.read()


def upload(client, headers, name: str, schema_version: str = "medlattice-lab/1.0", filename: str | None = None,
           label: str | None = None):
    return client.post(
        "/api/v1/imports",
        headers=headers,
        files={"file": (filename or os.path.basename(name), fixture_bytes(name), "text/csv")},
        data={"schema_version": schema_version, **({"label": label} if label else {})},
    )
