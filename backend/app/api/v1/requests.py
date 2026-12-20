"""Recovery request lifecycle endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, Query, Request

from app.api.deps import (
    ServiceContainer,
    get_current_user,
    get_pagination,
    get_request_id,
    get_services,
    make_next_token,
)
from app.schemas.request import ConfirmPickupIn, RequestIn, RequestPatch, SchedulePickupIn

router = APIRouter(prefix="/requests", tags=["Recovery Requests"])


@router.post("", status_code=201)
def create_request(
    payload: RequestIn,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.create(
        user,
        payload,
        header_idempotency_key=idempotency_key,
        correlation_id=get_request_id(request),
    )
    return {"success": True, "requestId": req["requestId"], "status": req["status"], "request": req}


@router.get("")
def list_requests(
    status: Optional[str] = Query(default=None),
    page: tuple[int, Optional[dict]] = Depends(get_pagination),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    limit, cursor = page
    items, last_key = services.requests.list(user, status=status, limit=limit, start_key=cursor)
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "nextToken": make_next_token(services, last_key),
    }


@router.get("/{request_id}")
def get_request(
    request_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.get(user, request_id)
    return {"success": True, **req}


@router.patch("/{request_id}")
def update_request_status(
    request_id: str,
    payload: RequestPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.transition(user, request_id, payload, correlation_id=get_request_id(request))
    return {"success": True, "status": req["status"], "request": req}


@router.post("/{request_id}/schedule-pickup")
def schedule_pickup(
    request_id: str,
    payload: SchedulePickupIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.schedule_pickup(user, request_id, payload, correlation_id=get_request_id(request))
    return {"success": True, "status": req["status"], "pickupTime": req["pickupTime"], "request": req}


@router.post("/{request_id}/confirm-pickup")
def confirm_pickup(
    request_id: str,
    request: Request,
    payload: Optional[ConfirmPickupIn] = None,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.confirm_handover(
        user,
        request_id,
        notes=payload.notes if payload and payload.notes else "",
        correlation_id=get_request_id(request),
    )
    return {"success": True, "status": req["status"], "confirmedBy": req["confirmedBy"], "request": req}


@router.post("/{request_id}/complete")
def complete_request(
    request_id: str,
    request: Request,
    payload: Optional[ConfirmPickupIn] = None,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    req = services.requests.confirm_handover(
        user,
        request_id,
        notes=payload.notes if payload and payload.notes else "",
        correlation_id=get_request_id(request),
    )
    return {"success": True, "status": req["status"], "confirmedBy": req["confirmedBy"], "request": req}
