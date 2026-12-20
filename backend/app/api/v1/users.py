"""User profile, partner directory, and admin verification endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import (
    ServiceContainer,
    get_current_user,
    get_pagination,
    get_request_id,
    get_services,
    make_next_token,
)
from app.core.permissions import public_user
from app.schemas.auth import AccountStatusPatch, ProfileUpdateIn, VerifyUserPatch

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"success": True, "user": public_user(user, include_private=True)}


@router.patch("/me")
def update_me(
    payload: ProfileUpdateIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    updated = services.users.update_profile(user, payload, correlation_id=get_request_id(request))
    return {"success": True, "user": updated}


@router.get("/partners")
def list_partners(
    role: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=50),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    partners = services.users.list_verified_partners(user, org_type=role, city=city, limit=limit)
    return {"success": True, "partners": partners, "count": len(partners)}


@router.get("")
def list_users_admin(
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.users.list_users_for_admin(user, limit=limit, start_key=cursor)
    return {
        "success": True,
        "users": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.patch("/{user_id}/verify")
def verify_user(
    user_id: str,
    request: Request,
    payload: Optional[VerifyUserPatch] = None,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    updated = services.users.toggle_or_set_verify_user(
        user,
        user_id,
        explicit_status=payload.verificationStatus if payload else None,
        reason=payload.reason if payload else None,
        correlation_id=get_request_id(request),
    )
    return {"success": True, "user": updated}


@router.patch("/{user_id}/status")
def set_account_status(
    user_id: str,
    payload: AccountStatusPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    updated = services.users.set_account_status(user, user_id, payload, correlation_id=get_request_id(request))
    return {"success": True, "user": updated}
