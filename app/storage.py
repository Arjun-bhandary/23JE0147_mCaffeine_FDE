"""PDF storage: a private Supabase Storage bucket.

The bucket is private, so nobody can fetch an object without a token. The server uploads with the
secret key from SUPABASE_SERVICE_ROLE_KEY (never sent to the browser) and hands out signed links that
stop working after 60 seconds.
"""
import logging
import uuid

from supabase import Client, create_client

from app import config

log = logging.getLogger("app.storage")

SIGNED_URL_SECONDS = 60


class StorageError(Exception):
    """Storage is unreachable, not configured, or refused the request. Routes turn this into a 502."""


_client: Client | None = None


def _bucket():
    """The bucket's API, creating the client on first use (so the app starts even if storage is down).
    Two threads racing here would just both build a client; one is kept, which is harmless."""
    global _client
    if not (config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY and config.STORAGE_BUCKET):
        raise StorageError("not configured (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, STORAGE_BUCKET)")
    if _client is None:
        _client = create_client(config.SUPABASE_URL, config.SUPABASE_SERVICE_ROLE_KEY)
    return _client.storage.from_(config.STORAGE_BUCKET)


def _call(what: str, action):
    """Run one storage action. Any failure is logged and becomes StorageError.
    (storage3 raises StorageApiError; network trouble raises httpx errors. Neither includes the key.)"""
    try:
        return action()
    except Exception as exc:
        log.error("Storage %s failed: %s: %s", what, type(exc).__name__, exc)
        raise StorageError(f"storage {what} failed") from exc


def new_key() -> str:
    """A random object name, so names can't be guessed and never collide."""
    return f"pos/{uuid.uuid4().hex}.pdf"


def upload(key: str, data: bytes) -> None:
    _call("upload", lambda: _bucket().upload(key, data, {"content-type": "application/pdf", "upsert": "false"}))


def signed_url(key: str, seconds: int = SIGNED_URL_SECONDS) -> str:
    """A link that opens the PDF for `seconds` seconds. Create it only after the permission check."""
    result = _call("signed URL", lambda: _bucket().create_signed_url(key, seconds))
    if not result.get("signedURL"):
        log.error("Storage signed URL failed: no URL returned for %s", key)
        raise StorageError("storage signed URL failed")
    return result["signedURL"]


def delete(key: str) -> None:
    _call("delete", lambda: _bucket().remove([key]))


def delete_quietly(key: str) -> None:
    """Best-effort clean-up after a failed save. A leftover file is harmless; a crash here is not."""
    try:
        delete(key)
    except StorageError:
        pass  # already logged


def delete_all() -> int:
    """Remove every PDF in the bucket (used by init_db.py --reset). Returns how many were removed."""
    removed = 0
    while True:
        names = [f["name"] for f in _call("list", lambda: _bucket().list("pos", {"limit": 100}))]
        if not names:
            return removed
        _call("delete", lambda: _bucket().remove([f"pos/{name}" for name in names]))
        removed += len(names)
