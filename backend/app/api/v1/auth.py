"""Authentication endpoints with HttpOnly session cookie + CSRF token + rate limiting."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import (
    AuthContext,
    ServiceContainer,
    get_auth_context,
    get_client_ip,
    get_request_id,
    get_services,
)
from app.schemas.auth import LoginIn, RegisterIn

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, services: ServiceContainer, raw_token: str, raw_csrf: str) -> None:
    max_age = services.settings.session_ttl_hours * 3600
    response.set_cookie(
        key=services.settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=services.settings.cookie_secure,
        samesite=services.settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=services.settings.csrf_cookie_name,
        value=raw_csrf,
        httponly=False,  # readable by frontend to echo in X-CSRF-Token header
        secure=services.settings.cookie_secure,
        samesite=services.settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response, services: ServiceContainer) -> None:
    response.delete_cookie(key=services.settings.session_cookie_name, path="/")
    response.delete_cookie(key=services.settings.csrf_cookie_name, path="/")


@router.post("/register", status_code=201)
def register(
    payload: RegisterIn,
    request: Request,
    response: Response,
    services: ServiceContainer = Depends(get_services),
):
    ip = get_client_ip(request)
    services.rate_limit.check_register(ip)
    res = services.auth.register(
        payload,
        user_agent=request.headers.get("user-agent", ""),
        ip=ip,
        correlation_id=get_request_id(request),
    )
    _set_auth_cookies(response, services, res["token"], res["csrfToken"])
    return res


@router.post("/login")
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    services: ServiceContainer = Depends(get_services),
):
    ip = get_client_ip(request)
    services.rate_limit.check_login(ip, payload.email)
    res = services.auth.login(
        payload,
        user_agent=request.headers.get("user-agent", ""),
        ip=ip,
        correlation_id=get_request_id(request),
    )
    _set_auth_cookies(response, services, res["token"], res["csrfToken"])
    return res


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    services: ServiceContainer = Depends(get_services),
):
    services.auth.logout(ctx.session, correlation_id=get_request_id(request))
    _clear_auth_cookies(response, services)
    return {"success": True, "message": "Logged out"}


@router.post("/logout-all")
def logout_all(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    services: ServiceContainer = Depends(get_services),
):
    count = services.auth.logout_all(ctx.user["userId"], correlation_id=get_request_id(request))
    _clear_auth_cookies(response, services)
    return {"success": True, "revokedSessions": count}
