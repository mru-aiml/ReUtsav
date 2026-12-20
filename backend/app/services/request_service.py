"""Recovery request lifecycle service with atomic transactions & explicit state machine."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationApiError
from app.core.permissions import has_role, require_request_participant, require_roles, require_verified_partner
from app.database.connection import DatabaseContainer
from app.database.repositories.base import DuplicateRecordError, PreconditionFailedError, VersionConflictError
from app.models.enums import ALLOWED_REQUEST_TRANSITIONS, is_food_eligible
from app.schemas.request import RequestIn, RequestPatch, SchedulePickupIn
from app.services.audit import AuditService
from app.services.notifications import NotificationService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _listing_meta(listing_type: str) -> tuple[str, str]:
    if listing_type == "FOOD":
        return "food", "foodId"
    return "flowers", "flowerId"


def _compute_listing_status(total: float, available: float, reserved: float, completed_all: bool = False) -> str:
    if completed_all and available <= 0 and reserved <= 0:
        return "COMPLETED"
    if available <= 0 and reserved > 0:
        return "RESERVED"
    if reserved > 0:
        return "PARTIALLY_RESERVED"
    if available <= 0:
        return "UNAVAILABLE"
    return "AVAILABLE"


def _format_req(req: dict[str, Any]) -> dict[str, Any]:
    out = dict(req)
    out.setdefault("requestedQuantityKg", out.get("requestedQuantity", 0))
    return out


class RequestService:
    def __init__(self, db: DatabaseContainer, audit: AuditService, notifier: NotificationService) -> None:
        self.db = db
        self.audit = audit
        self.notifier = notifier

    def create(self, actor: dict[str, Any], payload: RequestIn, header_idempotency_key: Optional[str] = None, correlation_id: str = "") -> dict[str, Any]:
        require_roles(actor, "NGO", "RECYCLER")
        org = self.db.organizations.get_by_id(actor["organizationId"]) if actor.get("organizationId") else None
        require_verified_partner(actor, org)

        if (has_role(actor, "NGO") and payload.listingType != "FOOD") or (
            has_role(actor, "RECYCLER") and payload.listingType != "FLOWER"
        ):
            raise ForbiddenError("NGOs may request food listings and recyclers may request flower listings")

        table_key, pk_name = _listing_meta(payload.listingType)
        repo = self.db.food if payload.listingType == "FOOD" else self.db.flowers
        listing = repo.get_by_id(payload.listingId)
        if not listing:
            raise NotFoundError("Listing")

        if listing.get("listingStatus") not in ("AVAILABLE", "PARTIALLY_RESERVED"):
            raise ConflictError("UNAVAILABLE", "Listing is not available for new requests")

        if payload.listingType == "FOOD" and not is_food_eligible(listing.get("safetyStatus")):
            raise ConflictError("NOT_ELIGIBLE", "Food listing has not passed human safety review")

        qty_avail = float(listing.get("quantityAvailable", 0))
        qty_reserved = float(listing.get("quantityReserved", 0))
        qty_total = float(listing.get("quantityTotal", qty_avail + qty_reserved))
        req_qty = float(payload.requestedQuantity or payload.requestedQuantityKg or 0)
        if req_qty > qty_avail:
            raise ValidationApiError(f"Requested quantity cannot exceed remaining available quantity ({qty_avail} {listing.get('quantityUnit', 'KG')})")

        ts = _now()
        req_id = f"req_{uuid4().hex[:10]}"
        new_avail = round(qty_avail - req_qty, 3)
        new_reserved = round(qty_reserved + req_qty, 3)
        new_status = _compute_listing_status(qty_total, new_avail, new_reserved)
        idem_key = header_idempotency_key or payload.idempotencyKey
        idem_pk = f"IDEMPOTENCY#REQ_CREATE#{actor['userId']}#{idem_key}" if idem_key else None
        active_lock_pk = f"ACTIVEREC#{payload.listingId}#{actor['userId']}"

        title = listing.get("foodName") if payload.listingType == "FOOD" else listing.get("flowerType")
        request_item = {
            "requestId": req_id,
            "listingId": payload.listingId,
            "listingType": payload.listingType,
            "listingTitle": title,
            "weddingId": listing["weddingId"],
            "organizerId": listing["organizerId"],
            "recipientId": actor["userId"],
            "recipientOrganizationId": actor.get("organizationId"),
            "recipientName": (org["organizationName"] if org else actor["name"]),
            "requestedQuantity": req_qty,
            "requestedQuantityKg": req_qty,
            "quantityUnit": listing.get("quantityUnit", payload.quantityUnit),
            "recoveryMode": listing.get("recoveryMode"),
            "offeredPrice": payload.offeredPrice,
            "offeredPriceMinor": int(payload.offeredPriceMinor or 0),
            "currency": payload.currency,
            "notes": (payload.notes or "").strip(),
            "status": "PENDING",
            "statusCreatedSort": f"PENDING#{ts}",
            "completedAtSort": None,
            "pickupTime": None,
            "pickupNotes": "",
            "confirmedBy": [],
            "organizerConfirmedAt": None,
            "organizerConfirmedBy": None,
            "recipientConfirmedAt": None,
            "recipientConfirmedBy": None,
            "collectedAt": None,
            "collectedBy": None,
            "completedAt": None,
            "completedBy": None,
            "cancelledAt": None,
            "cancelledBy": None,
            "rejectionReason": "",
            "stateHistory": [
                {
                    "from": None,
                    "to": "PENDING",
                    "actorId": actor["userId"],
                    "actorRole": actor["role"],
                    "timestamp": ts,
                    "note": "Request submitted",
                }
            ],
            "idempotencyKey": idem_key or "",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }

        try:
            self.db.tx.create_request_and_reserve_listing(
                listing_table_key=table_key,
                listing_pk_name=pk_name,
                listing_id=payload.listingId,
                expected_listing_version=int(listing.get("version", 1)),
                new_available_qty=new_avail,
                new_reserved_qty=new_reserved,
                new_listing_status=new_status,
                new_status_deadline_sort=f"{new_status}#{listing.get('pickupDeadline', '')}",
                request_item=request_item,
                active_lock_pk=active_lock_pk,
                idempotency_pk=idem_pk,
                updated_at=ts,
            )
        except DuplicateRecordError as exc:
            raise ConflictError("DUPLICATE", str(exc)) from exc
        except PreconditionFailedError as exc:
            raise ConflictError("RESERVATION_CONFLICT", str(exc)) from exc

        self.audit.record(
            actor_id=actor["userId"],
            action="REQUEST_CREATED",
            resource_type="REQUEST",
            resource_id=req_id,
            metadata={
                "listingId": payload.listingId,
                "listingType": payload.listingType,
                "requestedQuantity": req_qty,
                "reservedListingStatus": new_status,
            },
            correlation_id=correlation_id,
        )
        self.notifier.emit(
            recipient_user_id=listing["organizerId"],
            notif_type="REQUEST_CREATED",
            title="New recovery request",
            message=f"{request_item['recipientName']} requested {req_qty} {request_item['quantityUnit']} of {title}.",
            resource_type="REQUEST",
            resource_id=req_id,
        )
        return _format_req(request_item)

    def get(self, actor: dict[str, Any], request_id: str) -> dict[str, Any]:
        req = self.db.requests.get_by_id(request_id)
        if not req:
            raise NotFoundError("Request")
        require_request_participant(actor, req)
        return _format_req(req)

    def list(
        self,
        actor: dict[str, Any],
        *,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        if actor["role"] == "ORGANIZER":
            items, next_key = self.db.requests.query_by_organizer(actor["userId"], status=status, limit=limit, start_key=start_key)
        elif actor["role"] in ("NGO", "RECYCLER"):
            items, next_key = self.db.requests.query_by_recipient(actor["userId"], status=status, limit=limit, start_key=start_key)
        else:
            # Admin query via status GSI (zero table scan)
            if status:
                items, next_key = self.db.requests.query_by_status(status, limit=limit, start_key=start_key)
            else:
                merged: list[dict[str, Any]] = []
                for st in ("PENDING", "ACCEPTED", "PICKUP_SCHEDULED", "COLLECTED", "DISPUTED", "COMPLETED", "REJECTED", "CANCELLED"):
                    page, _ = self.db.requests.query_by_status(st, limit=limit)
                    merged.extend(page)
                merged.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
                items, next_key = merged[:limit], None
        return [_format_req(x) for x in items], next_key

    def transition(self, actor: dict[str, Any], request_id: str, payload: RequestPatch, correlation_id: str = "") -> dict[str, Any]:
        req = self.db.requests.get_by_id(request_id)
        if not req:
            raise NotFoundError("Request")
        side = require_request_participant(actor, req)
        cur = req["status"]
        target = payload.status

        allowed_next = ALLOWED_REQUEST_TRANSITIONS.get(cur, {})
        if target not in allowed_next:
            raise ConflictError("INVALID_TRANSITION", f"Cannot transition request from {cur} to {target}")
        if side not in allowed_next[target]:
            raise ForbiddenError(f"Role side {side} cannot transition request from {cur} to {target}")

        if target == "ACCEPTED" and not (payload.pickupTime or req.get("pickupTime")):
            raise ValidationApiError("A pickup time is required to accept a request")
        if target == "PICKUP_SCHEDULED" and not (payload.pickupTime or req.get("pickupTime")):
            raise ValidationApiError("A pickup time is required to schedule pickup")
        if target == "COLLECTED":
            return self.confirm_handover(actor, request_id, notes=payload.reason or payload.pickupNotes or "", correlation_id=correlation_id)
        if target == "COMPLETED" and side != "ADMIN":
            return self.confirm_handover(actor, request_id, notes=payload.reason or payload.pickupNotes or "", correlation_id=correlation_id)

        ts = _now()
        table_key, pk_name = _listing_meta(req["listingType"])
        repo = self.db.food if req["listingType"] == "FOOD" else self.db.flowers
        listing = repo.get_by_id(req["listingId"])
        if not listing:
            raise NotFoundError("Listing")

        history = list(req.get("stateHistory") or [])
        history.append(
            {
                "from": cur,
                "to": target,
                "actorId": actor["userId"],
                "actorRole": actor["role"],
                "timestamp": ts,
                "note": (payload.reason or payload.pickupNotes or "").strip(),
            }
        )

        req_fields: dict[str, Any] = {
            "status": target,
            "statusCreatedSort": f"{target}#{req['createdAt']}",
            "stateHistory": history,
            "updatedAt": ts,
        }
        if payload.pickupTime:
            req_fields["pickupTime"] = payload.pickupTime
        if payload.pickupNotes is not None:
            req_fields["pickupNotes"] = payload.pickupNotes
        if target == "REJECTED":
            req_fields["rejectionReason"] = (payload.reason or "").strip()
        if target == "CANCELLED":
            req_fields["cancelledAt"] = ts
            req_fields["cancelledBy"] = actor["userId"]
        if target == "COMPLETED" and side == "ADMIN":
            req_fields["completedAt"] = ts
            req_fields["completedBy"] = actor["userId"]
            req_fields["completedAtSort"] = f"{ts}#{request_id}"

        listing_fields: Optional[dict[str, Any]] = None
        delete_lock: Optional[str] = None
        req_qty = float(req["requestedQuantity"])
        cur_avail = float(listing.get("quantityAvailable", 0))
        cur_resv = float(listing.get("quantityReserved", 0))
        cur_total = float(listing.get("quantityTotal", cur_avail + cur_resv))

        if target in ("REJECTED", "CANCELLED"):
            new_avail = round(cur_avail + req_qty, 3)
            new_resv = max(0.0, round(cur_resv - req_qty, 3))
            new_lst = _compute_listing_status(cur_total, new_avail, new_resv)
            listing_fields = {
                "quantityAvailable": new_avail,
                "quantityReserved": new_resv,
                "listingStatus": new_lst,
                "status": new_lst,
                "statusDeadlineSort": f"{new_lst}#{listing.get('pickupDeadline', '')}",
                "updatedAt": ts,
            }
            delete_lock = f"ACTIVEREC#{req['listingId']}#{req['recipientId']}"
        elif target == "COMPLETED" and side == "ADMIN":
            new_resv = max(0.0, round(cur_resv - req_qty, 3))
            new_lst = _compute_listing_status(cur_total, cur_avail, new_resv, completed_all=True)
            listing_fields = {
                "quantityReserved": new_resv,
                "listingStatus": new_lst,
                "status": new_lst,
                "statusDeadlineSort": f"{new_lst}#{listing.get('pickupDeadline', '')}",
                "updatedAt": ts,
            }
            delete_lock = f"ACTIVEREC#{req['listingId']}#{req['recipientId']}"

        try:
            self.db.tx.update_request_with_listing(
                request_id=request_id,
                expected_request_version=int(req.get("version", 1)),
                request_fields=req_fields,
                listing_table_key=table_key if listing_fields else None,
                listing_pk_name=pk_name if listing_fields else None,
                listing_id=req["listingId"] if listing_fields else None,
                expected_listing_version=int(listing.get("version", 1)) if listing_fields else None,
                listing_fields=listing_fields,
                delete_active_lock_pk=delete_lock,
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Concurrent update detected. Please refresh and retry.") from exc

        updated = self.db.requests.get_by_id(request_id) or {**req, **req_fields}
        self.audit.record(
            actor_id=actor["userId"],
            action=f"REQUEST_{target}",
            resource_type="REQUEST",
            resource_id=request_id,
            metadata={"from": cur, "to": target, "reason": (payload.reason or "").strip()},
            correlation_id=correlation_id,
        )
        other_user = req["recipientId"] if side == "ORGANIZER" else req["organizerId"]
        notif_map = {
            "ACCEPTED": ("REQUEST_ACCEPTED", "Request accepted", f"Your request for {req['listingTitle']} was accepted."),
            "REJECTED": ("REQUEST_REJECTED", "Request rejected", f"Your request for {req['listingTitle']} was rejected."),
            "PICKUP_SCHEDULED": ("PICKUP_SCHEDULED", "Pickup scheduled", f"Pickup scheduled for {req['listingTitle']}."),
            "CANCELLED": ("REQUEST_CANCELLED", "Request cancelled", f"The request for {req['listingTitle']} was cancelled."),
            "COMPLETED": ("REQUEST_COMPLETED", "Recovery completed", f"Admin resolved and completed {req['listingTitle']}."),
            "DISPUTED": ("REQUEST_DISPUTED", "Request flagged", f"The request for {req['listingTitle']} is under review."),
        }
        if target in notif_map:
            nt, title, msg = notif_map[target]
            self.notifier.emit(
                recipient_user_id=other_user,
                notif_type=nt,
                title=title,
                message=msg,
                resource_type="REQUEST",
                resource_id=request_id,
            )
        return _format_req(updated)

    def schedule_pickup(self, actor: dict[str, Any], request_id: str, payload: SchedulePickupIn, correlation_id: str = "") -> dict[str, Any]:
        return self.transition(
            actor,
            request_id,
            RequestPatch(status="PICKUP_SCHEDULED", pickupTime=payload.pickupTime, pickupNotes=payload.pickupNotes),
            correlation_id=correlation_id,
        )

    def confirm_handover(self, actor: dict[str, Any], request_id: str, notes: str = "", correlation_id: str = "") -> dict[str, Any]:
        """Record party handover confirmation. Transitions ACCEPTED/PICKUP_SCHEDULED -> COLLECTED -> COMPLETED (both sides)."""
        req = self.db.requests.get_by_id(request_id)
        if not req:
            raise NotFoundError("Request")
        side = require_request_participant(actor, req)
        if side == "ADMIN":
            raise ForbiddenError("Only the organizer and recipient can confirm physical handover")

        cur = req["status"]
        if cur not in ("ACCEPTED", "PICKUP_SCHEDULED", "COLLECTED"):
            raise ConflictError("INVALID_TRANSITION", f"Cannot confirm handover when request is {cur}")

        ts = _now()
        confirmed = list(req.get("confirmedBy") or [])
        if side not in confirmed:
            confirmed.append(side)

        both_confirmed = "ORGANIZER" in confirmed and "PARTNER" in confirmed
        new_status = "COMPLETED" if both_confirmed else "COLLECTED"

        history = list(req.get("stateHistory") or [])
        history.append(
            {
                "from": cur,
                "to": new_status,
                "actorId": actor["userId"],
                "actorRole": actor["role"],
                "timestamp": ts,
                "note": notes.strip() or f"{side} confirmed handover",
            }
        )

        req_fields: dict[str, Any] = {
            "confirmedBy": confirmed,
            "status": new_status,
            "statusCreatedSort": f"{new_status}#{req['createdAt']}",
            "stateHistory": history,
            "updatedAt": ts,
        }
        if side == "ORGANIZER" and not req.get("organizerConfirmedAt"):
            req_fields["organizerConfirmedAt"] = ts
            req_fields["organizerConfirmedBy"] = actor["userId"]
        if side == "PARTNER" and not req.get("recipientConfirmedAt"):
            req_fields["recipientConfirmedAt"] = ts
            req_fields["recipientConfirmedBy"] = actor["userId"]
        if not req.get("collectedAt"):
            req_fields["collectedAt"] = ts
            req_fields["collectedBy"] = actor["userId"]
        if both_confirmed:
            req_fields["completedAt"] = ts
            req_fields["completedBy"] = actor["userId"]
            req_fields["completedAtSort"] = f"{ts}#{request_id}"

        table_key, pk_name = _listing_meta(req["listingType"])
        repo = self.db.food if req["listingType"] == "FOOD" else self.db.flowers
        listing = repo.get_by_id(req["listingId"])
        if not listing:
            raise NotFoundError("Listing")

        listing_fields: Optional[dict[str, Any]] = None
        delete_lock: Optional[str] = None
        if both_confirmed:
            req_qty = float(req["requestedQuantity"])
            cur_avail = float(listing.get("quantityAvailable", 0))
            cur_resv = float(listing.get("quantityReserved", 0))
            cur_total = float(listing.get("quantityTotal", cur_avail + cur_resv))
            new_resv = max(0.0, round(cur_resv - req_qty, 3))
            new_lst = _compute_listing_status(cur_total, cur_avail, new_resv, completed_all=True)
            listing_fields = {
                "quantityReserved": new_resv,
                "listingStatus": new_lst,
                "status": new_lst,
                "statusDeadlineSort": f"{new_lst}#{listing.get('pickupDeadline', '')}",
                "updatedAt": ts,
            }
            delete_lock = f"ACTIVEREC#{req['listingId']}#{req['recipientId']}"

        try:
            self.db.tx.update_request_with_listing(
                request_id=request_id,
                expected_request_version=int(req.get("version", 1)),
                request_fields=req_fields,
                listing_table_key=table_key if listing_fields else None,
                listing_pk_name=pk_name if listing_fields else None,
                listing_id=req["listingId"] if listing_fields else None,
                expected_listing_version=int(listing.get("version", 1)) if listing_fields else None,
                listing_fields=listing_fields,
                delete_active_lock_pk=delete_lock,
            )
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Concurrent confirmation detected. Please refresh and retry.") from exc

        updated = self.db.requests.get_by_id(request_id) or {**req, **req_fields}
        self.audit.record(
            actor_id=actor["userId"],
            action="REQUEST_COMPLETED" if both_confirmed else "COLLECTION_CONFIRMED",
            resource_type="REQUEST",
            resource_id=request_id,
            metadata={"side": side, "confirmedBy": confirmed, "status": new_status},
            correlation_id=correlation_id,
        )
        other_user = req["recipientId"] if side == "ORGANIZER" else req["organizerId"]
        if both_confirmed:
            self.notifier.emit(
                recipient_user_id=other_user,
                notif_type="REQUEST_COMPLETED",
                title="Recovery completed",
                message=f"Both parties confirmed collection of {req['listingTitle']}. Impact updated.",
                resource_type="REQUEST",
                resource_id=request_id,
            )
        else:
            self.notifier.emit(
                recipient_user_id=other_user,
                notif_type="COLLECTION_CONFIRMED",
                title="Awaiting your handover confirmation",
                message=f"The other party confirmed handover of {req['listingTitle']}. Please confirm to complete.",
                resource_type="REQUEST",
                resource_id=request_id,
            )
        return _format_req(updated)
