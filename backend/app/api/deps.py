"""Centralized FastAPI dependencies: services, auth, CSRF, rate limiting, pagination."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from fastapi import Depends, Header, Query, Request

from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.pagination import decode_cursor, encode_cursor
from app.database.connection import DatabaseContainer
from app.services.audit import AuditService
from app.services.auth_service import AuthService
from app.services.flower_service import FlowerService
from app.services.food_service import FoodService
from app.services.impact_service import ImpactService
from app.services.matching_service import MatchingService
from app.services.notifications import NotificationService
from app.services.rate_limit import RateLimitService
from app.services.request_service import RequestService
from app.services.user_service import UserService
from app.services.wedding_service import WeddingService


@dataclass
class ServiceContainer:
    settings: Settings
    db: DatabaseContainer
    audit: AuditService
    notifications: NotificationService
    rate_limit: RateLimitService
    auth: AuthService
    users: UserService
    weddings: WeddingService
    food: FoodService
    flowers: FlowerService
    matching: MatchingService
    requests: RequestService
    impact: ImpactService


def build_services(settings: Settings, db: DatabaseContainer) -> ServiceContainer:
    audit = AuditService(db)
    notifications = NotificationService(db)
    rate_limit = RateLimitService(db, settings)
    auth = AuthService(db, settings, audit)
    users = UserService(db, audit, notifications)
    weddings = WeddingService(db, audit)
    food = FoodService(db, audit, notifications)
    flowers = FlowerService(db, audit)
    matching = MatchingService(db)
    requests = RequestService(db, audit, notifications)
    impact = ImpactService(db)
    return ServiceContainer(
        settings=settings,
        db=db,
        audit=audit,
        notifications=notifications,
        rate_limit=rate_limit,
        auth=auth,
        users=users,
        weddings=weddings,
        food=food,
        flowers=flowers,
        matching=matching,
        requests=requests,
        impact=impact,
    )


def get_services(request: Request) -> ServiceContainer:
    return request.app.state.services


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@dataclass
class AuthContext:
    user: dict[str, Any]
    session: dict[str, Any]
    via_cookie: bool


def get_auth_context(
    request: Request,
    services: ServiceContainer = Depends(get_services),
    authorization: Optional[str] = Header(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> AuthContext:
    """Authenticate via opaque DB session token (Bearer header OR HttpOnly cookie).

    Cookie-authenticated mutating requests MUST present a valid X-CSRF-Token header.
    Raw user IDs are NEVER accepted as Bearer tokens.
    """
    raw_token: Optional[str] = None
    via_cookie = False

    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            raise UnauthorizedError("Invalid Authorization header")
        raw_token = value.strip()
    else:
        cookie_token = request.cookies.get(services.settings.session_cookie_name)
        if cookie_token:
            raw_token = cookie_token.strip()
            via_cookie = True

    if not raw_token:
        raise UnauthorizedError("Please log in")

    user, session = services.auth.resolve_session(raw_token)

    if via_cookie and request.method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
        if not services.auth.verify_csrf(session, x_csrf_token):
            raise ForbiddenError("Invalid or missing CSRF token")

    services.rate_limit.check_api(f"usr:{user['userId']}")
    return AuthContext(user=user, session=session, via_cookie=via_cookie)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    return ctx.user


def get_pagination(
    services: ServiceContainer = Depends(get_services),
    limit: int = Query(default=20, ge=1, le=50),
    next_token: Optional[str] = Query(default=None, alias="nextToken"),
) -> tuple[int, Optional[dict[str, Any]]]:
    bounded = min(limit, services.settings.max_page_limit)
    cursor = decode_cursor(next_token, services.settings.cursor_signing_secret)
    return bounded, cursor


def make_next_token(services: ServiceContainer, last_key: Optional[dict[str, Any]]) -> Optional[str]:
    return encode_cursor(last_key, services.settings.cursor_signing_secret)
