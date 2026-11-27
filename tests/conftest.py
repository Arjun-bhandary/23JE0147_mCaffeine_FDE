"""Runs before any test module imports the app.

Unit tests must never touch a real database, real storage or real secrets. These values are set before
app.config loads .env, and python-dotenv never overrides a variable that is already set, so whatever is
in .env is ignored for them.
"""
import os

os.environ["DATABASE_URL"] = ""
os.environ["SESSION_SECRET"] = "test-only-session-secret-" + "x" * 32
os.environ["APP_ENV"] = "development"
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""
os.environ["STORAGE_BUCKET"] = ""

import bcrypt  # noqa: E402  (after the environment is set)
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, db  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "correct horse battery staple"


@pytest.fixture(autouse=True)
def close_db_pool_after_each_test():
    """Tests point DATABASE_URL at different places; don't let one test's pool leak into the next."""
    yield
    db.close_pool()


def make_row(user_id, username, is_creator, is_approver):
    # rounds=4 keeps the tests fast; checkpw works with any cost.
    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()
    return {"id": user_id, "username": username, "password_hash": password_hash,
            "is_creator": is_creator, "is_approver": is_approver, "session_version": 0}


@pytest.fixture
def users(monkeypatch):
    """The four demo users in memory, replacing the three database functions in app.auth."""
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
