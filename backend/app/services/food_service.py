"""FoodLoop service with strict human safety-review workflow."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.permissions import has_role, require_owner_or_admin, require_roles
from app.database.connection import DatabaseContainer
from app.database.repositories.base import VersionConflictError
from app.models.enums import is_food_eligible, normalize_city, normalize_food_recovery_mode
from app.schemas.listing import FoodIn, FoodPatch, FoodReviewIn
from app.services.audit import AuditService
from app.services.notifications import NotificationService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_food(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    out.setdefault("id", out["foodId"])
    out.setdefault("status", out.get("listingStatus", "AVAILABLE"))
    out.setdefault("quantityKg", out.get("quantityAvailable", 0))
    return out


class FoodService:
    def __init__(self, db: DatabaseContainer, audit: AuditService, notifier: NotificationService) -> None:
        self.db = db
        self.audit = audit
        self.notifier = notifier

    def create(self, actor: dict[str, Any], payload: FoodIn, correlation_id: str = "") -> dict[str, Any]:
        require_roles(actor, "ORGANIZER")
        wedding = self.db.weddings.get_by_id(payload.weddingId)
        if not wedding:
            raise NotFoundError("Wedding")
        if wedding["organizerId"] != actor["userId"]:
            raise ForbiddenError("You can only create listings for your own wedding")

        ts = _now()
        food_id = f"food_{uuid4().hex[:10]}"
        city_lower = normalize_city(payload.city)
        norm_mode = normalize_food_recovery_mode(payload.recoveryMode)

        # Conservative food safety: NEVER auto-certify food as eligible.
        # Record servingState so reviewers can distinguish untouched vs served/exposed food.
        item = {
            "foodId": food_id,
            "id": food_id,
            "organizerId": actor["userId"],
            "weddingId": payload.weddingId,
            "foodName": payload.foodName,
            "category": payload.category,
            "dietaryType": payload.dietaryType or ("NON_VEG" if payload.category == "NON_VEG" else "VEG"),
            "quantityTotal": float(payload.quantityAvailable or payload.quantityKg or 0),
            "quantityAvailable": float(payload.quantityAvailable or payload.quantityKg or 0),
            "quantityReserved": 0.0,
            "quantityKg": float(payload.quantityAvailable or payload.quantityKg or 0),
            "quantityUnit": payload.quantityUnit,
            "preparedAt": payload.preparedAt,
            "storageCondition": payload.storageCondition,
            "storageDetails": payload.storageDetails,
            "handlingDetails": (payload.handlingDetails or "").strip(),
            "servingState": payload.servingState,
            "allergens": payload.allergens,
            "recoveryMode": payload.recoveryMode,
            "canonicalRecoveryMode": norm_mode,
            "askingPrice": payload.askingPrice,
            "askingPriceMinor": int(payload.askingPriceMinor or 0),
            "currency": payload.currency,
            "pickupDeadline": payload.pickupDeadline,
            "city": payload.city,
            "cityLower": city_lower,
            "area": (payload.area or "").strip(),
            "imageKeys": payload.imageKeys,
            "safetyStatus": "PENDING_REVIEW",
            "reviewedBy": None,
            "reviewedAt": None,
            "reviewReason": "",
            "reviewChecklistRef": None,
            "listingStatus": "AVAILABLE",
            "status": "AVAILABLE",
            "statusDeadlineSort": f"AVAILABLE#{payload.pickupDeadline}",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }
        self.db.food.put_new(item)
        self.audit.record(
            actor_id=actor["userId"],
            action="FOOD_LISTING_CREATED",
            resource_type="FOOD",
            resource_id=food_id,
            metadata={
                "weddingId": payload.weddingId,
                "category": payload.category,
                "servingState": payload.servingState,
                "recoveryMode": norm_mode,
                "safetyStatus": "PENDING_REVIEW",
            },
            correlation_id=correlation_id,
        )
        return _format_food(item)

    def get(self, actor: dict[str, Any], food_id: str) -> dict[str, Any]:
        item = self.db.food.get_by_id(food_id)
        if not item:
            raise NotFoundError("Food listing")
        is_owner_or_admin = actor["userId"] == item["organizerId"] or has_role(actor, "ADMIN")
        if not is_owner_or_admin and not is_food_eligible(item.get("safetyStatus")):
            raise ForbiddenError("Unreviewed or ineligible food listings are not visible to partners")
        return _format_food(item)

    def list(
        self,
        actor: dict[str, Any],
        *,
        status: Optional[str] = None,
        safety_status: Optional[str] = None,
        city: Optional[str] = None,
        category: Optional[str] = None,
        recovery_mode: Optional[str] = None,
        pickup_before: Optional[str] = None,
        search: Optional[str] = None,
        sort: str = "newest",
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        role = actor["role"]
        if role == "ORGANIZER":
            raw_items, next_key = self.db.food.query_by_organizer(actor["userId"], limit=limit, start_key=start_key)
        elif role == "ADMIN":
            if safety_status:
                raw_items, next_key = self.db.food.query_by_index_eq(
                    "safetyStatus-createdAt-index", "safetyStatus", safety_status, limit=limit, start_key=start_key
                )
            elif city:
                raw_items, next_key = self.db.food.query_by_city_status(
                    normalize_city(city), status=status, limit=limit, start_key=start_key
                )
            else:
                # Admin default: merge pending review + eligible + rejected + needs_info via GSI (zero scan!)
                combined: list[dict[str, Any]] = []
                for ss in ("PENDING_REVIEW", "NEEDS_INFORMATION", "ELIGIBLE", "REJECTED", "EXPIRED"):
                    page, _ = self.db.food.query_by_index_eq(
                        "safetyStatus-createdAt-index", "safetyStatus", ss, limit=limit
                    )
                    combined.extend(page)
                combined.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
                raw_items, next_key = combined[:limit], None
        else:
            # Partners (NGO / RECYCLER) can ONLY ever see ELIGIBLE food listings
            raw_items, next_key = self.db.food.query_by_index_eq(
                "safetyStatus-createdAt-index", "safetyStatus", "ELIGIBLE", limit=limit, start_key=start_key
            )

        out: list[dict[str, Any]] = []
        norm_city = normalize_city(city) if city else None
        norm_mode = normalize_food_recovery_mode(recovery_mode) if recovery_mode else None
        q = (search or "").strip().lower()

        for item in raw_items:
            if role in ("NGO", "RECYCLER") and not is_food_eligible(item.get("safetyStatus")):
                continue
            if status and item.get("listingStatus") != status and item.get("status") != status:
                continue
            if safety_status and item.get("safetyStatus") != safety_status:
                continue
            if norm_city and item.get("cityLower") != norm_city:
                continue
            if category and item.get("category") != category and item.get("dietaryType") != category:
                continue
            if norm_mode and item.get("canonicalRecoveryMode") != norm_mode:
                continue
            if pickup_before and item.get("pickupDeadline", "") > pickup_before:
                continue
            if q and q not in item.get("foodName", "").lower():
                continue
            out.append(_format_food(item))

        if sort == "deadline":
            out.sort(key=lambda x: x.get("pickupDeadline", ""))
        elif sort == "quantity_desc":
            out.sort(key=lambda x: float(x.get("quantityAvailable", 0)), reverse=True)
        else:
            out.sort(key=lambda x: x.get("createdAt", ""), reverse=(sort != "oldest"))
        return out, next_key

    def update(self, actor: dict[str, Any], food_id: str, payload: FoodPatch, correlation_id: str = "") -> dict[str, Any]:
        item = self.db.food.get_by_id(food_id)
        if not item:
            raise NotFoundError("Food listing")
        require_owner_or_admin(actor, item["organizerId"], "food listing")
        if item.get("listingStatus") in ("COMPLETED", "CANCELLED"):
            raise ConflictError("INVALID_STATE", "Completed or cancelled listings cannot be edited")
        if float(item.get("quantityReserved", 0)) > 0:
            raise ConflictError("LISTING_RESERVED", "Cannot edit a listing with active reserved quantity")

        raw = payload.model_dump(exclude_none=True)
        if not raw:
            return _format_food(item)

        fields: dict[str, Any] = dict(raw)
        if "quantityAvailable" in fields or "quantityKg" in fields:
            qty = float(fields.get("quantityAvailable") or fields.get("quantityKg") or 0)
            fields["quantityAvailable"] = qty
            fields["quantityTotal"] = qty
            fields["quantityKg"] = qty
        if "storageDetails" in fields or "storageCondition" in fields:
            st = (fields.get("storageDetails") or fields.get("storageCondition") or "").strip()
            fields["storageDetails"] = st
            fields["storageCondition"] = st
        if "city" in fields:
            fields["city"] = fields["city"].strip()
            fields["cityLower"] = normalize_city(fields["city"])
        if "pickupDeadline" in fields:
            fields["statusDeadlineSort"] = f"{item['listingStatus']}#{fields['pickupDeadline']}"
        if "recoveryMode" in fields:
            norm = normalize_food_recovery_mode(fields["recoveryMode"])
            fields["canonicalRecoveryMode"] = norm
            if norm == "AFFORDABLE_RECOVERY":
                pm = fields.get("askingPriceMinor") or (
                    int(round(fields["askingPrice"] * 100)) if fields.get("askingPrice") else item.get("askingPriceMinor", 0)
                )
                if not pm or pm <= 0:
                    raise ConflictError("VALIDATION_ERROR", "Asking price is required for affordable recovery")
                fields["askingPriceMinor"] = int(pm)
                fields["askingPrice"] = pm / 100.0
            else:
                fields["askingPriceMinor"] = 0
                fields["askingPrice"] = None

        # Safety-critical edits reset an already-eligible food listing back to PENDING_REVIEW
        safety_sensitive = {"preparedAt", "storageCondition", "storageDetails", "handlingDetails", "servingState", "category"}
        if any(k in raw for k in safety_sensitive) and not has_role(actor, "ADMIN"):
            fields["safetyStatus"] = "PENDING_REVIEW"
            fields["reviewedBy"] = None
            fields["reviewedAt"] = None
            fields["reviewReason"] = "Reset for re-review after handling details changed"

        fields["updatedAt"] = _now()
        try:
            updated = self.db.food.update(food_id, fields, expected_version=int(item.get("version", 1)))
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Food listing was modified concurrently") from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="FOOD_LISTING_UPDATED",
            resource_type="FOOD",
            resource_id=food_id,
            metadata={"fields": list(raw.keys()), "resetToPending": "safetyStatus" in fields},
            correlation_id=correlation_id,
        )
        return _format_food(updated)

    def withdraw(self, actor: dict[str, Any], food_id: str, correlation_id: str = "") -> dict[str, Any]:
        item = self.db.food.get_by_id(food_id)
        if not item:
            raise NotFoundError("Food listing")
        require_owner_or_admin(actor, item["organizerId"], "food listing")
        if item.get("listingStatus") == "COMPLETED":
            raise ConflictError("INVALID_STATE", "Completed listings cannot be withdrawn")
        if float(item.get("quantityReserved", 0)) > 0:
            raise ConflictError("LISTING_RESERVED", "Cancel active recovery requests before withdrawing this listing")

        ts = _now()
        try:
            updated = self.db.food.update(
                food_id,
                {
                    "listingStatus": "CANCELLED",
                    "status": "CANCELLED",
                    "statusDeadlineSort": f"CANCELLED#{item.get('pickupDeadline', '')}",
                    "updatedAt": ts,
                },
                expected_version=int(item.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Food listing was modified concurrently") from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="FOOD_LISTING_WITHDRAWN",
            resource_type="FOOD",
            resource_id=food_id,
            correlation_id=correlation_id,
        )
        return _format_food(updated)

    def review_safety(
        self, actor: dict[str, Any], food_id: str, payload: FoodReviewIn, correlation_id: str = ""
    ) -> dict[str, Any]:
        require_roles(actor, "ADMIN")
        item = self.db.food.get_by_id(food_id)
        if not item:
            raise NotFoundError("Food listing")
        decision = payload.decision
        assert decision is not None

        # Conservative guardrail from foodsafety.md: SERVED or EXPOSED food cannot be marked ELIGIBLE
        if decision == "ELIGIBLE" and item.get("servingState") in ("SERVED", "EXPOSED"):
            raise ConflictError(
                "SAFETY_RULE_BLOCKED",
                "Served or exposed food cannot be marked eligible for redistribution",
            )
        if decision == "ELIGIBLE" and not (item.get("storageDetails") or item.get("storageCondition")):
            raise ConflictError(
                "SAFETY_RULE_BLOCKED",
                "Incomplete food handling details cannot be marked eligible",
            )

        ts = _now()
        try:
            updated = self.db.food.update(
                food_id,
                {
                    "safetyStatus": decision,
                    "reviewedBy": actor["userId"],
                    "reviewedAt": ts,
                    "reviewReason": (payload.reason or "").strip(),
                    "reviewChecklistRef": payload.checklistRef,
                    "updatedAt": ts,
                },
                expected_version=int(item.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Food listing was modified concurrently") from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="FOOD_SAFETY_REVIEWED",
            resource_type="FOOD",
            resource_id=food_id,
            metadata={
                "decision": decision,
                "reason": (payload.reason or "").strip(),
                "checklistRef": payload.checklistRef,
                "servingState": item.get("servingState"),
            },
            correlation_id=correlation_id,
        )
        self.notifier.emit(
            recipient_user_id=item["organizerId"],
            notif_type="FOOD_REVIEW_UPDATED",
            title=f"Food review: {decision.replace('_', ' ').title()}",
            message=f"{item['foodName']} was marked {decision} by a reviewer.",
            resource_type="FOOD",
            resource_id=food_id,
            metadata={"decision": decision},
        )
        return _format_food(updated)
