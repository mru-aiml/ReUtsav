import pytest
from app.agents.context import ActorContext
from app.tools.food_matching import find_food_recipients
from app.tools.flower_matching import find_flower_recyclers
from app.tools.request_status import get_request_status

organizer = ActorContext("u1", frozenset({"ORGANIZER"}))

def test_valid_food_matching_returns_backend_only():
    records = [{"partnerId": "p1", "organizationName": "Verified NGO"}]
    result = find_food_recipients("food1", organizer, lambda _id, _actor: records)
    assert result["matches"] == records

def test_valid_flower_matching():
    result = find_flower_recyclers("flower1", organizer, lambda _id, _actor: [])
    assert result["matches"] == []

def test_no_matches_are_not_fabricated():
    assert find_food_recipients("f", organizer, lambda *_: [])["matches"] == []

def test_backend_failure_propagates_to_boundary():
    def fail(*_): raise RuntimeError("offline")
    with pytest.raises(RuntimeError): find_flower_recyclers("f", organizer, fail)

def test_unauthorized_matching_denied():
    with pytest.raises(PermissionError): find_food_recipients("f", ActorContext("n", frozenset({"NGO"})), lambda *_: [])

def test_missing_request():
    with pytest.raises(LookupError): get_request_status("missing", organizer, lambda *_: None)
