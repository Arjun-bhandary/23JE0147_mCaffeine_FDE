"""Database connections: one short-lived psycopg connection per use."""
import psycopg

from app import config


def connect() -> psycopg.Connection:
    try:
        # Fail after 5 s instead of hanging when the database can't be reached.
        return psycopg.connect(config.DATABASE_URL, connect_timeout=5)
    except psycopg.ProgrammingError:
        # A malformed URL makes libpq quote part of it in the error message, and that part can be
        # the password. Replace the message so the URL never reaches the logs ("from None" also
        # drops the original exception from the traceback).
        raise psycopg.ProgrammingError(
            "DATABASE_URL is malformed (expected postgresql://user:password@host:port/dbname)"
        ) from None
