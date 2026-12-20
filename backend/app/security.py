"""Phase 1 security primitives for the ReUtsav API.

Provides Argon2id password hashing, opaque expiring/revocable sessions,
CSRF enforcement for cookie-based authentication, rate limiting and a
trusted actor context for AI tools. No secret values are logged.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Request, Response
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

SESSION_COOKIE = "ru_session"
CSRF_COOKIE = "ru_csrf"
CSRF_HEADER = "X-CSRF-Token"

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_samesite() -> str:
    value = os.getenv("REUTSAV_COOKIE_SAMESITE", "lax").strip().lower()
    return value if value in {"lax", "strict", "none"} else "lax"


COOKIE_SECURE = _env_bool("REUTSAV_COOKIE_SECURE", False)
COOKIE_SAMESITE = _env_samesite()
COOKIE_DOMAIN = os.getenv("REUTSAV_COOKIE_DOMAIN", "").strip() or None
SESSION_TTL = timedelta(minutes=int(os.getenv("REUTSAV_SESSION_TTL_MINUTES", "1440")))
IDLE_TTL = timedelta(minutes=int(os.getenv("REUTSAV_IDLE_TIMEOUT_MINUTES", "30")))
LOGIN_LIMIT = int(os.getenv("REUTSAV_LOGIN_LIMIT_PER_MIN", "10"))
REGISTER_LIMIT = int(os.getenv("REUTSAV_REGISTER_LIMIT_PER_MIN", "5"))
MUTATION_LIMIT = int(os.getenv("REUTSAV_MUTATION_LIMIT_PER_MIN", "60"))
RATE_WINDOW_SECONDS = 60.0


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
_password_hasher = PasswordHasher()
_DUMMY_HASH = _password_hasher.hash("not-a-real-demo-password")


def hash_password(password: str) -> str:
    """Return an Argon2id encoded hash. The password is never logged."""
    return _password_hasher.hash(password)


def verify_password(stored: str, password: str) -> tuple[bool, bool]:
    """Verify a password. Returns (is_valid, needs_upgrade).

    Legacy unsalted SHA-256 hashes are accepted once and flagged for transparent
    upgrade so existing demo/registered users are not silently locked out.
    """
    try:
        if stored.startswith("$argon2"):
            try:
                _password_hasher.verify(stored, password)
                needs_upgrade = _password_hasher.check_needs_rehash(stored)
                return True, needs_upgrade
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                return False, False
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(stored, legacy), True
    except Exception:  # defensive: never reveal verification internals
        logger.warning("Password verification failed unexpectedly")
        return False, False


def verify_dummy_password(password: str) -> None:
    """Equalise timing when an email does not exist; result is discarded."""
    try:
        _password_hasher.verify(_DUMMY_HASH, password)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Sessions and trusted actor context
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ActorContext:
    user_id: str
    roles: frozenset[str]

    def has_role(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


_lock = threading.Lock()
session_store: dict[str, dict[str, Any]] = {}
_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def issue_session(user_id: str, roles: tuple[str, ...] = ()) -> tuple[str, str]:
    """Create an opaque session token and its CSRF token."""
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    with _lock:
        session_store[token] = {
            "userId": user_id,
            "roles": tuple(roles),
            "csrfToken": csrf_token,
            "createdAt": now.isoformat(),
            "lastSeen": now.isoformat(),
            "expiresAt": (now + SESSION_TTL).isoformat(),
        }
    return token, csrf_token


def resolve_session(token: Optional[str]) -> Optional[dict[str, Any]]:
    """Resolve a token only if it is known, unexpired and not idle-timed-out."""
    if not token:
        return None
    now = datetime.now(timezone.utc)
    with _lock:
        session = session_store.get(token)
        if not session:
            return None
        expired = now >= datetime.fromisoformat(session["expiresAt"])
        idle = now - datetime.fromisoformat(session["lastSeen"]) > IDLE_TTL
        if expired or idle:
            session_store.pop(token, None)
            return None
        session["lastSeen"] = now.isoformat()
        return dict(session)


def revoke_session(token: Optional[str]) -> None:
    if token:
        with _lock:
            session_store.pop(token, None)


def csrf_matches(session: dict[str, Any], supplied: str) -> bool:
    expected = session.get("csrfToken", "")
    return bool(supplied) and hmac.compare_digest(str(expected), str(supplied))


def set_session_cookies(response: Response, token: str, csrf_token: str) -> None:
    common = dict(
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        domain=COOKIE_DOMAIN,
        path="/",
        max_age=int(SESSION_TTL.total_seconds()),
    )
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
    response.set_cookie(CSRF_COOKIE, csrf_token, httponly=False, **common)


def clear_session_cookies(response: Response) -> None:
    common = dict(secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE, domain=COOKIE_DOMAIN, path="/")
    response.delete_cookie(SESSION_COOKIE, **common)
    response.delete_cookie(CSRF_COOKIE, **common)


def credentials_from_request(request: Request) -> tuple[Optional[str], bool]:
    """Return (token, from_cookie). Bearer credentials take precedence."""
    authorization = request.headers.get("authorization", "")
    scheme, _, bearer = authorization.partition(" ")
    if scheme.lower() == "bearer" and bearer.strip():
        return bearer.strip(), False
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie, True
    return None, False


def rate_limit_for(request: Request) -> Optional[int]:
    """Return the per-minute limit for this request, or None when not limited."""
    method = request.method.upper()
    if method not in MUTATING_METHODS:
        return None
    path = request.url.path
    if path == "/api/v1/auth/login":
        return LOGIN_LIMIT
    if path == "/api/v1/auth/register":
        return REGISTER_LIMIT
    if path.startswith("/api/v1"):
        return MUTATION_LIMIT
    return None


def rate_bucket_for(request: Request) -> tuple[str, str]:
    path = request.url.path
    if path.startswith("/api/v1/auth/"):
        return (request.method.upper(), path)
    parts = [p for p in path.split("/") if p]
    grouped = "/" + "/".join(parts[:3]) if len(parts) >= 3 else path
    return (request.method.upper(), grouped)


def allow_rate_limited_request(bucket: tuple[str, str], limit: int) -> bool:
    now = time.monotonic()
    with _lock:
        window = _hits[bucket]
        while window and now - window[0] > RATE_WINDOW_SECONDS:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True


def reset_rate_limits() -> None:
    with _lock:
        _hits.clear()


class SecurityContextMiddleware:
    """Rate-limits requests and derives a trusted actor from verified sessions.

    The middleware never reads actor identity from request JSON. If the AI
    router is mounted later, it inherits ``request.state.actor_context``.
    """

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)

        limit = rate_limit_for(request)
        if limit is not None and not allow_rate_limited_request(rate_bucket_for(request), limit):
            response = JSONResponse(
                {"success": False, "error": {"code": "RATE_LIMITED", "message": "Too many requests. Please try again shortly."}},
                status_code=429,
            )
            await response(scope, receive, send)
            return

        token, from_cookie = credentials_from_request(request)
        session = resolve_session(token) if token else None
        if session is not None:
            request.state.session_token = token
            request.state.session = session
            request.state.from_cookie = from_cookie

            resolver = getattr(request.app.state, "reutsav_user_resolver", None)
            user = resolver(session["userId"]) if callable(resolver) else None
            if user:
                request.state.current_user = user
                request.state.actor_context = ActorContext(
                    str(user["userId"]), frozenset({str(user["role"])})
                )

            csrf_exempt = request.url.path in {"/api/v1/auth/login", "/api/v1/auth/register"}
            if from_cookie and request.method.upper() not in SAFE_METHODS and not csrf_exempt:
                supplied = request.headers.get(CSRF_HEADER, "")
                if not csrf_matches(session, supplied):
                    response = JSONResponse(
                        {"success": False, "error": {"code": "CSRF_FAILED", "message": "Invalid CSRF token"}},
                        status_code=403,
                    )
                    await response(scope, receive, send)
                    return

        await self.app(scope, receive, send)
