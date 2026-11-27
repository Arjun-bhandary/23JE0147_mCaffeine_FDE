"""Every authorization rule lives here: who may see or do what. (Who you are is app/auth.py.)

These are plain functions of the user and the PO row, with no database or HTTP calls, so all the rules
can be read and tested in one place. Routes call check() after locking the PO row and before changing it.

403 means "you can see this PO, but this action isn't yours". 404 means "you can't see it", and is also
the answer when the PO doesn't exist, so ids can't be probed to learn which POs exist.
409 means "this action isn't possible in the PO's current status".

Order of checks (the first failing rule wins):
    approve / reject:  403 not an approver -> 404 not visible -> 403 own PO -> 409 not SUBMITTED
    edit / submit:     404 not visible -> 403 not the PO's creator -> 409 wrong status
(401 comes before all of these, in app/auth.py; 422 for bad input comes after, in the route.)
"""
from fastapi import HTTPException

from app.auth import User

NOT_FOUND = "PO not found."

# The brief's status table, as data: action -> (statuses it is allowed from, status it leads to).
TRANSITIONS = {
    "submit":  ({"DRAFT", "REJECTED"}, "SUBMITTED"),   # from REJECTED this is a resubmit
    "approve": ({"SUBMITTED"}, "APPROVED"),             # APPROVED is final: nothing leaves it
    "reject":  ({"SUBMITTED"}, "REJECTED"),
}
EDITABLE = {"DRAFT", "REJECTED"}                        # SUBMITTED and APPROVED are locked
ACTIONS = ("edit", "submit", "approve", "reject")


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


# --- Changing a PO --------------------------------------------------------------------------------

def check(action: str, user: User, po: dict | None) -> None:
    """Raise Denied unless `user` may do `action` ("edit", "submit", "approve", "reject") to `po` now.
    `po` is None if no PO has that id."""
    if action in ("approve", "reject"):
        verb = "approved" if action == "approve" else "rejected"
        if not user.is_approver:
            raise Denied(403, "Only approvers can approve or reject POs.")
        require_view(user, po)
        if po["created_by"] == user.id:  # whatever roles you have (lead1 is creator and approver)
            raise Denied(403, f"You can't {action} a PO you created.")
        if po["status"] not in TRANSITIONS[action][0]:
            raise Denied(409, f"Only a SUBMITTED PO can be {verb}; this one is {po['status']}.")
        return

    if action in ("edit", "submit"):
        require_view(user, po)
        if po["created_by"] != user.id or not user.is_creator:
            raise Denied(403, "Only the PO's creator can change or submit it.")
        allowed = EDITABLE if action == "edit" else TRANSITIONS["submit"][0]
        if po["status"] not in allowed:
            verb = "edited" if action == "edit" else "submitted"
            raise Denied(409, f"This PO is {po['status']}, so it can't be {verb}.")
        return

    raise ValueError(f"unknown action {action!r}")


def allowed_actions(user: User, po: dict) -> list[str]:
    """The actions check() would allow right now. The UI shows a button only for these, and since this
    calls check() itself, the buttons can never disagree with what the server enforces."""
    allowed = []
    for action in ACTIONS:
        try:
            check(action, user, po)
            allowed.append(action)
        except Denied:
            pass
    return allowed
