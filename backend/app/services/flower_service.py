"""FlowerLoop service with explicit contamination tracking."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.permissions import require_owner_or_admin, require_roles
from app.database.connection import DatabaseContainer
from app.database.repositories.base import VersionConflictError
from app.models.enums import normalize_city, normalize_contamination
from app.schemas.listing import FlowerIn, FlowerPatch
from app.services.audit import AuditService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_flower(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    out.setdefault("id", out["flowerId"])
    out.setdefault("status", out.get("listingStatus", "AVAILABLE"))
    out.setdefault("quantityKg", out.get("quantityAvailable", 0))
    return out


class FlowerService:
    def __init__(self, db: DatabaseContainer, audit: AuditService) -> None:
        self.db = db
        self.audit = audit

    def create(self, actor: dict[str, Any], payload: FlowerIn, correlation_id: str = "") -> dict[str, Any]:
        require_roles(actor, "ORGANIZER")
        wedding = self.db.weddings.get_by_id(payload.weddingId)
        if not wedding:
            raise NotFoundError("Wedding")
        if wedding["organizerId"] != actor["userId"]:
            raise ForbiddenError("You can only create listings for your own wedding")

        ts = _now()
        flower_id = f"flower_{uuid4().hex[:10]}"
        city_lower = normalize_city(payload.city)
        contam_list = normalize_contamination(payload.contamination)
        qty = float(payload.quantityAvailable or payload.quantityKg or 0)

        item = {
            "flowerId": flower_id,
            "id": flower_id,
            "organizerId": actor["userId"],
            "weddingId": payload.weddingId,
            "flowerType": payload.flowerType,
            "flowerTypeLower": payload.flowerType.strip().lower(),
            "quantityTotal": qty,
            "quantityAvailable": qty,
            "quantityReserved": 0.0,
            "quantityKg": qty,
            "quantityUnit": payload.quantityUnit,
            "condition": payload.condition,
            "contamination": contam_list,
            "hasPlastic": "PLASTIC" in contam_list,
            "hasWire": "WIRE" in contam_list,
            "hasFoam": "FOAM" in contam_list,
            "otherContamination": (payload.otherContamination or "").strip(),
            "contaminationNotes": (payload.contaminationNotes or "").strip(),
            "recoveryMode": payload.recoveryMode,
            "askingPrice": payload.askingPrice,
            "askingPriceMinor": int(payload.askingPriceMinor or 0),
            "currency": payload.currency,
            "pickupDeadline": payload.pickupDeadline,
            "city": payload.city,
            "cityLower": city_lower,
            "area": (payload.area or "").strip(),
            "imageKeys": payload.imageKeys,
            "listingStatus": "AVAILABLE",
            "status": "AVAILABLE",
            "statusDeadlineSort": f"AVAILABLE#{payload.pickupDeadline}",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }
        self.db.flowers.put_new(item)
        self.audit.record(
            actor_id=actor["userId"],
            action="FLOWER_LISTING_CREATED",
            resource_type="FLOWER",
            resource_id=flower_id,
            metadata={
                "weddingId": payload.weddingId,
                "flowerType": payload.flowerType,
                "condition": payload.condition,
                "contamination": contam_list,
                "recoveryMode": payload.recoveryMode,
            },
            correlation_id=correlation_id,
        )
        return _format_flower(item)

    def get(self, actor: dict[str, Any], flower_id: str) -> dict[str, Any]:
        item = self.db.flowers.get_by_id(flower_id)
        if not item:
            raise NotFoundError("Flower listing")
        return _format_flower(item)

    def list(
        self,
        actor: dict[str, Any],
        *,
        status: Optional[str] = None,
        city: Optional[str] = None,
        flower_type: Optional[str] = None,
        condition: Optional[str] = None,
        recovery_mode: Optional[str] = None,
        pickup_before: Optional[str] = None,
        search: Optional[str] = None,
        sort: str = "newest",
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        role = actor["role"]
        if role == "ORGANIZER":
            raw_items, next_key = self.db.flowers.query_by_organizer(actor["userId"], limit=limit, start_key=start_key)
        elif city:
            raw_items, next_key = self.db.flowers.query_by_city_status(
                normalize_city(city), status=status, limit=limit, start_key=start_key
            )
        elif status:
            raw_items, next_key = self.db.flowers.query_by_index_eq(
                "status-createdAt-index", "listingStatus", status, limit=limit, start_key=start_key
            )
        else:
            combined: list[dict[str, Any]] = []
            for st in ("AVAILABLE", "PARTIALLY_RESERVED", "RESERVED", "REQUESTED", "COMPLETED"):
                page, _ = self.db.flowers.query_by_index_eq(
                    "status-createdAt-index", "listingStatus", st, limit=limit
                )
                combined.extend(page)
            combined.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
            raw_items, next_key = combined[:limit], None

        norm_city = normalize_city(city) if city else None
        ft_lower = (flower_type or "").strip().lower()
        q = (search or "").strip().lower()

        out: list[dict[str, Any]] = []
        for item in raw_items:
            if status and item.get("listingStatus") != status and item.get("status") != status:
                continue
            if norm_city and item.get("cityLower") != norm_city:
                continue
            if ft_lower and item.get("flowerTypeLower") != ft_lower:
                continue
            if condition and item.get("condition") != condition:
                continue
            if recovery_mode and item.get("recoveryMode") != recovery_mode:
                continue
            if pickup_before and item.get("pickupDeadline", "") > pickup_before:
                continue
            if q and q not in item.get("flowerType", "").lower():
                continue
            out.append(_format_flower(item))

        if sort == "deadline":
            out.sort(key=lambda x: x.get("pickupDeadline", ""))
        elif sort == "quantity_desc":
            out.sort(key=lambda x: float(x.get("quantityAvailable", 0)), reverse=True)
        else:
            out.sort(key=lambda x: x.get("createdAt", ""), reverse=(sort != "oldest"))
        return out, next_key

    def update(self, actor: dict[str, Any], flower_id: str, payload: FlowerPatch, correlation_id: str = "") -> dict[str, Any]:
        item = self.db.flowers.get_by_id(flower_id)
        if not item:
            raise NotFoundError("Flower listing")
        require_owner_or_admin(actor, item["organizerId"], "flower listing")
        if item.get("listingStatus") in ("COMPLETED", "CANCELLED"):
            raise ConflictError("INVALID_STATE", "Completed or cancelled listings cannot be edited")
        if float(item.get("quantityReserved", 0)) > 0:
            raise ConflictError("LISTING_RESERVED", "Cannot edit a listing with active reserved quantity")

        raw = payload.model_dump(exclude_none=True)
        if not raw:
            return _format_flower(item)
        fields: dict[str, Any] = dict(raw)
        if "quantityAvailable" in fields or "quantityKg" in fields:
            qty = float(fields.get("quantityAvailable") or fields.get("quantityKg") or 0)
            fields["quantityAvailable"] = qty
            fields["quantityTotal"] = qty
            fields["quantityKg"] = qty
        if "flowerType" in fields:
            fields["flowerType"] = fields["flowerType"].strip()
            fields["flowerTypeLower"] = fields["flowerType"].lower()
        if "city" in fields:
            fields["city"] = fields["city"].strip()
            fields["cityLower"] = normalize_city(fields["city"])
        if any(k in raw for k in ("contamination", "hasPlastic", "hasWire", "hasFoam", "otherContamination")):
            base = normalize_contamination(fields.get("contamination", item.get("contamination", ["NONE"])))
            for flag_key, tag in (("hasPlastic", "PLASTIC"), ("hasWire", "WIRE"), ("hasFoam", "FOAM")):
                if raw.get(flag_key) is True and tag not in base:
                    base.append(tag)
                elif raw.get(flag_key) is False and tag in base:
                    base.remove(tag)
            if raw.get("otherContamination"):
                if "OTHER" not in base:
                    base.append("OTHER")
            base = [x for x in base if x != "NONE"] or ["NONE"]
            fields["contamination"] = sorted(set(base))
            fields["hasPlastic"] = "PLASTIC" in fields["contamination"]
            fields["hasWire"] = "WIRE" in fields["contamination"]
            fields["hasFoam"] = "FOAM" in fields["contamination"]
        if "pickupDeadline" in fields:
            fields["statusDeadlineSort"] = f"{item['listingStatus']}#{fields['pickupDeadline']}"
        if "recoveryMode" in fields:
            if fields["recoveryMode"] == "SELL":
                pm = fields.get("askingPriceMinor") or (
                    int(round(fields["askingPrice"] * 100)) if fields.get("askingPrice") else item.get("askingPriceMinor", 0)
                )
                if not pm or pm <= 0:
                    raise ConflictError("VALIDATION_ERROR", "Asking price is required when selling flowers")
                fields["askingPriceMinor"] = int(pm)
                fields["askingPrice"] = pm / 100.0
            else:
                fields["askingPriceMinor"] = 0
                fields["askingPrice"] = None

        fields["updatedAt"] = _now()
        try:
            updated = self.db.flowers.update(flower_id, fields, expected_version=int(item.get("version", 1)))
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Flower listing was modified concurrently") from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="FLOWER_LISTING_UPDATED",
            resource_type="FLOWER",
            resource_id=flower_id,
            metadata={"fields": list(raw.keys())},
            correlation_id=correlation_id,
        )
        return _format_flower(updated)

    def withdraw(self, actor: dict[str, Any], flower_id: str, correlation_id: str = "") -> dict[str, Any]:
        item = self.db.flowers.get_by_id(flower_id)
        if not item:
            raise NotFoundError("Flower listing")
        require_owner_or_admin(actor, item["organizerId"], "flower listing")
        if item.get("listingStatus") == "COMPLETED":
            raise ConflictError("INVALID_STATE", "Completed listings cannot be withdrawn")
        if float(item.get("quantityReserved", 0)) > 0:
            raise ConflictError("LISTING_RESERVED", "Cancel active recovery requests before withdrawing this listing")

        ts = _now()
        try:
            updated = self.db.flowers.update(
                flower_id,
                {
                    "listingStatus": "CANCELLED",
                    "status": "CANCELLED",
                    "statusDeadlineSort": f"CANCELLED#{item.get('pickupDeadline', '')}",
                    "updatedAt": ts,
                },
                expected_version=int(item.get("version", 1)),
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Flower listing was modified concurrently") from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="FLOWER_LISTING_WITHDRAWN",
            resource_type="FLOWER",
            resource_id=flower_id,
            correlation_id=correlation_id,
        )
        return _format_flower(updated)
