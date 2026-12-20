"""FoodLoop endpoints with safety review and filtering."""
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
from app.schemas.listing import FoodIn, FoodPatch, FoodReviewIn

router = APIRouter(prefix="/food", tags=["FoodLoop"])


@router.post("", status_code=201)
def create_food(
    payload: FoodIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.food.create(user, payload, correlation_id=get_request_id(request))
    return {
        "success": True,
        "foodId": item["foodId"],
        "id": item["foodId"],
        "status": item["listingStatus"],
        "safetyStatus": item["safetyStatus"],
        "item": item,
        "message": "Food listing created and queued for human safety review",
    }


@router.get("")
def list_food(
    status: Optional[str] = Query(default=None),
    safetyStatus: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    recoveryMode: Optional[str] = Query(default=None),
    pickupBefore: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|oldest|deadline|quantity_desc)$"),
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.food.list(
        user,
        status=status,
        safety_status=safetyStatus,
        city=city,
        category=category,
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


@router.get("/{food_id}")
def get_food(
    food_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.food.get(user, food_id)
    return {"success": True, **item}


@router.patch("/{food_id}")
def update_food(
    food_id: str,
    payload: FoodPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.food.update(user, food_id, payload, correlation_id=get_request_id(request))
    return {"success": True, **item}


@router.delete("/{food_id}")
def withdraw_food(
    food_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.food.withdraw(user, food_id, correlation_id=get_request_id(request))
    return {"success": True, "foodId": food_id, "status": item["listingStatus"]}


@router.post("/{food_id}/safety-review")
def review_food_safety(
    food_id: str,
    payload: FoodReviewIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    item = services.food.review_safety(user, food_id, payload, correlation_id=get_request_id(request))
    return {
        "success": True,
        "foodId": food_id,
        "safetyStatus": item["safetyStatus"],
        "reviewedBy": item["reviewedBy"],
        "reviewedAt": item["reviewedAt"],
        "reviewReason": item["reviewReason"],
    }
