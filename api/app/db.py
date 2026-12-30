"""PostgreSQL access through a process-wide connection pool.

Every request obtains a pooled connection; transactions use psycopg's transaction
context manager so a failure rolls back the whole unit of work.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None


def open_pool(database_url: str, min_size: int = 1, max_size: int = 10) -> ConnectionPool:
    global _pool
    close_pool()
    _pool = ConnectionPool(
        conninfo=database_url,
        min_size=min_size,
        max_size=max_size,
        kwargs={"autocommit": True, "row_factory": psycopg.rows.dict_row},
        open=True,
    )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        pool, _pool = _pool, None
        pool.close()


def get_pool() -> ConnectionPool:
    if _pool is None:
        raise RuntimeError("Database pool is not open; call open_pool() first")
    return _pool


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    with get_pool().connection() as conn:
        yield conn


@contextmanager
def transaction() -> Iterator[psycopg.Connection]:
    """A pooled connection running one explicit transaction (commit or rollback)."""
    with get_pool().connection() as conn:
        with conn.transaction():
            yield conn
