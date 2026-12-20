"""Optional FastAPI integration for the ReUtsav AI module."""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.agents.config import Settings
from app.agents.context import ActorContext
from app.agents.reutsav_agent import AgentUnavailable, create_agent
from app.agents.schemas import AgentResponse, ChatRequest, ParseListingRequest, RecommendationRequest
from app.tools.flower_matching import find_flower_recyclers
from app.tools.food_matching import find_food_recipients
from app.tools.listing_parser import parse_waste_listing

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/agent", tags=["agent"])
_hits: dict[str, deque[float]] = defaultdict(deque)

class ErrorEnvelope(BaseModel):
    success: bool = False
    error: dict[str, str]

def _actor(request: Request) -> ActorContext:
    actor = getattr(request.state, "actor_context", None)
    # Trust only middleware-populated context derived from verified credentials.
    # Duck-typing allows the backend's equivalent ActorContext without importing
    # the backend package from the AI module.
    if actor and getattr(actor, "user_id", None) and callable(getattr(actor, "has_role", None)):
        return actor
    raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Authentication is required"})

def _rate_limit(request: Request, actor: ActorContext):
    settings = Settings.from_env()
    now = time.monotonic()
    window = _hits[actor.user_id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= settings.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail={"code": "RATE_LIMITED", "message": "Please wait before trying again"})
    window.append(now)

def _services(request: Request) -> dict[str, Any]:
    return getattr(request.app.state, "reutsav_ai_services", {}) or {}

@router.post("/parse-listing", response_model=AgentResponse)
def parse_listing(body: ParseListingRequest, request: Request):
    actor = _actor(request)
    if not actor.has_role("ORGANIZER", "ADMIN"):
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "Organizer access is required"})
    _rate_limit(request, actor)
    try:
        parsed = parse_waste_listing(body.text, body.listingType)
        return AgentResponse(draft=parsed, requiresUserConfirmation=True, message="Draft prepared for your review. Missing fields remain unknown.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "VALIDATION_ERROR", "message": str(exc)}) from exc

@router.post("/recommendations", response_model=AgentResponse)
def recommendations(body: RecommendationRequest, request: Request):
    actor = _actor(request)
    if not actor.has_role("ORGANIZER", "ADMIN"):
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "Organizer access is required"})
    _rate_limit(request, actor)
    services = _services(request)
    key, fn = ("find_food_matches", find_food_recipients) if body.listingType.value == "FOOD" else ("find_flower_matches", find_flower_recyclers)
    service = services.get(key)
    if not callable(service):
        raise HTTPException(status_code=503, detail={"code": "BACKEND_UNAVAILABLE", "message": "Partner matching is not configured"})
    try:
        result = fn(body.listingId, actor, service)
        return AgentResponse(matches=result["matches"], message=result["disclaimer"])
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": str(exc)}) from exc
    except Exception as exc:
        logger.warning("Recommendation backend failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail={"code": "BACKEND_UNAVAILABLE", "message": "Recommendations are temporarily unavailable"}) from exc

@router.post("/chat", response_model=AgentResponse)
def chat(body: ChatRequest, request: Request):
    actor = _actor(request)
    _rate_limit(request, actor)
    try:
        agent = create_agent(actor, _services(request))
        result = agent(body.message)
        return AgentResponse(message=str(result))
    except AgentUnavailable as exc:
        logger.warning("Agent unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail={"code": "MODEL_UNAVAILABLE", "message": "The assistant is temporarily unavailable"}) from exc
    except Exception as exc:
        # Avoid logging prompt, exception text or credentials.
        logger.warning("Agent request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail={"code": "AGENT_ERROR", "message": "The assistant could not complete this request"}) from exc
