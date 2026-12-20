"""FlowerLoop endpoints with contamination tracking and filtering."""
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
from app.schemas.listing import FlowerIn, FlowerPatch

router = APIRouter(prefix="/flowers", tags=["FlowerLoop"])


@router.post("", status_code=201)
def create_flower(
    payload: FlowerIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.flowers.create(user, payload, correlation_id=get_request_id(request))
    return {
        "success": True,
        "flowerId": item["flowerId"],
        "id": item["flowerId"],
        "status": item["listingStatus"],
        "item": item,
        "message": "Flower listing created successfully",
    }


@router.get("")
def list_flowers(
    status: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    flowerType: Optional[str] = Query(default=None),
    condition: Optional[str] = Query(default=None),
    recoveryMode: Optional[str] = Query(default=None),
    pickupBefore: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|oldest|deadline|quantity_desc)$"),
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.flowers.list(
        user,
        status=status,
        city=city,
        flower_type=flowerType,
        condition=condition,
        recovery_mode=recoveryMode,
        pickup_before=pickupBefore,
        search=search,
        sort=sort,
        limit=limit,
        start_key=cursor,
    )
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.get("/{flower_id}")
def get_flower(
    flower_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.flowers.get(user, flower_id)
    return {"success": True, **item}


@router.patch("/{flower_id}")
def update_flower(
    flower_id: str,
    payload: FlowerPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.flowers.update(user, flower_id, payload, correlation_id=get_request_id(request))
    return {"success": True, **item}


@router.delete("/{flower_id}")
def withdraw_flower(
    flower_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.flowers.withdraw(user, flower_id, correlation_id=get_request_id(request))
    return {"success": True, "flowerId": flower_id, "status": item["listingStatus"]}
