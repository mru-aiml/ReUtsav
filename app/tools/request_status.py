from __future__ import annotations
from typing import Any, Callable
from app.agents.context import ActorContext

_EXPLANATIONS = {
    "PENDING": "The request is waiting for the listing owner or partner to respond.",
    "ACCEPTED": "The request was accepted. Confirm collection arrangements through ReUtsav.",
    "REJECTED": "The request was declined. The AI cannot reverse this decision.",
    "COMPLETED": "The backend records the recovery as completed.",
}

def get_request_status(request_id: str, actor: ActorContext, service: Callable[[str, ActorContext], dict[str, Any]]) -> dict[str, Any]:
    if not actor.user_id or not actor.roles:
        raise PermissionError("Authentication is required to view request status")
    if not request_id or len(request_id) > 128:
        raise ValueError("A valid request ID is required")
    record = service(request_id, actor)  # Backend must enforce participant/admin access.
    if record is None:
        raise LookupError("Request was not found or is not available to this account")
    status = str(record.get("status", "")).upper()
    return {"request": record, "explanation": _EXPLANATIONS.get(status, "Check the request details in ReUtsav for the latest next step.")}
