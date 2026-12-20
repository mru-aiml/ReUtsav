"""Persistent DB-backed fixed-window rate limiter."""
from __future__ import annotations

import time

from app.core.config import Settings
from app.core.errors import RateLimitError
from app.core.security import hash_ip
from app.database.connection import DatabaseContainer


class RateLimitService:
    def __init__(self, db: DatabaseContainer, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def check(self, scope: str, identifier: str, max_requests: int, window_seconds: int) -> None:
        if not self.settings.rate_limit_enabled:
            return
        window_bucket = int(time.time()) // window_seconds
        safe_id = hash_ip(identifier, self.settings.cursor_signing_secret)
        bucket_key = f"{scope}#{safe_id}#{window_bucket}"
        allowed, _count = self.db.rate_limits.increment_and_check(
            bucket_key=bucket_key,
            window_seconds=window_seconds,
            max_requests=max_requests,
        )
        if not allowed:
            raise RateLimitError(
                f"Too many {scope} attempts. Please retry later.",
                retry_after=window_seconds,
            )

    def check_login(self, ip: str, email: str) -> None:
        self.check("login_ip", ip, self.settings.rate_limit_login_max * 3, self.settings.rate_limit_login_window_seconds)
        self.check("login_acct", email.strip().lower(), self.settings.rate_limit_login_max, self.settings.rate_limit_login_window_seconds)

    def check_register(self, ip: str) -> None:
        self.check("register_ip", ip, self.settings.rate_limit_register_max, self.settings.rate_limit_register_window_seconds)

    def check_api(self, actor_key: str) -> None:
        self.check("api", actor_key, self.settings.rate_limit_api_max, self.settings.rate_limit_api_window_seconds)
