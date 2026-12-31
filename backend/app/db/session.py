"""PostgreSQL connection, pooling, and transaction lifecycle management."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg2
from psycopg2.extensions import connection as PgConnection
from psycopg2.pool import ThreadedConnectionPool

from backend.app.core.config import get_settings, redact_database_url


class DatabaseConnectionError(RuntimeError):
    """Raised when connecting to PostgreSQL fails (with credentials redacted)."""


_POOLS: dict[str, ThreadedConnectionPool] = {}


def get_connection(
    database_url: str | None = None,
    *,
    connect_timeout: int | None = None,
) -> PgConnection:
    """Open a PostgreSQL connection using the configured DATABASE_URL and timeout."""
    settings = get_settings()
    url = database_url or settings.database_url
    timeout = connect_timeout if connect_timeout is not None else settings.db_connect_timeout_sec
    try:
        return psycopg2.connect(url, connect_timeout=timeout)
    except psycopg2.Error as exc:
        raise DatabaseConnectionError(
            f"Failed to connect to PostgreSQL ({redact_database_url(url)}): {exc}"
        ) from exc


@contextmanager
def managed_connection(
    database_url: str | None = None,
    *,
    connect_timeout: int | None = None,
) -> Iterator[PgConnection]:
    """Open a connection and guarantee cleanup on exit."""
    conn = get_connection(database_url, connect_timeout=connect_timeout)
    try:
        yield conn
    finally:
        conn.close()


def get_pool(database_url: str | None = None) -> ThreadedConnectionPool:
    """Return a lazily initialized ThreadedConnectionPool for the target DSN."""
    settings = get_settings()
    url = database_url or settings.database_url
    if url not in _POOLS or _POOLS[url].closed:
        try:
            _POOLS[url] = ThreadedConnectionPool(
                minconn=settings.db_pool_min_conn,
                maxconn=settings.db_pool_max_conn,
                dsn=url,
                connect_timeout=settings.db_connect_timeout_sec,
            )
        except psycopg2.Error as exc:
            raise DatabaseConnectionError(
                f"Failed to initialize connection pool ({redact_database_url(url)}): {exc}"
            ) from exc
    return _POOLS[url]


@contextmanager
def get_pooled_connection(database_url: str | None = None) -> Iterator[PgConnection]:
    """Acquire a pooled connection and always return it to the pool."""
    pool = get_pool(database_url)
    conn = pool.getconn()
    try:
        yield conn
    finally:
        if not conn.closed:
            pool.putconn(conn)


def close_all_pools() -> None:
    """Close all active connection pools cleanly."""
    for pool in list(_POOLS.values()):
        if not pool.closed:
            pool.closeall()
    _POOLS.clear()


@contextmanager
def transaction(conn: PgConnection) -> Iterator[PgConnection]:
    """Commit on success, rollback on exception."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
