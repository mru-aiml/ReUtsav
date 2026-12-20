"""Deterministic matching endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import ServiceContainer, get_current_user, get_services

router = APIRouter(prefix="/matching", tags=["Matching"])


@router.post("/food/{food_id}")
def match_food(
    food_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    return services.matching.match_food(user, food_id)


@router.post("/flowers/{flower_id}")
def match_flowers(
    flower_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    return services.matching.match_flowers(user, flower_id)
