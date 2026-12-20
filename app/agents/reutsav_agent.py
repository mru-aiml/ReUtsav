"""Central Strands agent factory. No model or secret is initialized at import time."""
from __future__ import annotations

from typing import Any

from .config import Settings
from .context import ActorContext
from .system_prompt import LISTING_EXTRACTION_SYSTEM_PROMPT, REUTSAV_AGENT_SYSTEM_PROMPT
from ..tools.listing_guidance import get_listing_guidance
from ..tools.listing_parser import parse_waste_listing
from ..tools.food_matching import find_food_recipients
from ..tools.flower_matching import find_flower_recyclers
from ..tools.request_status import get_request_status


class AgentUnavailable(RuntimeError):
    """Model provider is not configured or could not be initialized."""


def _build_model(settings: Settings, *, max_tokens: int = 1000) -> Any:
    """Build the existing Strands OpenAI-compatible Groq model. No second SDK framework."""
    try:
        from strands.models.openai import OpenAIModel
        return OpenAIModel(
            client_args={
                "api_key": settings.groq_api_key,
                "base_url": settings.groq_base_url,
                "timeout": settings.request_timeout_seconds,
                "max_retries": 2,
            },
            model_id=settings.groq_model_id,
            params={"max_tokens": max_tokens, "temperature": 0.2},
        )
    except (ImportError, TypeError, ValueError) as exc:
        raise AgentUnavailable(
            "The ReUtsav model could not be initialized. Check the Strands installation and provider configuration."
        ) from exc


def create_agent(actor: ActorContext, services: dict):
    """Create an actor-scoped agent; never store request identity globally."""
    settings = Settings.from_env(require_llm=True)
    try:
        from strands import Agent, tool
        model = _build_model(settings)
        parse_tool = tool(parse_waste_listing)
        guidance_tool = tool(get_listing_guidance)
        tools = [parse_tool, guidance_tool]
        food_service = services.get("find_food_matches")
        flower_service = services.get("find_flower_matches")
        status_service = services.get("get_request_status")
        if food_service:
            def food_matches(food_id: str):
                return find_food_recipients(food_id, actor, food_service)
            tools.append(tool(food_matches))
        if flower_service:
            def flower_matches(flower_id: str):
                return find_flower_recyclers(flower_id, actor, flower_service)
            tools.append(tool(flower_matches))
        if status_service:
            def request_status(request_id: str):
                return get_request_status(request_id, actor, status_service)
            tools.append(tool(request_status))
        return Agent(model=model, system_prompt=REUTSAV_AGENT_SYSTEM_PROMPT, tools=tools)
    except AgentUnavailable:
        raise
    except (ImportError, TypeError, ValueError) as exc:
        raise AgentUnavailable(
            "The ReUtsav model could not be initialized. Check the Strands installation and provider configuration."
        ) from exc


def create_extraction_agent(settings: Settings | None = None) -> Any:
    """Create a tool-free Strands agent dedicated to structured listing extraction."""
    cfg = settings or Settings.from_env(require_llm=True)
    try:
        from strands import Agent
    except ImportError as exc:
        raise AgentUnavailable("Strands is not installed") from exc
    model = _build_model(cfg, max_tokens=1600)
    return Agent(
        model=model,
        system_prompt=LISTING_EXTRACTION_SYSTEM_PROMPT,
        tools=[],
        callback_handler=None,
    )
