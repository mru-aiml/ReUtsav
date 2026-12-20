"""Authenticated AI listing-extraction endpoint (Phase 3 MVP).

Read-only: produces an editable draft. It never writes a listing, approves food,
accepts a request, or confirms a collection.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request

from app.ai.errors import (
    AIConfigurationError,
    AIInvalidOutputError,
    AITimeoutError,
    AIUnavailableError,
)
from app.api.deps import ServiceContainer, get_current_user, get_request_id, get_services
from app.core.errors import ForbiddenError
from app.schemas.agent import AgentParseIn

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["AI Assistant"])

AI_PARSE_MAX_PER_WINDOW = 10
AI_PARSE_WINDOW_SECONDS = 60


def _get_extract_service():
    """Import lazily so Phase 2 still starts if optional AI deps are unavailable."""
    from app.ai.service import parse_listing_with_ai
    return parse_listing_with_ai


@router.post("/parse-listing")
def parse_listing(
    payload: AgentParseIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    if user.get("role") not in ("ORGANIZER", "ADMIN"):
        raise ForbiddenError("Organizer access is required to use the listing assistant")

    services.rate_limit.check(
        "agent_parse", user["userId"], AI_PARSE_MAX_PER_WINDOW, AI_PARSE_WINDOW_SECONDS
    )

    try:
        result = _get_extract_service()(payload.text, payload.listingType)
    except (AIConfigurationError, AIInvalidOutputError, AITimeoutError, AIUnavailableError):
        raise
    except Exception as exc:
        logger.warning("AI parse endpoint failed (%s)", type(exc).__name__)
        raise AIUnavailableError() from exc

    return {"success": True, **result, "requestId": get_request_id(request)}
