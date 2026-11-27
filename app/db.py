"""Database connections: one short-lived psycopg connection per use."""
import psycopg
from psycopg.rows import dict_row

from app import config


def connect() -> psycopg.Connection:
    """Open a connection whose queries return rows as dicts.

    Use it as `with db.connect() as conn:`. That block is one transaction: it commits when the block
    ends normally and rolls back if an exception escapes.
    """
    if not config.DATABASE_URL:
        # Without this, psycopg would quietly try a local Postgres socket instead.
        raise psycopg.OperationalError("DATABASE_URL is not set")
    try:
        # Fail after 5 s instead of hanging when the database can't be reached.
        return psycopg.connect(config.DATABASE_URL, connect_timeout=5, row_factory=dict_row)
    except psycopg.ProgrammingError:
        # A malformed URL makes libpq quote part of it in the error message, and that part can be
        # the password. Replace the message so the URL never reaches the logs ("from None" also
        # drops the original exception from the traceback).
        raise psycopg.ProgrammingError(
            "DATABASE_URL is malformed (expected postgresql://user:password@host:port/dbname)"
        ) from None
