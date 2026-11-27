"""Authentication: who is calling? Login, logout, /api/me, and the current_user dependency (401).

What a logged-in user may do (authorization) is decided in app/permissions.py, not here.

The session is Starlette's SessionMiddleware: a cookie signed with SESSION_SECRET that holds only the
user id and the user's session_version. The user's row, including roles, is read from the database on
every request, so a role change applies at once and a deleted user is logged out. Logout adds 1 to
session_version, so every cookie issued before (on any device, including copies) stops working.
"""
import logging
from dataclasses import dataclass

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app import db

log = logging.getLogger("app.auth")
router = APIRouter(prefix="/api")

BAD_LOGIN = "Wrong username or password."  # same message for an unknown user and a wrong password
NOT_LOGGED_IN = "Please log in."

# bcrypt only uses the first 72 bytes of a password, and bcrypt 5 raises an error for longer ones.
MAX_PASSWORD_BYTES = 72

# Checked against when the username doesn't exist, so that case costs the same bcrypt time as a wrong
# password and response timing doesn't reveal which usernames exist.
_DUMMY_HASH = bcrypt.hashpw(b"no user has this password", bcrypt.gensalt())


@dataclass(frozen=True)
class User:
    id: int
    username: str
    is_creator: bool
    is_approver: bool

    def to_json(self) -> dict:
        roles = [name for name, has in (("creator", self.is_creator), ("approver", self.is_approver)) if has]
        return {"id": self.id, "username": self.username, "roles": roles}


# --- Passwords ------------------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """bcrypt hash with a fresh random salt, e.g. '$2b$12$...'."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def password_matches(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


# --- Database access (tests replace these three with an in-memory table) --------------------------

def load_user_by_username(username: str) -> dict | None:
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, username, password_hash, is_creator, is_approver, session_version"
            " FROM users WHERE username = %s",
            (username,),
        ).fetchone()


def load_user_by_id(user_id: int) -> dict | None:
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, username, is_creator, is_approver, session_version FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()


def end_all_sessions(user_id: int, session_version: int) -> bool:
    """Invalidate every cookie this user has; False if the cookie was already stale. The version
    condition means a stale cookie can't be used to log the user out of their newer sessions."""
    with db.connect() as conn:
        cur = conn.execute(
            "UPDATE users SET session_version = session_version + 1 WHERE id = %s AND session_version = %s",
            (user_id, session_version),
        )
        return cur.rowcount == 1


def user_from_row(row: dict) -> User:
    return User(row["id"], row["username"], row["is_creator"], row["is_approver"])


def session_ids(request: Request) -> tuple[int, int] | None:
    """(user_id, session_version) from the cookie, or None. A missing, expired or tampered cookie all
    arrive here as an empty session: SessionMiddleware drops any cookie whose signature or age fails."""
    user_id = request.session.get("user_id")
    version = request.session.get("session_version")
    if isinstance(user_id, int) and isinstance(version, int):
        return user_id, version
    return None


# --- The dependency every protected route uses ----------------------------------------------------

def current_user(request: Request) -> User:
    """The logged-in user, or 401."""
    ids = session_ids(request)
    if ids is None:
        raise HTTPException(status_code=401, detail=NOT_LOGGED_IN)
    user_id, version = ids
    row = load_user_by_id(user_id)
    if row is None or row["session_version"] != version:  # user deleted, or logged out since
        request.session.clear()
        raise HTTPException(status_code=401, detail=NOT_LOGGED_IN)
    request.state.user_id = row["id"]  # for the request log line (app/main.py)
    return user_from_row(row)


# --- Routes ---------------------------------------------------------------------------------------

class LoginBody(BaseModel):
    # Optional on purpose: we check them ourselves and answer with our own message.
    username: str | None = None
    password: str | None = None


@router.post("/login")
def login(request: Request, body: LoginBody | None = None):
    body = body or LoginBody()
    username = (body.username or "").strip().lower()
    password = body.password or ""
    if not username or not password:
        raise HTTPException(status_code=422, detail="Enter your username and password.")
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise HTTPException(status_code=401, detail=BAD_LOGIN)

    row = load_user_by_username(username)
    if row is None:
        bcrypt.checkpw(password.encode(), _DUMMY_HASH)  # spend the same time as a real check
        log.info("Login failed: unknown username")
        raise HTTPException(status_code=401, detail=BAD_LOGIN)
    if not password_matches(password, row["password_hash"]):
        log.info("Login failed: wrong password for user %s", row["id"])
        raise HTTPException(status_code=401, detail=BAD_LOGIN)

    request.session.clear()
    request.session["user_id"] = row["id"]  # the cookie holds these two numbers and nothing else
    request.session["session_version"] = row["session_version"]
    request.state.user_id = row["id"]
    log.info("Login: user %s", row["id"])
    return user_from_row(row).to_json()


@router.post("/logout", status_code=204)
def logout(request: Request):
    ids = session_ids(request)
    if ids is not None:
        request.state.user_id = ids[0]
        if end_all_sessions(*ids):
            log.info("Logout: user %s, all sessions ended", ids[0])
        else:
            log.info("Logout with an already-ended session for user %s; nothing changed", ids[0])
    request.session.clear()  # SessionMiddleware then tells the browser to delete the cookie
    return Response(status_code=204)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user.to_json()
