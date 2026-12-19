"""Central Strands agent factory. No model or secret is initialized at import time."""
from __future__ import annotations

from app.agents.config import Settings
from app.agents.context import ActorContext
from app.agents.system_prompt import REUTSAV_AGENT_SYSTEM_PROMPT
from app.tools.listing_guidance import get_listing_guidance
from app.tools.listing_parser import parse_waste_listing
from app.tools.food_matching import find_food_recipients
from app.tools.flower_matching import find_flower_recyclers
from app.tools.request_status import get_request_status


class AgentUnavailable(RuntimeError):
    """Model provider is not configured or could not be initialized."""


def create_agent(actor: ActorContext, services: dict):
    """Create an actor-scoped agent; never store request identity globally."""
    settings = Settings.from_env(require_llm=True)
    try:
        from strands import Agent, tool
        from strands.models.openai import OpenAIModel
        model = OpenAIModel(
            client_args={"api_key": settings.groq_api_key, "base_url": settings.groq_base_url,
                         "timeout": settings.request_timeout_seconds, "max_retries": 2},
            model_id=settings.groq_model_id,
            params={"max_tokens": 1000, "temperature": 0.2},
        )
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
    except (ImportError, TypeError, ValueError) as exc:
        raise AgentUnavailable("The ReUtsav model could not be initialized. Check the Strands installation and provider configuration.") from exc
