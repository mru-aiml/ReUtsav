"""User profile, organization/partner management, and admin verification service."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.permissions import has_role, public_user, require_owner_or_admin, require_roles
from app.database.connection import DatabaseContainer
from app.database.repositories.base import VersionConflictError
from app.models.enums import normalize_city, normalize_contamination
from app.schemas.auth import (
    AccountStatusPatch,
    OrganizationIn,
    OrganizationPatch,
    OrganizationVerifyPatch,
    ProfileUpdateIn,
)
from app.services.audit import AuditService
from app.services.notifications import NotificationService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _public_org(org: dict[str, Any], include_contact: bool = False) -> dict[str, Any]:
    out = dict(org)
    if not include_contact:
        out.pop("contactPhone", None)
        out.pop("contactEmail", None)
        out.pop("verificationNotes", None)
    return out


class UserService:
    def __init__(self, db: DatabaseContainer, audit: AuditService, notifier: NotificationService) -> None:
        self.db = db
        self.audit = audit
        self.notifier = notifier

    def update_profile(self, user: dict[str, Any], payload: ProfileUpdateIn, correlation_id: str = "") -> dict[str, Any]:
        fields: dict[str, Any] = {"updatedAt": _now()}
        if payload.name is not None:
            fields["name"] = payload.name.strip()
        if payload.city is not None:
            fields["city"] = payload.city.strip()
        if payload.phone is not None:
            fields["phone"] = payload.phone.strip()
        try:
            updated = self.db.users.update(user["userId"], fields, expected_version=int(user.get("version", 1)))
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Profile was updated concurrently. Retry.") from exc
        self.audit.record(
            actor_id=user["userId"],
            action="PROFILE_UPDATED",
            resource_type="USER",
            resource_id=user["userId"],
            metadata={"fields": [k for k in fields if k != "updatedAt"]},
            correlation_id=correlation_id,
        )
        return public_user(updated, include_private=True)

    def list_verified_partners(
        self,
        actor: dict[str, Any],
        org_type: Optional[str] = None,
        city: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Query verified partner organizations via GSI (zero scans)."""
        city_lower = normalize_city(city) if city else None
        types = [org_type] if org_type in ("NGO", "RECYCLER") else ["NGO", "RECYCLER"]
        include_contact = has_role(actor, "ADMIN")
        results: list[dict[str, Any]] = []
        for t in types:
            orgs, _ = self.db.organizations.list_by_type(
                t,
                verification_status="VERIFIED",
                city_lower=city_lower,
                limit=limit,
            )
            for org in orgs:
                results.append(
                    {
                        # Frontend User-compat fields
                        "userId": org["ownerUserId"],
                        "name": org["organizationName"],
                        "role": org["organizationType"],
                        "city": org["city"],
                        "verified": True,
                        "verificationStatus": "VERIFIED",
                        "accepts": org.get("supportedCategories", []),
                        "distanceKm": org.get("distanceKm"),
                        # Canonical org fields
                        **_public_org(org, include_contact=include_contact),
                    }
                )
        return results[:limit]

    def list_users_for_admin(self, actor: dict[str, Any], limit: int = 50, start_key: Optional[dict[str, Any]] = None):
        require_roles(actor, "ADMIN")
        items, next_key = self.db.users.list_all_for_admin(limit=limit, start_key=start_key)
        return [public_user(u, include_private=True) for u in items if u.get("role") != "ORGANIZER"], next_key

    def toggle_or_set_verify_user(
        self,
        actor: dict[str, Any],
        target_user_id: str,
        explicit_status: Optional[str] = None,
        reason: Optional[str] = None,
        correlation_id: str = "",
    ) -> dict[str, Any]:
        require_roles(actor, "ADMIN")
        target = self.db.users.get_by_id(target_user_id)
        if not target:
            raise NotFoundError("User")
        cur_verified = target.get("verificationStatus") == "VERIFIED" or bool(target.get("verified"))
        if explicit_status:
            new_status = explicit_status
        else:
            new_status = "PENDING" if cur_verified else "VERIFIED"
        ts = _now()
        try:
            updated = self.db.users.update(
                target_user_id,
                {
                    "verificationStatus": new_status,
                    "verified": new_status == "VERIFIED",
                    "updatedAt": ts,
                },
                expected_version=int(target.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "User modified concurrently") from exc

        org_id = target.get("organizationId")
        if org_id:
            org = self.db.organizations.get_by_id(org_id)
            if org:
                self._sync_org_verification(actor, org, new_status, reason or "", ts, correlation_id)

        self.audit.record(
            actor_id=actor["userId"],
            action="PARTNER_VERIFICATION_UPDATED",
            resource_type="USER",
            resource_id=target_user_id,
            metadata={"newStatus": new_status, "reason": reason or ""},
            correlation_id=correlation_id,
        )
        self.notifier.emit(
            recipient_user_id=target_user_id,
            notif_type="PARTNER_VERIFICATION_UPDATED",
            title="Verification status updated",
            message=f"Your partner verification status is now {new_status}.",
            resource_type="USER",
            resource_id=target_user_id,
        )
        return public_user(updated, include_private=True)

    def set_account_status(
        self, actor: dict[str, Any], target_user_id: str, payload: AccountStatusPatch, correlation_id: str = ""
    ) -> dict[str, Any]:
        require_roles(actor, "ADMIN")
        target = self.db.users.get_by_id(target_user_id)
        if not target:
            raise NotFoundError("User")
        if target_user_id == actor["userId"] and payload.accountStatus == "SUSPENDED":
            raise ForbiddenError("Admins cannot suspend their own account")
        ts = _now()
        try:
            updated = self.db.users.update(
                target_user_id,
                {"accountStatus": payload.accountStatus, "updatedAt": ts},
                expected_version=int(target.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "User modified concurrently") from exc
        if payload.accountStatus == "SUSPENDED":
            self.db.sessions.revoke_all_for_user(target_user_id, ts)
        self.audit.record(
            actor_id=actor["userId"],
            action="USER_ACCOUNT_STATUS_UPDATED",
            resource_type="USER",
            resource_id=target_user_id,
            metadata={"accountStatus": payload.accountStatus, "reason": payload.reason or ""},
            correlation_id=correlation_id,
        )
        return public_user(updated, include_private=True)

    # ---------- Organizations ----------
    def create_organization(self, actor: dict[str, Any], payload: OrganizationIn, correlation_id: str = "") -> dict[str, Any]:
        require_roles(actor, "NGO", "RECYCLER", "ADMIN")
        if actor["role"] in ("NGO", "RECYCLER") and actor["role"] != payload.organizationType:
            raise ForbiddenError("Organization type must match your account role")
        existing = self.db.organizations.get_by_owner(actor["userId"])
        if existing and not has_role(actor, "ADMIN"):
            raise ConflictError("DUPLICATE", "You already have a registered organization profile")

        ts = _now()
        org_id = f"org_{uuid4().hex[:10]}"
        city_lower = normalize_city(payload.city)
        areas = sorted({normalize_city(a) for a in (payload.serviceAreas or [payload.city]) if a.strip()})
        org = {
            "organizationId": org_id,
            "ownerUserId": actor["userId"],
            "organizationName": payload.organizationName.strip(),
            "organizationType": payload.organizationType,
            "city": payload.city.strip(),
            "cityLower": city_lower,
            "address": payload.address.strip(),
            "serviceAreas": areas,
            "contactEmail": (payload.contactEmail or actor["email"]).strip().lower(),
            "contactPhone": (payload.contactPhone or actor.get("phone") or "").strip(),
            "verificationStatus": "PENDING",
            "verificationCitySort": f"PENDING#{city_lower}#{org_id}",
            "verificationNotes": "",
            "supportedCategories": [c.strip().upper() for c in payload.supportedCategories if c.strip()],
            "acceptedConditions": [c.strip().upper() for c in payload.acceptedConditions if c.strip()],
            "acceptedContamination": normalize_contamination(payload.acceptedContamination),
            "minCapacityKg": float(payload.minCapacityKg),
            "maxCapacityKg": float(payload.maxCapacityKg),
            "supportsDonation": payload.supportsDonation,
            "supportsCommercial": payload.supportsCommercial,
            "distanceKm": float(payload.distanceKm) if payload.distanceKm is not None else 5.0,
            "pickupHours": (payload.pickupHours or "").strip(),
            "operationalNotes": (payload.operationalNotes or "").strip(),
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }
        self.db.organizations.put_new(org)
        try:
            self.db.users.update(
                actor["userId"],
                {
                    "organizationId": org_id,
                    "organizationName": org["organizationName"],
                    "accepts": org["supportedCategories"],
                    "updatedAt": ts,
                },
                expected_version=int(actor.get("version", 1)),
            )
        except VersionConflictError:
            pass
        self.audit.record(
            actor_id=actor["userId"],
            action="ORGANIZATION_CREATED",
            resource_type="ORGANIZATION",
            resource_id=org_id,
            metadata={"organizationType": org["organizationType"], "city": org["city"]},
            correlation_id=correlation_id,
        )
        return _public_org(org, include_contact=True)

    def get_organization(self, actor: dict[str, Any], org_id: str) -> dict[str, Any]:
        org = self.db.organizations.get_by_id(org_id)
        if not org:
            raise NotFoundError("Organization")
        is_privileged = actor["userId"] == org["ownerUserId"] or has_role(actor, "ADMIN")
        if org["verificationStatus"] != "VERIFIED" and not is_privileged:
            raise ForbiddenError("Organization profile is not publicly available")
        return _public_org(org, include_contact=is_privileged)

    def list_organizations(
        self,
        actor: dict[str, Any],
        org_type: Optional[str] = None,
        verification_status: Optional[str] = None,
        city: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        is_admin = has_role(actor, "ADMIN")
        eff_ver = verification_status if is_admin else "VERIFIED"
        city_lower = normalize_city(city) if city else None
        types = [org_type] if org_type in ("NGO", "RECYCLER") else ["NGO", "RECYCLER"]
        out: list[dict[str, Any]] = []
        for t in types:
            items, _ = self.db.organizations.list_by_type(
                t,
                verification_status=eff_ver,
                city_lower=city_lower,
                limit=limit,
            )
            out.extend(_public_org(o, include_contact=is_admin) for o in items)
        return out[:limit]

    def update_organization(
        self, actor: dict[str, Any], org_id: str, payload: OrganizationPatch, correlation_id: str = ""
    ) -> dict[str, Any]:
        org = self.db.organizations.get_by_id(org_id)
        if not org:
            raise NotFoundError("Organization")
        require_owner_or_admin(actor, org["ownerUserId"], "organization")
        raw = payload.model_dump(exclude_none=True)
        if not raw:
            return _public_org(org, include_contact=True)
        fields: dict[str, Any] = dict(raw)
        if "city" in fields:
            fields["city"] = fields["city"].strip()
            fields["cityLower"] = normalize_city(fields["city"])
            fields["verificationCitySort"] = f"{org['verificationStatus']}#{fields['cityLower']}#{org_id}"
        if "serviceAreas" in fields:
            fields["serviceAreas"] = sorted({normalize_city(a) for a in fields["serviceAreas"] if a.strip()})
        if "supportedCategories" in fields:
            fields["supportedCategories"] = [c.strip().upper() for c in fields["supportedCategories"] if c.strip()]
        if "acceptedConditions" in fields:
            fields["acceptedConditions"] = [c.strip().upper() for c in fields["acceptedConditions"] if c.strip()]
        if "acceptedContamination" in fields:
            fields["acceptedContamination"] = normalize_contamination(fields["acceptedContamination"])
        min_c = fields.get("minCapacityKg", org.get("minCapacityKg", 1.0))
        max_c = fields.get("maxCapacityKg", org.get("maxCapacityKg", 100.0))
        if min_c > max_c:
            raise ConflictError("VALIDATION_ERROR", "minCapacityKg cannot exceed maxCapacityKg")
        fields["updatedAt"] = _now()
        try:
            updated = self.db.organizations.update(org_id, fields, expected_version=int(org.get("version", 1)))
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Organization modified concurrently") from exc
        self.audit.record(
            actor_id=actor["userId"],
            action="ORGANIZATION_UPDATED",
            resource_type="ORGANIZATION",
            resource_id=org_id,
            metadata={"fields": list(raw.keys())},
            correlation_id=correlation_id,
        )
        return _public_org(updated, include_contact=True)

    def verify_organization(
        self, actor: dict[str, Any], org_id: str, payload: OrganizationVerifyPatch, correlation_id: str = ""
    ) -> dict[str, Any]:
        require_roles(actor, "ADMIN")
        org = self.db.organizations.get_by_id(org_id)
        if not org:
            raise NotFoundError("Organization")
        ts = _now()
        updated = self._sync_org_verification(
            actor, org, payload.verificationStatus, payload.verificationNotes or "", ts, correlation_id
        )
        owner = self.db.users.get_by_id(org["ownerUserId"])
        if owner:
            try:
                self.db.users.update(
                    owner["userId"],
                    {
                        "verificationStatus": payload.verificationStatus,
                        "verified": payload.verificationStatus == "VERIFIED",
                        "updatedAt": ts,
                    },
                    expected_version=int(owner.get("version", 1)),
                )
            except VersionConflictError:
                pass
        self.notifier.emit(
            recipient_user_id=org["ownerUserId"],
            notif_type="PARTNER_VERIFICATION_UPDATED",
            title="Organization verification updated",
            message=f"{org['organizationName']} verification status is now {payload.verificationStatus}.",
            resource_type="ORGANIZATION",
            resource_id=org_id,
        )
        return _public_org(updated, include_contact=True)

    def _sync_org_verification(
        self, actor: dict[str, Any], org: dict[str, Any], new_status: str, notes: str, ts: str, correlation_id: str
    ) -> dict[str, Any]:
        city_lower = org.get("cityLower") or normalize_city(org.get("city", ""))
        try:
            updated = self.db.organizations.update(
                org["organizationId"],
                {
                    "verificationStatus": new_status,
                    "verificationCitySort": f"{new_status}#{city_lower}#{org['organizationId']}",
                    "verificationNotes": notes,
                    "verifiedBy": actor["userId"],
                    "verifiedAt": ts,
                    "updatedAt": ts,
                },
                expected_version=int(org.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Organization modified concurrently") from exc
        self.audit.record(
            actor_id=actor["userId"],
            action="ORGANIZATION_VERIFICATION_UPDATED",
            resource_type="ORGANIZATION",
            resource_id=org["organizationId"],
            metadata={"newStatus": new_status, "notes": notes},
            correlation_id=correlation_id,
        )
        return updated
