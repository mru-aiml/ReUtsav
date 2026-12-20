"""Canonical domain enums and recovery request state machine."""
from __future__ import annotations

from typing import Literal

Role = Literal["ORGANIZER", "NGO", "RECYCLER", "ADMIN"]
SelfRegisterRole = Literal["ORGANIZER", "NGO", "RECYCLER"]
AccountStatus = Literal["ACTIVE", "SUSPENDED", "PENDING"]
VerificationStatus = Literal["PENDING", "VERIFIED", "REJECTED"]

OrganizationType = Literal["NGO", "RECYCLER"]
WeddingStatus = Literal["PLANNED", "ACTIVE", "COMPLETED", "ARCHIVED"]

QuantityUnit = Literal["KG", "PORTION", "ITEM"]
ListingType = Literal["FOOD", "FLOWER"]
ListingStatus = Literal[
    "DRAFT",
    "AVAILABLE",
    "PARTIALLY_RESERVED",
    "RESERVED",
    "REQUESTED",
    "UNAVAILABLE",
    "COMPLETED",
    "EXPIRED",
    "CANCELLED",
]

FoodCategory = Literal["VEG", "NON_VEG", "RICE", "CURRY", "BREAD", "SWEETS", "SNACKS", "BEVERAGE", "OTHER"]
FoodRecoveryMode = Literal["DONATE", "AFFORDABLE_SALE", "AFFORDABLE_RECOVERY"]
FoodServingState = Literal["UNTOUCHED_SEALED", "UNTOUCHED_COVERED", "SERVED", "EXPOSED", "UNKNOWN"]
SafetyStatus = Literal["PENDING_REVIEW", "PENDING", "NEEDS_INFORMATION", "ELIGIBLE", "REJECTED", "EXPIRED"]

FlowerCondition = Literal["GOOD", "FAIR", "MIXED", "WET", "DAMAGED", "UNKNOWN"]
FlowerContamination = Literal["NONE", "PLASTIC", "WIRE", "FOAM", "THREAD", "OTHER", "UNKNOWN"]
FlowerRecoveryMode = Literal["DONATE", "SELL"]

RequestStatus = Literal[
    "PENDING",
    "ACCEPTED",
    "REJECTED",
    "PICKUP_SCHEDULED",
    "COLLECTED",
    "COMPLETED",
    "CANCELLED",
    "DISPUTED",
]

ACTIVE_REQUEST_STATUSES = {"PENDING", "ACCEPTED", "PICKUP_SCHEDULED", "COLLECTED", "DISPUTED"}
TERMINAL_REQUEST_STATUSES = {"REJECTED", "CANCELLED", "COMPLETED"}

# Explicit state-transition matrix: current_status -> {next_status: allowed actor sides}
ALLOWED_REQUEST_TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "PENDING": {
        "ACCEPTED": {"ORGANIZER"},
        "REJECTED": {"ORGANIZER"},
        "CANCELLED": {"ORGANIZER", "PARTNER", "ADMIN"},
    },
    "ACCEPTED": {
        "PICKUP_SCHEDULED": {"ORGANIZER", "PARTNER", "ADMIN"},
        "COLLECTED": {"ORGANIZER", "PARTNER"},
        "CANCELLED": {"ORGANIZER", "PARTNER", "ADMIN"},
        "DISPUTED": {"ORGANIZER", "PARTNER", "ADMIN"},
    },
    "PICKUP_SCHEDULED": {
        "PICKUP_SCHEDULED": {"ORGANIZER", "PARTNER", "ADMIN"},  # reschedule
        "COLLECTED": {"ORGANIZER", "PARTNER"},
        "CANCELLED": {"ORGANIZER", "PARTNER", "ADMIN"},
        "DISPUTED": {"ORGANIZER", "PARTNER", "ADMIN"},
    },
    "COLLECTED": {
        "COMPLETED": {"ORGANIZER", "PARTNER", "ADMIN"},  # requires dual confirmation unless admin dispute resolution
        "DISPUTED": {"ORGANIZER", "PARTNER", "ADMIN"},
    },
    "DISPUTED": {
        "COMPLETED": {"ADMIN"},
        "CANCELLED": {"ADMIN"},
    },
    "REJECTED": {},
    "CANCELLED": {},
    "COMPLETED": {},
}

# Normalization helpers for backward compatibility with frontend labels
def normalize_food_recovery_mode(mode: str) -> str:
    if mode in ("AFFORDABLE_SALE", "AFFORDABLE_RECOVERY", "SELL"):
        return "AFFORDABLE_RECOVERY"
    return "DONATE"


def normalize_safety_status(status: str) -> str:
    if status == "PENDING":
        return "PENDING_REVIEW"
    return status


def normalize_contamination(value: str | list[str] | None) -> list[str]:
    if value is None:
        return ["UNKNOWN"]
    if isinstance(value, str):
        parts = [p.strip().upper() for p in value.split(",") if p.strip()]
        return parts or ["NONE"]
    items = sorted({str(p).strip().upper() for p in value if str(p).strip()})
    if "NONE" in items and len(items) > 1:
        items = [x for x in items if x != "NONE"]
    return items or ["NONE"]


def is_food_eligible(safety_status: str | None) -> bool:
    return safety_status == "ELIGIBLE"


def is_food_pending(safety_status: str | None) -> bool:
    return safety_status in ("PENDING_REVIEW", "PENDING", "NEEDS_INFORMATION")


def normalize_city(city: str) -> str:
    return (city or "").strip().lower()
