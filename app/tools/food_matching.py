from __future__ import annotations
from typing import Any, Callable
from app.agents.context import ActorContext

def find_food_recipients(food_id: str, actor: ActorContext, service: Callable[[str, ActorContext], list[dict[str, Any]]]) -> dict[str, Any]:
    if not actor.user_id or not actor.has_role("ORGANIZER", "ADMIN"):
        raise PermissionError("An authenticated organizer is required to request food matches")
    if not food_id or len(food_id) > 128:
        raise ValueError("A valid food listing ID is required")
    # Backend service owns listing access, eligibility and verified partner filters.
    return {"matches": service(food_id, actor), "disclaimer": "Recommendations are not confirmed pickup commitments."}
