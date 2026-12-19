"""Conservative deterministic parser: captures stated facts and leaves gaps empty."""
from __future__ import annotations

import re
from typing import Any

from app.agents.schemas import FoodListingDraft, FlowerListingDraft, ListingType

_QUANTITY = re.compile(r"(?P<amount>[+-]?\d+(?:[.,]\d+)?)\s*(?P<unit>kilograms?|kgs?|kg|grams?|g|pounds?|lbs?|lb)\b", re.I)
_AMBIGUOUS = re.compile(r"\b(?:about|around|approximately|approx\.?|roughly|nearly|~)\s*(\d+(?:[.,]\d+)?)\b", re.I)
_DATE = re.compile(r"\b(?:prepared|cooked|made)\s+(?:at|on)\s+(.+?)(?=\s+and\s+|[,;.]|$)", re.I)
_STORAGE = re.compile(r"\b(?:stored|storage|kept|refrigerated|covered|room temperature)\b[^,;.]*", re.I)
_PRICE = re.compile(r"(?:₹\s*|\bINR\s*)(\d+(?:[.,]\d{1,2})?)|\b(\d+(?:[.,]\d{1,2})?)\s*(?:rupees?|INR)\b", re.I)
_CITY = re.compile(r"\b(?:in|at)\s+([A-Z][A-Za-z .'-]{1,40}?)(?=\s+(?:and|after|before|with|for|on)\b|[,.!?]|$)")

def _quantity(text: str, target: str | None = None) -> tuple[float | None, bool]:
    found = list(_QUANTITY.finditer(text))
    if len(found) > 1 and target:
        terms = {"FOOD": r"rice|pulao|biryani|bread|curry|dal|food|leftovers?|dessert|sweets|vegetables|fruit",
                 "FLOWER": r"flowers?|marigold|rose|jasmine|lotus|tuberose|orchid|carnation"}
        term_matches = list(re.finditer(terms[target], text, re.I))
        if term_matches:
            selected = min(found, key=lambda q: min(abs(q.start() - t.start()) for t in term_matches))
            found = [selected]
    if len(found) != 1:
        return None, len(found) > 1
    match = found[0]
    amount = float(match.group("amount").replace(",", "."))
    unit = match.group("unit").lower()
    if unit.startswith("g") and unit not in ("kg", "kgs", "kilogram", "kilograms"):
        amount /= 1000
    elif unit.startswith("p") or unit in ("lb", "lbs"):
        amount *= 0.45359237
    if amount <= 0:
        return amount, False
    return round(amount, 6), False

def _common(text: str, target: str) -> dict[str, Any]:
    quantity, ambiguous = _quantity(text, target)
    price_match = _PRICE.search(text)
    price_text = next((group for group in price_match.groups() if group), None) if price_match else None
    city_match = _CITY.search(text)
    mode = "DONATE" if re.search(r"\b(donate|donation|free)\b", text, re.I) else ("SELL" if re.search(r"\b(sell|sale|paid|price)\b", text, re.I) else None)
    return {"quantityKg": quantity,
            "recoveryMode": mode, "askingPrice": float(price_text.replace(",", ".")) if price_text else None,
            "pickupDeadline": None, "city": city_match.group(1).strip() if city_match else None}

def _missing_food(fields: dict[str, Any]) -> list[str]:
    required = ["foodName", "category", "quantityKg", "preparedAt", "storageCondition", "storageDetails", "recoveryMode", "pickupDeadline", "city"]
    return [name for name in required if fields.get(name) is None]

def _missing_flower(fields: dict[str, Any]) -> list[str]:
    required = ["flowerType", "quantityKg", "condition", "contamination", "recoveryMode", "pickupDeadline", "city"]
    return [name for name in required if fields.get(name) is None]

def _food(text: str) -> FoodListingDraft:
    common = _common(text, "FOOD")
    foods = ["rice", "pulao", "biryani", "bread", "curry", "dal", "dessert", "sweets", "vegetables", "fruit"]
    name = next((w for w in foods if re.search(rf"\b{re.escape(w)}\b", text, re.I)), None)
    category = "RICE" if name and name in ("rice", "pulao", "biryani") else (name.upper() if name else None)
    prepared = _DATE.search(text)
    storage = _STORAGE.search(text)
    details = storage.group(0).strip() if storage else None
    # Keep facts as described; do not infer missing handling history.
    condition = details if details and any(w in details.lower() for w in ("refrigerat", "cold", "ice")) else None
    raw = {**common, "foodName": name.title() if name else None, "category": category,
           "preparedAt": None, "storageCondition": condition, "storageDetails": details}
    if prepared:
        raw["preparedAt"] = prepared.group(1).strip()
    raw["missingFields"] = _missing_food(raw)
    return FoodListingDraft.model_validate(raw)

def _flower(text: str) -> FlowerListingDraft:
    common = _common(text, "FLOWER")
    types = ["marigold", "rose", "jasmine", "lotus", "tuberose", "orchid", "carnation"]
    flower = next((w for w in types if re.search(rf"\b{w}\b", text, re.I)), None)
    contamination = None
    if re.search(r"\b(?:no|without|free of)\s+(?:any\s+)?(?:contamination|plastic|wire|thread)\b", text, re.I):
        contamination = []
    else:
        contaminant_patterns = {"PLASTIC": r"plastic", "WIRE": r"wire", "THREAD": r"thread", "STRING": r"strings?", "FOAM": r"foam", "GLASS": r"glass"}
        contaminants = [name for name, pattern in contaminant_patterns.items() if re.search(rf"\b{pattern}\b", text, re.I)]
        uncertain = bool(re.search(r"\b(?:may|might|possibly|unknown|unsure)\b", text, re.I))
        if contaminants:
            contamination = contaminants + (["UNKNOWN"] if uncertain else [])
        elif uncertain and re.search(r"\b(?:mixed|contaminat|plastic|wire)\b", text, re.I):
            contamination = ["UNKNOWN"]
    condition = next((x.upper() for x in ("fresh", "good", "wilted", "dry", "dried", "damaged") if re.search(rf"\b{x}\b", text, re.I)), None)
    raw = {**common, "flowerType": flower.title() if flower else None, "condition": condition, "contamination": contamination}
    raw["missingFields"] = _missing_flower(raw)
    return FlowerListingDraft.model_validate(raw)

def parse_waste_listing(text: str, listing_type: str | ListingType | None = None) -> dict[str, Any]:
    """Parse one or both resource types, returning validated JSON-compatible drafts."""
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        raise ValueError("Description must contain 1 to 5000 characters")
    if listing_type is not None:
        kind = ListingType(listing_type)
        draft = _food(text) if kind is ListingType.FOOD else _flower(text)
        return {"listingType": kind.value, "fields": draft.model_dump(mode="json"), "requiresUserConfirmation": True,
                "clarificationNeeded": "quantityKg" in draft.missingFields}
    has_flower = bool(re.search(r"\b(?:flowers?|marigold|rose|jasmine|lotus|tuberose|orchid|carnation)\b", text, re.I))
    has_food = bool(re.search(r"\b(?:food|rice|pulao|biryani|bread|curry|dal|dessert|sweets|vegetables|fruit|leftovers?)\b", text, re.I))
    if has_food and has_flower:
        return {"drafts": [{"listingType": ListingType.FOOD.value, "fields": _food(text).model_dump(mode="json")},
                           {"listingType": ListingType.FLOWER.value, "fields": _flower(text).model_dump(mode="json")}],
                "requiresUserConfirmation": True, "clarificationNeeded": _food(text).quantityKg is None or _flower(text).quantityKg is None}
    kind = ListingType.FLOWER if has_flower else ListingType.FOOD
    return parse_waste_listing(text, kind)
