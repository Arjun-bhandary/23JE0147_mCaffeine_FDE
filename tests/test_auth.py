"""Login, logout, /api/me and current_user.

The two database lookups in app.auth are swapped for an in-memory user table, so these tests never
touch a database. Everything else (bcrypt, the signed cookie, the routes) is the real code.
"""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import bcrypt
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "correct horse battery staple"


def make_row(user_id, username, is_creator, is_approver):
    # rounds=4 keeps the tests fast; checkpw works with any cost.
    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()
    return {"id": user_id, "username": username, "password_hash": password_hash,
            "is_creator": is_creator, "is_approver": is_approver, "session_version": 0}


@pytest.fixture
def users(monkeypatch):
    table = {row["username"]: row for row in [
        make_row(1, "creator1", True, False),
        make_row(2, "creator2", True, False),
        make_row(3, "approver1", False, True),
        make_row(4, "lead1", True, True),
    ]}

    def by_id(user_id):
        return next((r for r in table.values() if r["id"] == user_id), None)

    def end_all_sessions(user_id, session_version):  # same rule as the SQL UPDATE
        row = by_id(user_id)
        if row and row["session_version"] == session_version:
            row["session_version"] += 1
            return True
        return False

    monkeypatch.setattr(auth, "load_user_by_username", lambda name: table.get(name))
    monkeypatch.setattr(auth, "load_user_by_id", by_id)
    monkeypatch.setattr(auth, "end_all_sessions", end_all_sessions)
    return table


@pytest.fixture
def client():
    return TestClient(app)  # fresh cookie jar for every test


def login(client, username, password=PASSWORD):
    return client.post("/api/login", json={"username": username, "password": password})


@pytest.mark.parametrize("username, roles", [
    ("creator1", ["creator"]),
    ("creator2", ["creator"]),
    ("approver1", ["approver"]),
    ("lead1", ["creator", "approver"]),
])
def test_each_user_logs_in_and_me_shows_their_roles(client, users, username, roles):
    r = login(client, username)
    assert r.status_code == 200
    assert r.json()["roles"] == roles
    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json() == {"id": users[username]["id"], "username": username, "roles": roles}


def test_wrong_password_and_unknown_user_get_the_same_401(client, users):
    wrong = login(client, "creator1", "not the password")
    unknown = login(client, "nobody", PASSWORD)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"error": auth.BAD_LOGIN}


def test_username_is_case_and_space_insensitive(client, users):
    assert login(client, "  Creator1 ").status_code == 200


def test_password_longer_than_bcrypt_limit_is_401_not_a_crash(client, users):
    assert login(client, "creator1", "x" * 100).status_code == 401


def test_missing_fields_are_422(client, users):
    assert client.post("/api/login", json={"username": "creator1"}).status_code == 422
    assert client.post("/api/login").status_code == 422


def test_422_never_echoes_the_input(client, users):
    r = client.post("/api/login", json={"username": "creator1", "password": 987654321})
    assert r.status_code == 422
    assert "987654321" not in r.text
    assert r.json()["error"] and r.json()["issues"][0]["field"] == "password"


def test_me_without_cookie_is_401(client, users):
    r = client.get("/api/me")
    assert r.status_code == 401
    assert r.json() == {"error": auth.NOT_LOGGED_IN}


def test_tampered_cookies_are_401(client, users):
    login(client, "creator1")
    payload, timestamp, signature = client.cookies["session"].split(".")  # itsdangerous: data.time.sig
    forged = {"user_id": 4, "session_version": 0}  # pretend to be lead1
    forged_payload = base64.b64encode(json.dumps(forged).encode()).decode()
    # Change the FIRST character: the last one's 2 lowest bits are base64 padding (27 chars carry a
    # 20-byte HMAC), so some last-character edits decode to the very same signature.
    flipped_signature = ("B" if signature[0] == "A" else "A") + signature[1:]
    for value in [f"{forged_payload}.{timestamp}.{signature}",
                  f"{payload}.{timestamp}.{flipped_signature}",
                  "garbage"]:
        r = TestClient(app).get("/api/me", headers={"Cookie": f"session={value}"})
        assert r.status_code == 401, value


def me_with_cookie(value):
    return TestClient(app).get("/api/me", headers={"Cookie": f"session={value}"})


def test_logout_then_me_is_401_even_replaying_a_copied_cookie(client, users):
    login(client, "creator1")
    copied = client.cookies["session"]
    assert client.get("/api/me").status_code == 200
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401
    assert me_with_cookie(copied).status_code == 401


def test_logout_ends_the_users_sessions_on_every_device(users):
    laptop, phone = TestClient(app), TestClient(app)
    login(laptop, "creator1")
    login(phone, "creator1")
    assert laptop.post("/api/logout").status_code == 204
    assert phone.get("/api/me").status_code == 401


def test_a_stale_cookie_cannot_log_the_user_out_of_newer_sessions(users):
    old, new = TestClient(app), TestClient(app)
    login(old, "creator1")
    stale = old.cookies["session"]
    old.post("/api/logout")
    login(new, "creator1")
    replay = TestClient(app).post("/api/logout", headers={"Cookie": f"session={stale}"})
    assert replay.status_code == 204
    assert new.get("/api/me").status_code == 200


def test_logout_without_a_session_is_harmless(client, users):
    assert client.post("/api/logout").status_code == 204


def test_deleted_user_is_logged_out(client, users):
    login(client, "creator2")
    del users["creator2"]
    assert client.get("/api/me").status_code == 401


def test_roles_are_read_again_on_every_request(client, users):
    login(client, "creator1")
    users["creator1"]["is_approver"] = True  # e.g. an admin changed the role after login
    assert client.get("/api/me").json()["roles"] == ["creator", "approver"]


def test_cookie_holds_only_user_id_and_session_version_and_has_safe_flags(client, users):
    r = login(client, "lead1")
    payload = client.cookies["session"].split(".")[0]
    assert json.loads(base64.b64decode(payload)) == {"user_id": 4, "session_version": 0}
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie and "max-age=28800" in set_cookie


def test_hash_password_is_bcrypt():
    assert auth.hash_password("whatever").startswith("$2b$")


# --- Startup settings: checked in a fresh Python process, the way uvicorn imports the app ----------

def import_app(**env):
    code = ("import app.main as m; from starlette.middleware.sessions import SessionMiddleware; "
            "print([x.kwargs['https_only'] for x in m.app.user_middleware if x.cls is SessionMiddleware][0])")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, **env},
                          capture_output=True, text=True)


@pytest.mark.parametrize("secret", ["", "too-short"])
def test_app_refuses_to_start_without_a_proper_session_secret(secret):
    r = import_app(SESSION_SECRET=secret)
    assert r.returncode != 0
    assert "SESSION_SECRET must be set" in r.stderr


def test_cookie_is_https_only_in_production_only():
    # The last line is our print; the app's startup log line comes before it.
    assert import_app(APP_ENV="production").stdout.splitlines()[-1] == "True"
    assert import_app(APP_ENV="development").stdout.splitlines()[-1] == "False"
