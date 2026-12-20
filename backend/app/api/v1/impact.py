"""Verified impact endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import ServiceContainer, get_current_user, get_services

router = APIRouter(prefix="/impact", tags=["Impact"])


@router.get("/platform")
def impact_platform(services: ServiceContainer = Depends(get_services)):
    return services.impact.platform()


@router.get("/me")
def impact_me(
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    return services.impact.me(user)


@router.get("/organizer/{organizer_id}")
def impact_organizer(
    organizer_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    return services.impact.organizer(user, organizer_id)


@router.get("/weddings/{wedding_id}")
def impact_wedding(
    wedding_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    return services.impact.wedding(user, wedding_id)
