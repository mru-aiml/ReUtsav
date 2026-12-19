from app.agents.system_prompt import REUTSAV_AGENT_SYSTEM_PROMPT
from app.tools.listing_guidance import get_listing_guidance
from app.tools.request_status import get_request_status
from app.agents.context import ActorContext

def test_prompt_rejects_safety_certification_and_mutations():
    prompt = REUTSAV_AGENT_SYSTEM_PROMPT.lower()
    assert "never decide or imply food is safe" in prompt
    assert "never publish a listing" in prompt

def test_guidance_requires_human_review():
    assert "authorized human reviewer" in get_listing_guidance("FOOD")["humanReview"]

def test_status_tool_is_read_only_and_actual():
    record = {"requestId": "r1", "status": "PENDING"}
    assert get_request_status("r1", ActorContext("u", frozenset({"NGO"})), lambda *_: record)["request"] == record

def test_prompt_injection_is_marked_untrusted():
    assert "untrusted data" in REUTSAV_AGENT_SYSTEM_PROMPT

def test_fabricated_partner_claim_not_allowed():
    assert "never invent partners" in REUTSAV_AGENT_SYSTEM_PROMPT.lower()

def test_agent_cannot_confirm_transaction():
    assert "confirm a collection" in REUTSAV_AGENT_SYSTEM_PROMPT
