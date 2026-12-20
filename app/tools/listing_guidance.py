from __future__ import annotations

_GUIDANCE = {
    "FOOD": {
        "required": ["foodName", "category", "quantityKg", "preparedAt", "storageDetails", "pickupDeadline", "recoveryMode", "city"],
        "humanReview": "A listing is pending review by default. Only an authorized human reviewer may determine eligibility. ReUtsav AI cannot certify food safety.",
        "recoveryModes": {"DONATE": "No payment; still subject to the approved human review and recipient workflow.", "SELL": "Separate paid recovery workflow. Donation approval does not establish sale eligibility."},
    },
    "FLOWER": {
        "required": ["flowerType", "quantityKg", "condition", "contamination", "pickupDeadline", "recoveryMode", "city"],
        "humanReview": "Report contamination and condition accurately. Do not mix unknown contamination with a claim that flowers are clean.",
        "recoveryModes": {"DONATE": "Offer without payment to a compatible partner.", "SELL": "Offer under the configured paid recovery workflow."},
    },
}

def get_listing_guidance(listing_type: str) -> dict[str, object]:
    kind = listing_type.upper()
    if kind not in _GUIDANCE:
        raise ValueError("listing_type must be FOOD or FLOWER")
    return {"listingType": kind, **_GUIDANCE[kind]}
