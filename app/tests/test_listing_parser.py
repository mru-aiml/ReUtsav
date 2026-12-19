import pytest
from pydantic import ValidationError

from app.tools.listing_parser import parse_waste_listing

def test_food_only():
    data = parse_waste_listing("20 kg of leftover rice prepared at 5 pm and kept refrigerated", "FOOD")
    assert data["fields"]["foodName"] == "Rice"
    assert data["fields"]["quantityKg"] == 20
    assert data["fields"]["preparedAt"] == "5 pm"
    assert "city" in data["fields"]["missingFields"]

def test_flower_only():
    data = parse_waste_listing("15 kg of marigold flowers, fresh, some plastic strings", "FLOWER")
    assert data["fields"]["flowerType"] == "Marigold"
    assert data["fields"]["contamination"] == ["PLASTIC", "STRING"]

def test_combined_extracts_distinct_quantities():
    data = parse_waste_listing("20 kg of leftover rice and 15 kg of marigold flowers")
    food, flower = data["drafts"]
    assert food["fields"]["quantityKg"] == 20
    assert flower["fields"]["quantityKg"] == 15

def test_missing_quantity_is_explicit():
    data = parse_waste_listing("Some leftover rice", "FOOD")
    assert data["fields"]["quantityKg"] is None
    assert "quantityKg" in data["fields"]["missingFields"]

def test_ambiguous_quantity_requests_clarification():
    data = parse_waste_listing("around 15 marigold flowers", "FLOWER")
    assert data["clarificationNeeded"]
    assert data["fields"]["quantityKg"] is None

def test_unknown_contamination_remains_unknown():
    data = parse_waste_listing("15 kg marigold flowers, wire may be mixed in", "FLOWER")
    assert "UNKNOWN" in data["fields"]["contamination"]

def test_negative_quantity_is_rejected():
    with pytest.raises(ValidationError):
        parse_waste_listing("-2 kg rice", "FOOD")

def test_mixed_units_convert_to_kg():
    data = parse_waste_listing("500 g rice", "FOOD")
    assert data["fields"]["quantityKg"] == 0.5
