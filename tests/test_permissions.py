"""app/permissions.py: the whole user x status x action matrix, written out as the brief states it.

The expected table below is typed by hand from the brief, not computed from the code under test.
"200" means allowed; otherwise the status code check() refuses with.
"""
import pytest

from app.auth import User
from app.permissions import Denied, allowed_actions, can_view, check, require_creator, require_view

CREATOR1 = User(1, "creator1", True, False)
CREATOR2 = User(2, "creator2", True, False)
APPROVER1 = User(3, "approver1", False, True)
LEAD1 = User(4, "lead1", True, True)
USERS = {u.username: u for u in (CREATOR1, CREATOR2, APPROVER1, LEAD1)}
STATUSES = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"]
ACTIONS = ["edit", "submit", "approve", "reject"]

#   (who acts, whose PO): {status: (edit, submit, approve, reject)}
MATRIX = {
    ("creator1", "creator1"): {   # the creator on their own PO
        "DRAFT":     (200, 200, 403, 403),
        "SUBMITTED": (409, 409, 403, 403),
        "APPROVED":  (409, 409, 403, 403),
        "REJECTED":  (200, 200, 403, 403),
    },
    ("creator2", "creator1"): {   # another creator: can't see it at all; never an approver
        "DRAFT":     (404, 404, 403, 403),
        "SUBMITTED": (404, 404, 403, 403),
        "APPROVED":  (404, 404, 403, 403),
        "REJECTED":  (404, 404, 403, 403),
    },
    ("approver1", "creator1"): {  # an approver: no drafts, never edits, decides only SUBMITTED
        "DRAFT":     (404, 404, 404, 404),
        "SUBMITTED": (403, 403, 200, 200),
        "APPROVED":  (403, 403, 409, 409),
        "REJECTED":  (403, 403, 409, 409),
    },
    ("lead1", "creator1"): {      # creator + approver, on someone else's PO: acts as an approver
        "DRAFT":     (404, 404, 404, 404),
        "SUBMITTED": (403, 403, 200, 200),
        "APPROVED":  (403, 403, 409, 409),
        "REJECTED":  (403, 403, 409, 409),
    },
    ("lead1", "lead1"): {         # creator + approver, on their OWN PO: may never decide it
        "DRAFT":     (200, 200, 403, 403),
        "SUBMITTED": (409, 409, 403, 403),
        "APPROVED":  (409, 409, 403, 403),
        "REJECTED":  (200, 200, 403, 403),
    },
    ("approver1", "lead1"): {     # approver1 decides lead1's PO normally
        "DRAFT":     (404, 404, 404, 404),
        "SUBMITTED": (403, 403, 200, 200),
        "APPROVED":  (403, 403, 409, 409),
        "REJECTED":  (403, 403, 409, 409),
    },
}

CASES = [
    (actor, owner, status, action, codes[ACTIONS.index(action)])
    for (actor, owner), by_status in MATRIX.items()
    for status, codes in by_status.items()
    for action in ACTIONS
]


def outcome(user, po, action) -> int:
    try:
        check(action, user, po)
        return 200
    except Denied as refused:
        return refused.status_code


@pytest.mark.parametrize("actor, owner, status, action, expected", CASES)
def test_matrix(actor, owner, status, action, expected):
    po = {"created_by": USERS[owner].id, "status": status}
    assert outcome(USERS[actor], po, action) == expected


@pytest.mark.parametrize("actor, owner, status", [(a, o, s) for (a, o), rows in MATRIX.items() for s in rows])
def test_allowed_actions_match_the_matrix(actor, owner, status):
    """The UI's buttons come from allowed_actions(), so they must be exactly the 200s above."""
    po = {"created_by": USERS[owner].id, "status": status}
    expected = [a for a, code in zip(ACTIONS, MATRIX[(actor, owner)][status]) if code == 200]
    assert allowed_actions(USERS[actor], po) == expected


@pytest.mark.parametrize("user, expected", [
    (CREATOR1, (404, 404, 403, 403)),    # non-approver: 403 on approve/reject even for a missing PO
    (APPROVER1, (404, 404, 404, 404)),
    (LEAD1, (404, 404, 404, 404)),
])
def test_a_po_that_doesnt_exist(user, expected):
    assert tuple(outcome(user, None, a) for a in ACTIONS) == expected


def test_lead1_is_told_why_they_cant_approve_their_own_po():
    with pytest.raises(Denied) as refused:
        check("approve", LEAD1, {"created_by": LEAD1.id, "status": "SUBMITTED"})
    assert refused.value.detail == "You can't approve a PO you created."


def test_approved_is_final():
    approved = {"created_by": CREATOR1.id, "status": "APPROVED"}
    for user in USERS.values():
        assert allowed_actions(user, approved) == []


# --- Seeing and creating (Phase 2) ----------------------------------------------------------------

@pytest.mark.parametrize("status", STATUSES)
def test_creators_see_their_own_pos_in_every_status(status):
    assert can_view(CREATOR1, {"created_by": 1, "status": status})
    assert not can_view(CREATOR2, {"created_by": 1, "status": status})


def test_approvers_see_everyone_s_pos_except_drafts():
    for approver in (APPROVER1, LEAD1):
        assert not can_view(approver, {"created_by": 1, "status": "DRAFT"})
        for status in ("SUBMITTED", "APPROVED", "REJECTED"):
            assert can_view(approver, {"created_by": 1, "status": status})


def test_require_view_gives_the_same_404_for_missing_and_invisible():
    for user, po in [(CREATOR2, {"created_by": 1, "status": "DRAFT"}), (CREATOR1, None)]:
        with pytest.raises(Denied) as refused:
            require_view(user, po)
        assert (refused.value.status_code, refused.value.detail) == (404, "PO not found.")


def test_only_creators_may_upload():
    with pytest.raises(Denied) as refused:
        require_creator(APPROVER1)
    assert refused.value.status_code == 403
    for user in (CREATOR1, CREATOR2, LEAD1):
        require_creator(user)
