"""Every authorization rule lives here: who may see or do what. (Who you are is app/auth.py.)

These are plain functions of the user and the PO row, with no database or HTTP calls, so all the rules
can be read and tested in one place. Phase 3 adds the workflow rules (edit, submit, approve, reject).

403 means "you can see this PO, but this action isn't yours". 404 means "you can't see it", and is also
the answer when the PO doesn't exist, so ids can't be probed to learn which POs exist.
"""
from fastapi import HTTPException

from app.auth import User

NOT_FOUND = "PO not found."


class Denied(HTTPException):
    """A refused request. FastAPI answers it like any HTTPException: {"error": message}."""


# --- Seeing a PO ----------------------------------------------------------------------------------

def can_view(user: User, po: dict) -> bool:
    """You see your own POs in any status. Approvers also see everyone's POs except DRAFTs."""
    return po["created_by"] == user.id or (user.is_approver and po["status"] != "DRAFT")


def visible_sql(user: User) -> tuple[str, tuple]:
    """The same rule as can_view(), as a WHERE clause for lists (table alias `po`). Keep them in step."""
    return "(po.created_by = %s OR (%s AND po.status <> 'DRAFT'))", (user.id, user.is_approver)


def require_view(user: User, po: dict | None) -> None:
    if po is None or not can_view(user, po):
        raise Denied(404, NOT_FOUND)


# --- Creating a PO --------------------------------------------------------------------------------

def require_creator(user: User) -> None:
    if not user.is_creator:
        raise Denied(403, "Only creators can upload POs.")
