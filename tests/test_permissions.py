"""app/permissions.py: the visibility and creator rules (Phase 2)."""
import pytest

from app.auth import User
from app.permissions import Denied, can_view, require_creator, require_view

CREATOR1 = User(1, "creator1", True, False)
CREATOR2 = User(2, "creator2", True, False)
APPROVER1 = User(3, "approver1", False, True)
LEAD1 = User(4, "lead1", True, True)
STATUSES = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"]


def po(created_by, status):
    return {"created_by": created_by, "status": status}


@pytest.mark.parametrize("status", STATUSES)
def test_creators_see_their_own_pos_in_every_status(status):
    assert can_view(CREATOR1, po(1, status))
    assert can_view(LEAD1, po(4, status))


@pytest.mark.parametrize("status", STATUSES)
def test_a_creator_never_sees_another_creators_po(status):
    assert not can_view(CREATOR2, po(1, status))


def test_approvers_see_everyone_s_pos_except_drafts():
    for approver in (APPROVER1, LEAD1):
        assert not can_view(approver, po(1, "DRAFT"))
        for status in ("SUBMITTED", "APPROVED", "REJECTED"):
            assert can_view(approver, po(1, status))


@pytest.mark.parametrize("user, the_po", [
    (CREATOR2, po(1, "DRAFT")),     # someone else's PO
    (APPROVER1, po(1, "DRAFT")),    # a draft, even for an approver
    (CREATOR1, None),               # doesn't exist
])
def test_require_view_is_404_for_invisible_or_missing(user, the_po):
    with pytest.raises(Denied) as refused:
        require_view(user, the_po)
    assert refused.value.status_code == 404
    assert refused.value.detail == "PO not found."  # same message either way: ids can't be probed


def test_only_creators_may_upload():
    with pytest.raises(Denied) as refused:
        require_creator(APPROVER1)
    assert refused.value.status_code == 403
    for user in (CREATOR1, CREATOR2, LEAD1):
        require_creator(user)  # no exception
