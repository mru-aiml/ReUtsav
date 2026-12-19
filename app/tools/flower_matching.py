from __future__ import annotations
from typing import Any, Callable
from app.agents.context import ActorContext

def find_flower_recyclers(flower_id: str, actor: ActorContext, service: Callable[[str, ActorContext], list[dict[str, Any]]]) -> dict[str, Any]:
    if not actor.user_id or not actor.has_role("ORGANIZER", "ADMIN"):
        raise PermissionError("An authenticated organizer is required to request flower matches")
    if not flower_id or len(flower_id) > 128:
        raise ValueError("A valid flower listing ID is required")
    return {"matches": service(flower_id, actor), "disclaimer": "Recommendations are not confirmed pickup commitments."}
