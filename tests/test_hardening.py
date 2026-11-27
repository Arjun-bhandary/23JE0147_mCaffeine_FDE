"""Phase 6: request log line, database-down 503, draining refused uploads, production cookie flags."""
import logging
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

from app import db, pos
from conftest import login

ROOT = Path(__file__).resolve().parent.parent


def request_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "app.request"]


def test_one_log_line_per_request_with_method_path_status_ms_and_user(client, users, caplog):
    login(client, "approver1")
    caplog.clear()  # only the request below
    with caplog.at_level(logging.INFO, logger="app.request"):
        client.get("/api/me")
    [line] = request_lines(caplog)
    method, path, status, ms, user = line.split()
    assert (method, path, status, user) == ("GET", "/api/me", "200", "user=3") and ms.endswith("ms")


def test_anonymous_requests_log_a_dash(client, users, caplog):
    with caplog.at_level(logging.INFO, logger="app.request"):
        client.get("/api/me")
    [line] = request_lines(caplog)
    assert line.startswith("GET /api/me 401 ") and line.endswith(" user=-")


def test_the_log_line_never_has_the_query_string_body_or_cookie(client, users, caplog):
    login(client, "creator1")
    with caplog.at_level(logging.INFO, logger="app.request"):
        client.get("/api/pos?status=DRAFT&token=s3cr3t-token")
        client.post("/api/login", json={"username": "creator1", "password": "hunter2-password"})
    text = " ".join(request_lines(caplog))
    assert "/api/pos " in text and "s3cr3t" not in text and "hunter2" not in text and "session=" not in text


def test_database_down_is_a_friendly_503_not_a_500(client, users, caplog, monkeypatch):
    login(client, "creator1")

    def unreachable():
        raise psycopg.OperationalError("connection to server failed: Connection refused")
    monkeypatch.setattr(db, "connect", unreachable)
    with caplog.at_level(logging.ERROR, logger="app"):
        r = client.get("/api/pos")
    assert r.status_code == 503
    assert r.json() == {"error": "The database isn't available just now. Please try again in a minute."}
    assert "Database unavailable on GET /api/pos" in caplog.text


@pytest.mark.parametrize("who, headers, status", [
    (None, {}, 401),                                                # not logged in
    ("approver1", {}, 403),                                         # not a creator
    ("creator1", {"Content-Length": str(6 * 1024 * 1024)}, 413),    # declared too large
    ("creator1", {"Content-Type": "text/plain"}, 422),              # not multipart
])
def test_refusals_before_reading_drain_the_upload(client, users, monkeypatch, who, headers, status):
    drained = []

    async def record(request):
        drained.append(True)
    monkeypatch.setattr(pos, "discard_body", record)
    if who:
        login(client, who)
    r = client.post("/api/pos", content=b"%PDF-1.4 " + b"0" * 1000,
                    headers={"Content-Type": "multipart/form-data; boundary=x", **headers})
    assert r.status_code == status and drained == [True]


PRODUCTION_LOGIN = r"""
import bcrypt
from fastapi.testclient import TestClient
from app import auth
from app.main import app
row = {"id": 1, "username": "creator1", "is_creator": True, "is_approver": False, "session_version": 0,
       "password_hash": bcrypt.hashpw(b"pw", bcrypt.gensalt(4)).decode()}
auth.load_user_by_username = lambda name: row
print(TestClient(app, base_url="https://testserver").post("/api/login", json={"username": "creator1", "password": "pw"}).headers["set-cookie"])
"""


def test_production_session_cookie_is_httponly_secure_and_samesite_lax():
    out = subprocess.run([sys.executable, "-c", PRODUCTION_LOGIN], cwd=ROOT, capture_output=True, text=True,
                         env={**os.environ, "APP_ENV": "production"}, check=True).stdout
    cookie = out.strip().splitlines()[-1].lower()
    assert cookie.startswith("session=")
    for flag in ("httponly", "secure", "samesite=lax", "max-age=28800", "path=/"):
        assert flag in cookie, flag
