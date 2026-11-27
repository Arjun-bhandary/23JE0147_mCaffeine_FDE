"""Phase 0: health check and error handling."""
import logging

from fastapi.testclient import TestClient

from app import config
from app.main import app


def boom():
    raise RuntimeError("deliberate test error")


# Test-only route, which exists only while the tests run. It goes first in the list, because the static
# files are mounted at "/" and would otherwise answer every address added after them.
app.add_api_route("/_test/boom", boom)
app.router.routes.insert(0, app.router.routes.pop())


client = TestClient(app)  # re-raises any exception that escapes the app, so a leak fails the test


def test_health_is_503_without_database_url(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "database": "unreachable"}


def test_health_is_503_when_database_unreachable(monkeypatch):
    # Nothing listens on port 1, so the connection is refused straight away.
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")
    r = client.get("/health")
    assert r.status_code == 503


def test_malformed_database_url_never_reaches_the_log(monkeypatch, caplog):
    # No postgresql:// scheme, so libpq would normally quote this text back in its error.
    monkeypatch.setattr(config, "DATABASE_URL", "user:hunter2@db.example.com?sslmode=require")
    with caplog.at_level(logging.ERROR, logger="app"):
        r = client.get("/health")
    assert r.status_code == 503
    assert "DATABASE_URL is malformed" in caplog.text
    assert "hunter2" not in caplog.text


def test_unhandled_error_is_friendly_and_traceback_is_logged(caplog):
    with caplog.at_level(logging.ERROR, logger="app"):
        r = client.get("/_test/boom")
    assert r.status_code == 500
    body = r.json()
    assert set(body) == {"error", "error_id"}
    assert "Traceback" not in r.text and "RuntimeError" not in r.text
    [record] = [rec for rec in caplog.records if body["error_id"] in rec.getMessage()]
    assert record.exc_info[0] is RuntimeError  # the log line carries the traceback


def test_unknown_api_path_answers_in_json():
    r = client.get("/api/no-such-thing")
    assert r.status_code == 404
    assert r.json() == {"error": "Not found."}


def test_unknown_page_gets_the_friendly_404_page():
    r = client.get("/no-such-page")
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"] and "Page not found" in r.text
