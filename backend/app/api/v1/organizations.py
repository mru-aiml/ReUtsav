"""Organization / partner endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import ServiceContainer, get_current_user, get_request_id, get_services
from app.schemas.auth import OrganizationIn, OrganizationPatch, OrganizationVerifyPatch

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", status_code=201)
def create_org(
    payload: OrganizationIn,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    org = services.users.create_organization(user, payload, correlation_id=get_request_id(request))
    return {"success": True, "organization": org}


@router.get("")
def list_orgs(
    organizationType: Optional[str] = Query(default=None),
    verificationStatus: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=50),
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    orgs = services.users.list_organizations(
        user,
        org_type=organizationType,
        verification_status=verificationStatus,
        city=city,
        limit=limit,
    )
    return {"success": True, "items": orgs, "count": len(orgs)}


@router.get("/{org_id}")
def get_org(
    org_id: str,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    org = services.users.get_organization(user, org_id)
    return {"success": True, "organization": org}


@router.patch("/{org_id}")
def update_org(
    org_id: str,
    payload: OrganizationPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    org = services.users.update_organization(user, org_id, payload, correlation_id=get_request_id(request))
    return {"success": True, "organization": org}


@router.patch("/{org_id}/verify")
def verify_org(
    org_id: str,
    payload: OrganizationVerifyPatch,
    request: Request,
    user: dict = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
):
    org = services.users.verify_organization(user, org_id, payload, correlation_id=get_request_id(request))
    return {"success": True, "organization": org}
