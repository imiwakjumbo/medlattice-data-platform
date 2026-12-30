"""Plain-SQL migrations applied inside a transaction under an advisory lock.

Usage::

    python -m app.migrations.runner            # apply pending migrations
    python -m app.migrations.runner --status   # list applied versions
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import psycopg

from app.config import get_settings

MIGRATIONS_DIR = Path(__file__).parent
_FILE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
ADVISORY_KEY = "medlattice_schema_migrations"


def _ensure_table(conn: psycopg.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migration (
            version    INTEGER PRIMARY KEY,
            name       TEXT NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def applied_versions(conn: psycopg.Connection) -> list[int]:
    _ensure_table(conn)
    rows = conn.execute("SELECT version FROM schema_migration ORDER BY version").fetchall()
    return [r[0] if not isinstance(r, dict) else r["version"] for r in rows]


def available_migrations() -> list[tuple[int, str, Path]]:
    found: list[tuple[int, str, Path]] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        match = _FILE.match(path.name)
        if not match:
            raise SystemExit(f"Migration file name does not match NNNN_description.sql: {path.name}")
        found.append((int(match.group(1)), path.stem, path))
    versions = [v for v, _, _ in found]
    if len(versions) != len(set(versions)):
        raise SystemExit("Duplicate migration version numbers detected")
    return found


def apply_migrations(conn: psycopg.Connection, target: int | None = None) -> list[int]:
    """Apply all pending migrations up to ``target`` (inclusive). Returns applied versions."""
    applied_now: list[int] = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (ADVISORY_KEY,))
        done = set(applied_versions(conn))
        for version, name, path in available_migrations():
            if version in done or (target is not None and version > target):
                continue
            sql = path.read_text(encoding="utf-8")
            conn.execute(sql)
            conn.execute(
                "INSERT INTO schema_migration (version, name) VALUES (%s, %s)",
                (version, name),
            )
            applied_now.append(version)
    return applied_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MedLattice schema migrations")
    parser.add_argument("--status", action="store_true", help="Print applied versions and exit")
    parser.add_argument("--target", type=int, default=None, help="Migrate up to this version")
    parser.add_argument("--database-url", default=None, help="Override DATABASE_URL")
    args = parser.parse_args(argv)

    settings = get_settings()
    url = args.database_url or settings.database_url
    with psycopg.connect(url, autocommit=True) as conn:
        if args.status:
            done = applied_versions(conn)
            available = {v: n for v, n, _ in available_migrations()}
            for version in sorted(available):
                mark = "applied" if version in done else "pending"
                print(f"{version:04d} {available[version]:<48} {mark}")
            return 0
        applied = apply_migrations(conn, args.target)
        if applied:
            print("Applied:", ", ".join(f"{v:04d}" for v in applied))
        else:
            print("No pending migrations")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
