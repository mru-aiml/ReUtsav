"""Deterministic FoodLoop and FlowerLoop partner matching engine.

- Queries ONLY real database-backed Organizations via GSI.
- Hard eligibility filters run strictly BEFORE deterministic scoring.
- Never fabricates organizations, capacities, or eligibility.
- Never routes contaminated flowers to a recycler that cannot process those contaminants.
- Returns both understandable match reasons and structured incompatibility reasons.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.errors import ConflictError, NotFoundError
from app.core.permissions import require_owner_or_admin, require_roles
from app.database.connection import DatabaseContainer
from app.models.enums import (
    is_food_eligible,
    normalize_city,
    normalize_contamination,
    normalize_food_recovery_mode,
)

DISCLAIMER = "Recommendations are deterministic backend matches and are not confirmed pickup commitments."


def _pickup_feasibility_score(deadline: str) -> tuple[bool, int, str]:
    if not deadline:
        return True, 75, "DEADLINE_NOT_SPECIFIED"
    try:
        dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        hours_left = (dt - datetime.now(timezone.utc)).total_seconds() / 3600.0
        if hours_left < 0:
            return False, 0, "PICKUP_DEADLINE_PASSED"
        if hours_left < 2:
            return True, 60, "TIGHT_PICKUP_WINDOW"
        if hours_left <= 12:
            return True, 95, "GOOD_PICKUP_WINDOW"
        return True, 85, "ADEQUATE_PICKUP_WINDOW"
    except ValueError:
        return True, 75, "DEADLINE_UNPARSED"


def _location_match(listing_city_lower: str, org: dict[str, Any]) -> tuple[bool, int]:
    org_city = org.get("cityLower") or normalize_city(org.get("city", ""))
    areas = {normalize_city(a) for a in (org.get("serviceAreas") or [])}
    dist = float(org.get("distanceKm") if org.get("distanceKm") is not None else 10.0)
    if listing_city_lower == org_city or listing_city_lower in areas:
        score = max(40, min(100, int(round(100 - dist * 5))))
        return True, score
    return False, 0


class MatchingService:
    def __init__(self, db: DatabaseContainer) -> None:
        self.db = db

    def match_food(self, actor: dict[str, Any], food_id: str) -> dict[str, Any]:
        require_roles(actor, "ORGANIZER", "ADMIN")
        listing = self.db.food.get_by_id(food_id)
        if not listing:
            raise NotFoundError("Food listing")
        require_owner_or_admin(actor, listing["organizerId"], "food listing")

        if not is_food_eligible(listing.get("safetyStatus")):
            raise ConflictError(
                "NOT_ELIGIBLE",
                "Food must pass human safety review before matching",
                details={"safetyStatus": listing.get("safetyStatus")},
            )
        if listing.get("listingStatus") in ("COMPLETED", "CANCELLED", "EXPIRED") or float(listing.get("quantityAvailable", 0)) <= 0:
            raise ConflictError("UNAVAILABLE", "Listing has no available quantity for matching")

        orgs, _ = self.db.organizations.list_by_type("NGO", limit=100)
        matches: list[dict[str, Any]] = []
        incompatible: list[dict[str, Any]] = []

        city_lower = listing.get("cityLower") or normalize_city(listing.get("city", ""))
        qty = float(listing.get("quantityAvailable", 0))
        cat = listing.get("category", "").upper()
        dietary = listing.get("dietaryType", cat).upper()
        mode = normalize_food_recovery_mode(listing.get("recoveryMode", "DONATE"))
        time_ok, time_score, time_reason = _pickup_feasibility_score(listing.get("pickupDeadline", ""))

        for org in orgs:
            issues: list[dict[str, str]] = []
            if org.get("verificationStatus") != "VERIFIED":
                issues.append({"code": "PARTNER_UNVERIFIED", "detail": "Partner is not yet verified by an admin"})
            loc_ok, loc_score = _location_match(city_lower, org)
            if not loc_ok:
                issues.append({"code": "OUT_OF_SERVICE_AREA", "detail": f"Partner serves {org.get('city')}, not {listing.get('city')}"})
            if not time_ok:
                issues.append({"code": time_reason, "detail": "Listing pickup deadline has already passed"})

            accepted_cats = {c.upper() for c in (org.get("supportedCategories") or [])}
            if cat not in accepted_cats and dietary not in accepted_cats:
                issues.append({"code": "CATEGORY_NOT_ACCEPTED", "detail": f"Partner does not accept {cat} food"})

            min_cap = float(org.get("minCapacityKg", 0))
            max_cap = float(org.get("maxCapacityKg", 10000))
            if qty > max_cap:
                issues.append({"code": "CAPACITY_EXCEEDED", "detail": f"Listing ({qty} kg) exceeds partner capacity ({max_cap} kg)"})
            elif qty < min_cap:
                issues.append({"code": "BELOW_MIN_CAPACITY", "detail": f"Listing ({qty} kg) is below partner minimum ({min_cap} kg)"})

            if mode == "DONATE" and not org.get("supportsDonation", True):
                issues.append({"code": "RECOVERY_MODE_MISMATCH", "detail": "Partner does not accept donation listings"})
            if mode == "AFFORDABLE_RECOVERY" and not org.get("supportsCommercial", True):
                issues.append({"code": "RECOVERY_MODE_MISMATCH", "detail": "Partner does not support affordable recovery purchases"})

            if issues:
                incompatible.append(
                    {
                        "partnerId": org["ownerUserId"],
                        "organizationId": org["organizationId"],
                        "organizationName": org["organizationName"],
                        "incompatibilities": issues,
                    }
                )
                continue

            qty_ratio = qty / max(max_cap, 1.0)
            qty_score = 95 if qty_ratio <= 0.7 else 80
            cat_score = 100
            # Formula aligned with agent.md: 0.35*loc + 0.30*qty + 0.20*time + 0.15*category
            final_score = round(0.35 * loc_score + 0.30 * qty_score + 0.20 * time_score + 0.15 * cat_score)
            reason_codes = ["VERIFIED_PARTNER", "ACCEPTS_CATEGORY", "QUANTITY_FIT", "WITHIN_SERVICE_AREA", time_reason]
            dist = org.get("distanceKm")
            matches.append(
                {
                    "partnerId": org["ownerUserId"],
                    "organizationId": org["organizationId"],
                    "partnerName": org["organizationName"],
                    "organizationName": org["organizationName"],
                    "city": org["city"],
                    "distanceKm": dist,
                    "score": final_score,
                    "compatibilityScore": final_score,
                    "status": "AWAITING_CONFIRMATION",
                    "reasonCodes": reason_codes,
                    "reasons": reason_codes,
                    "reason": f"Accepts {cat} food, serves {org['city']} ({dist} km), capacity up to {max_cap} kg",
                }
            )

        matches.sort(key=lambda x: (-x["score"], x.get("distanceKm") or 999))
        return {
            "success": True,
            "listingId": food_id,
            "listingType": "FOOD",
            "matches": matches,
            "recommendations": matches,
            "incompatible": incompatible,
            "disclaimer": DISCLAIMER,
        }

    def match_flowers(self, actor: dict[str, Any], flower_id: str) -> dict[str, Any]:
        require_roles(actor, "ORGANIZER", "ADMIN")
        listing = self.db.flowers.get_by_id(flower_id)
        if not listing:
            raise NotFoundError("Flower listing")
        require_owner_or_admin(actor, listing["organizerId"], "flower listing")

        if listing.get("listingStatus") in ("COMPLETED", "CANCELLED", "EXPIRED") or float(listing.get("quantityAvailable", 0)) <= 0:
            raise ConflictError("UNAVAILABLE", "Listing has no available quantity for matching")

        orgs, _ = self.db.organizations.list_by_type("RECYCLER", limit=100)
        matches: list[dict[str, Any]] = []
        incompatible: list[dict[str, Any]] = []

        city_lower = listing.get("cityLower") or normalize_city(listing.get("city", ""))
        qty = float(listing.get("quantityAvailable", 0))
        ftype = listing.get("flowerType", "").strip().upper()
        cond = listing.get("condition", "UNKNOWN").upper()
        contam = set(normalize_contamination(listing.get("contamination")))
        real_contam = {c for c in contam if c != "NONE"}
        mode = listing.get("recoveryMode", "DONATE")
        time_ok, time_score, time_reason = _pickup_feasibility_score(listing.get("pickupDeadline", ""))

        for org in orgs:
            issues: list[dict[str, str]] = []
            if org.get("verificationStatus") != "VERIFIED":
                issues.append({"code": "PARTNER_UNVERIFIED", "detail": "Recycler is not yet verified by an admin"})
            loc_ok, loc_score = _location_match(city_lower, org)
            if not loc_ok:
                issues.append({"code": "OUT_OF_SERVICE_AREA", "detail": f"Recycler serves {org.get('city')}, not {listing.get('city')}"})
            if not time_ok:
                issues.append({"code": time_reason, "detail": "Listing pickup deadline has already passed"})

            accepted_types = {t.upper() for t in (org.get("supportedCategories") or [])}
            if ftype not in accepted_types and "MIXED" not in accepted_types:
                issues.append({"code": "FLOWER_TYPE_NOT_ACCEPTED", "detail": f"Recycler does not process {listing.get('flowerType')}"})

            accepted_conds = {c.upper() for c in (org.get("acceptedConditions") or ["GOOD", "FAIR", "MIXED"])}
            if cond == "UNKNOWN":
                issues.append({"code": "CONDITION_UNKNOWN", "detail": "Flower condition must be clarified before matching"})
            elif cond not in accepted_conds:
                issues.append({"code": "CONDITION_NOT_ACCEPTED", "detail": f"Recycler does not accept {cond} condition flowers"})

            # CRITICAL RULE: Never route contaminated material to a recycler that cannot process it.
            accepted_contam = set(normalize_contamination(org.get("acceptedContamination") or ["NONE"]))
            if "UNKNOWN" in real_contam:
                issues.append({"code": "CONTAMINATION_UNKNOWN", "detail": "Contamination status is unknown; clarification required before routing"})
            unsupported_contam = sorted(c for c in real_contam if c != "UNKNOWN" and c not in accepted_contam)
            if unsupported_contam:
                issues.append(
                    {
                        "code": "CONTAMINATION_INCOMPATIBLE",
                        "detail": f"Recycler cannot process contamination: {', '.join(unsupported_contam)}",
                    }
                )

            min_cap = float(org.get("minCapacityKg", 0))
            max_cap = float(org.get("maxCapacityKg", 10000))
            if qty > max_cap:
                issues.append({"code": "CAPACITY_EXCEEDED", "detail": f"Listing ({qty} kg) exceeds recycler capacity ({max_cap} kg)"})
            elif qty < min_cap:
                issues.append({"code": "BELOW_MIN_CAPACITY", "detail": f"Listing ({qty} kg) is below recycler minimum ({min_cap} kg)"})

            if mode == "DONATE" and not org.get("supportsDonation", True):
                issues.append({"code": "RECOVERY_MODE_MISMATCH", "detail": "Recycler does not accept donations"})
            if mode == "SELL" and not org.get("supportsCommercial", True):
                issues.append({"code": "RECOVERY_MODE_MISMATCH", "detail": "Recycler does not support paid purchases"})

            if issues:
                incompatible.append(
                    {
                        "partnerId": org["ownerUserId"],
                        "organizationId": org["organizationId"],
                        "organizationName": org["organizationName"],
                        "incompatibilities": issues,
                    }
                )
                continue

            qty_ratio = qty / max(max_cap, 1.0)
            qty_score = 95 if qty_ratio <= 0.7 else 80
            mat_score = 100 if ftype in accepted_types else 80
            # Formula aligned with agent.md: 0.35*material + 0.25*qty + 0.20*loc + 0.20*time
            final_score = round(0.35 * mat_score + 0.25 * qty_score + 0.20 * loc_score + 0.20 * time_score)
            reason_codes = [
                "VERIFIED_PARTNER",
                "ACCEPTS_FLOWER_TYPE",
                "CONTAMINATION_COMPATIBLE",
                "QUANTITY_FIT",
                "WITHIN_SERVICE_AREA",
                time_reason,
            ]
            dist = org.get("distanceKm")
            matches.append(
                {
                    "partnerId": org["ownerUserId"],
                    "organizationId": org["organizationId"],
                    "partnerName": org["organizationName"],
                    "organizationName": org["organizationName"],
                    "city": org["city"],
                    "distanceKm": dist,
                    "score": final_score,
                    "compatibilityScore": final_score,
                    "status": "AWAITING_CONFIRMATION",
                    "reasonCodes": reason_codes,
                    "reasons": reason_codes,
                    "reason": f"Accepts {listing['flowerType']} ({cond}), compatible contamination handling, {dist} km away",
                }
            )

        matches.sort(key=lambda x: (-x["score"], x.get("distanceKm") or 999))
        return {
            "success": True,
            "listingId": flower_id,
            "listingType": "FLOWER",
            "matches": matches,
            "recommendations": matches,
            "incompatible": incompatible,
            "disclaimer": DISCLAIMER,
        }
