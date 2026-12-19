"""Configuration for the ReUtsav AI service. Secrets are never logged."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    groq_api_key: str | None
    groq_model_id: str | None
    groq_base_url: str
    app_env: str
    request_timeout_seconds: float
    rate_limit_per_minute: int

    @classmethod
    def from_env(cls, *, require_llm: bool = False) -> "Settings":
        load_dotenv()
        key = os.getenv("GROQ_API_KEY", "").strip() or None
        model = os.getenv("GROQ_MODEL_ID", "").strip() or None
        if require_llm and not key:
            raise RuntimeError("GROQ_API_KEY is required to initialize the ReUtsav model")
        if require_llm and not model:
            raise RuntimeError("GROQ_MODEL_ID is required to initialize the ReUtsav model")
        try:
            timeout = float(os.getenv("AGENT_TIMEOUT_SECONDS", "20"))
            limit = int(os.getenv("AGENT_RATE_LIMIT_PER_MINUTE", "30"))
        except ValueError as exc:
            raise RuntimeError("Agent timeout and rate limit settings must be numeric") from exc
        if timeout <= 0 or limit <= 0:
            raise RuntimeError("Agent timeout and rate limit settings must be positive")
        return cls(key, model, os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip(), os.getenv("APP_ENV", "development"), timeout, limit)
