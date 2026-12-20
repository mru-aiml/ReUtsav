"""Application configuration with strict production guardrails."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "testing", "production"] = "development"
    app_name: str = "ReUtsav"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Storage backend: production strictly requires dynamodb.
    storage_backend: Literal["dynamodb", "local_json"] = "local_json"
    local_storage_path: str = ".local_data/reutsav_store.json"

    aws_region: str = "ap-south-1"
    dynamodb_table_prefix: str = "reutsav-dev-"
    dynamodb_endpoint_url: str = ""
    s3_bucket_name: str = ""

    # Session & cookie security
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_cookie_name: str = "ru_session"
    csrf_cookie_name: str = "ru_csrf"
    session_ttl_hours: int = Field(default=24, ge=1, le=720)
    cursor_signing_secret: str = "dev-only-cursor-secret-change-in-prod"

    # CORS allowlist (never wildcard with credentials)
    cors_allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5175,http://127.0.0.1:5175"
    )

    # DB-backed rate limiting
    rate_limit_enabled: bool = True
    rate_limit_login_max: int = Field(default=10, ge=1)
    rate_limit_login_window_seconds: int = Field(default=300, ge=10)
    rate_limit_register_max: int = Field(default=10, ge=1)
    rate_limit_register_window_seconds: int = Field(default=3600, ge=10)
    rate_limit_api_max: int = Field(default=120, ge=10)
    rate_limit_api_window_seconds: int = Field(default=60, ge=10)

    allow_demo_seed: bool = False

    # Pagination
    default_page_limit: int = Field(default=20, ge=1, le=50)
    max_page_limit: int = Field(default=50, ge=1, le=100)

    @property
    def allowed_origins(self) -> list[str]:
        origins = [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("Wildcard CORS origin '*' is forbidden with credentialed requests.")
        return origins

    @model_validator(mode="after")
    def enforce_production_guardrails(self) -> "Settings":
        # Validate CORS allowlist eagerly
        _ = self.allowed_origins
        if self.app_env == "production":
            if self.storage_backend != "dynamodb":
                raise ValueError(
                    "Production environment strictly requires STORAGE_BACKEND=dynamodb. "
                    "Local/in-memory fallbacks are forbidden."
                )
            if self.cursor_signing_secret == "dev-only-cursor-secret-change-in-prod" or len(
                self.cursor_signing_secret
            ) < 24:
                raise ValueError(
                    "Production requires a strong CURSOR_SIGNING_SECRET (>= 24 characters)."
                )
            if not self.cookie_secure:
                raise ValueError("Production requires COOKIE_SECURE=true.")
            if self.allow_demo_seed:
                raise ValueError("ALLOW_DEMO_SEED must be false in production.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
