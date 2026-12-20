"""Admin-only audit log browsing endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends

from app.api.deps import (
    ServiceContainer,
    get_current_user,
    get_pagination,
    get_services,
    make_next_token,
)
from app.core.permissions import require_roles

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("/entities/{entity_id}")
def list_entity_audit(
    entity_id: str,
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    require_roles(user, "ADMIN")
    limit, cursor = page
    items, last_key = services.audit.list_for_entity(entity_id, limit=limit, start_key=cursor)
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.get("/types/{resource_type}")
def list_type_audit(
    resource_type: str,
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    require_roles(user, "ADMIN")
    limit, cursor = page
    items, last_key = services.audit.list_by_type(resource_type.upper(), limit=limit, start_key=cursor)
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }
