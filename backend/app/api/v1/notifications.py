"""In-app notification endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    ServiceContainer,
    get_current_user,
    get_pagination,
    get_services,
    make_next_token,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.notifications.list_for_user(user["userId"], limit=limit, start_key=cursor)
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.post("/mark-read")
def mark_notification_read(
    sortKey: str = Query(..., min_length=1),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.notifications.mark_read(user["userId"], sortKey)
    return {"success": True, "notification": item}
