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
