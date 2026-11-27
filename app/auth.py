"""Authentication: who is calling? Login, logout, /api/me, and the current_user dependency (401).

What a logged-in user may do (authorization) is decided in app/permissions.py, not here.

The session is Starlette's SessionMiddleware: a cookie signed with SESSION_SECRET that holds only the
user id. Nothing else is trusted from the cookie. The user's row, including roles, is read from the
database on every request, so a role change applies at once and a deleted user is logged out.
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


# --- Database lookups (tests replace these two with an in-memory table) ---------------------------

def load_user_by_username(username: str) -> dict | None:
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, username, password_hash, is_creator, is_approver FROM users WHERE username = %s",
            (username,),
        ).fetchone()


def load_user_by_id(user_id: int) -> dict | None:
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, username, is_creator, is_approver FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()


def user_from_row(row: dict) -> User:
    return User(row["id"], row["username"], row["is_creator"], row["is_approver"])


# --- The dependency every protected route uses ----------------------------------------------------

def current_user(request: Request) -> User:
    """The logged-in user, or 401. A missing, expired or tampered cookie all arrive here as an empty
    session: SessionMiddleware drops any cookie whose signature or age doesn't check out."""
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        raise HTTPException(status_code=401, detail=NOT_LOGGED_IN)
    row = load_user_by_id(user_id)
    if row is None:  # the user was deleted after logging in
        request.session.clear()
        raise HTTPException(status_code=401, detail=NOT_LOGGED_IN)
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
    request.session["user_id"] = row["id"]  # the only thing the cookie holds
    log.info("Login: user %s", row["id"])
    return user_from_row(row).to_json()


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()  # SessionMiddleware then tells the browser to delete the cookie
    return Response(status_code=204)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user.to_json()
