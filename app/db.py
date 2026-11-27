"""Database connections, reused through a small pool.

Opening a connection to Supabase costs 1-3 s (TLS + login, measured), while a query on an open one costs
~0.2 s. So a few connections are kept open and handed out to requests instead of opening one each time.

    with db.connect() as conn:   # one transaction: commits at the end, rolls back on an exception
        conn.execute(...)
"""
import threading

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import config

POOL_MAX_SIZE = 4         # Supabase's free session pooler allows only a few connections
WAIT_FOR_CONNECTION = 5   # seconds; after that PoolTimeout, so /health answers 503 instead of hanging

_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()  # requests run in several threads; only one may create the pool


def _get_pool() -> ConnectionPool:
    """Create the pool on first use, not at import, so the app starts even when the database is down."""
    global _pool
    with _pool_lock:
        if _pool is None:
            if not config.DATABASE_URL:
                raise psycopg.OperationalError("DATABASE_URL is not set")
            try:
                # Parse the URL here first. If it's malformed, libpq's error quotes part of it (possibly the
                # password), and the pool's background threads would write that message to the log.
                conninfo_to_dict(config.DATABASE_URL)
            except psycopg.ProgrammingError:
                raise psycopg.ProgrammingError(
                    "DATABASE_URL is malformed (expected postgresql://user:password@host:port/dbname)"
                ) from None  # "from None" drops libpq's message from the traceback too
            _pool = ConnectionPool(
                config.DATABASE_URL,
                min_size=1,
                max_size=POOL_MAX_SIZE,
                kwargs={"row_factory": dict_row, "connect_timeout": 5},
                # Test each connection as it is handed out. One that died while idle (e.g. while Render
                # slept) is thrown away and replaced, never given to a route.
                check=ConnectionPool.check_connection,
                timeout=WAIT_FOR_CONNECTION,
                name="app",
                open=False,
            )
            _pool.open(wait=False)  # connect in the background; don't block on the first connection
    return _pool


def connect():
    """A pooled connection as a context manager; it goes back to the pool when the block ends."""
    return _get_pool().connection()


def close_pool() -> None:
    """Close every connection (on app shutdown, and between tests)."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None
