"""Wedding management endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request

from app.api.deps import (
    ServiceContainer,
    get_current_user,
    get_pagination,
    get_request_id,
    get_services,
    make_next_token,
)
from app.schemas.wedding import WeddingIn, WeddingPatch

router = APIRouter(prefix="/weddings", tags=["Weddings"])


@router.post("", status_code=201)
def create_wedding(
    payload: WeddingIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    w = services.weddings.create(user, payload, correlation_id=get_request_id(request))
    return {"success": True, **w}


@router.get("")
def list_weddings(
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.weddings.list_mine(user, limit=limit, start_key=cursor)
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.get("/{wedding_id}")
def get_wedding(
    wedding_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    w = services.weddings.get(user, wedding_id)
    return {"success": True, **w}


@router.patch("/{wedding_id}")
def update_wedding(
    wedding_id: str,
    payload: WeddingPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    w = services.weddings.update(user, wedding_id, payload, correlation_id=get_request_id(request))
    return {"success": True, **w}


@router.delete("/{wedding_id}")
def archive_wedding(
    wedding_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    w = services.weddings.archive(user, wedding_id, correlation_id=get_request_id(request))
    return {"success": True, "status": w["status"], "weddingId": wedding_id}
