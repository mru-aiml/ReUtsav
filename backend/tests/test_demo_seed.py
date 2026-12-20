"""Startup demo-data initialization tests (opt-in, development + local_json only).

These tests exercise the real startup hook (create_app -> maybe_seed_demo_data),
the idempotency marker, user-data isolation, and the fail-safe behavior.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.demo_seed import (
    DEMO_FOOD_ELIGIBLE_NAME,
    DEMO_FLOWER_MARIGOLD_NAME,
    DEMO_SEED_MARKER_ENTITY,
    DEMO_WEDDING_NAME,
    demo_seed_enabled,
)
from app.main import create_app


def _settings(store_path: Path, **overrides) -> Settings:
    defaults = dict(
        app_env="development",
        storage_backend="local_json",
        local_storage_path=str(store_path),
        allow_demo_seed=True,
        cookie_secure=False,
        rate_limit_enabled=True,
        rate_limit_login_max=50,
        rate_limit_register_max=50,
        rate_limit_api_max=500,
        cursor_signing_secret="test-secret-signing-key-at-least-24-chars",
        cors_allowed_origins="http://localhost:5173,http://localhost:5175",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def seeded_env(tmp_path: Path, monkeypatch):
    """First startup with the demo configuration enabled."""
    monkeypatch.setenv("DEMO_SEED_PASSWORD", "DemoSeedTestPass123!")
    store = tmp_path / "store.json"
    cfg = _settings(store)
    app = create_app(cfg)
    with TestClient(app) as tc:
        yield app, tc, store, cfg


def _table_sizes(app) -> dict[str, int]:
    store = app.state.db.local_store
    return store.read(lambda d: {t: len(d[t]) for t in ("users", "organizations", "weddings", "food", "flowers", "requests", "audit")})


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------
def test_gate_requires_exact_demo_configuration(tmp_path: Path):
    assert demo_seed_enabled(_settings(tmp_path / "a.json")) is True
    assert demo_seed_enabled(_settings(tmp_path / "b.json", app_env="testing")) is False
    assert demo_seed_enabled(_settings(tmp_path / "c.json", storage_backend="dynamodb")) is False
    assert demo_seed_enabled(_settings(tmp_path / "d.json", allow_demo_seed=False)) is False
    # Production can never carry the flag at all (existing config guardrail).
    with pytest.raises(ValidationError):
        _settings(tmp_path / "e.json", app_env="production", storage_backend="dynamodb", allow_demo_seed=True)
    prod_settings = Settings(
        app_env="production",
        storage_backend="dynamodb",
        allow_demo_seed=False,
        cookie_secure=True,
        cursor_signing_secret="test-secret-signing-key-at-least-24-chars",
    )
    assert demo_seed_enabled(prod_settings) is False


def test_no_seeding_when_flag_disabled(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", "DemoSeedTestPass123!")
    app = create_app(_settings(tmp_path / "store.json", allow_demo_seed=False))
    sizes = _table_sizes(app)
    assert sizes["users"] == 0 and sizes["weddings"] == 0 and sizes["food"] == 0


# ---------------------------------------------------------------------------
# First startup seeds the full dataset
# ---------------------------------------------------------------------------
def test_startup_seeds_full_demo_dataset(seeded_env):
    app, tc, store, cfg = seeded_env
    db = app.state.db

    assert tc.get("/health").status_code == 200

    # Accounts: three demo users, verified partner orgs, and no admin anywhere.
    org = db.users.get_by_email("priya@example.com")
    ngo = db.users.get_by_email("help@annapurna.org")
    rec = db.users.get_by_email("hello@phool.in")
    assert org and ngo and rec
    assert org["role"] == "ORGANIZER" and ngo["role"] == "NGO" and rec["role"] == "RECYCLER"
    assert ngo["verificationStatus"] == "VERIFIED" and rec["verificationStatus"] == "VERIFIED"
    assert all(str(u.get("passwordHash", "")).startswith("$argon2id$") for u in (org, ngo, rec))
    admin_users = [u for u in db.users.list_all_for_admin(limit=50)[0] if u.get("role") == "ADMIN"]
    assert admin_users == []

    # Organizations: both verified and demo-marked.
    ngo_org = db.organizations.get_by_id("org_demo_ngo_1")
    rec_org = db.organizations.get_by_id("org_demo_rec_1")
    assert ngo_org and rec_org
    assert ngo_org["verificationStatus"] == "VERIFIED" and rec_org["verificationStatus"] == "VERIFIED"
    assert "DEMO" in ngo_org["operationalNotes"].upper()

    # Wedding + listings.
    weddings, _ = db.weddings.list_by_organizer(org["userId"])
    assert len(weddings) == 1 and weddings[0]["weddingName"] == DEMO_WEDDING_NAME
    food_items, _ = db.food.query_by_organizer(org["userId"])
    assert len(food_items) == 2
    eligible = next(x for x in food_items if x["foodName"] == DEMO_FOOD_ELIGIBLE_NAME)
    pending = next(x for x in food_items if x["foodName"] != DEMO_FOOD_ELIGIBLE_NAME)
    assert eligible["safetyStatus"] == "ELIGIBLE"
    assert pending["safetyStatus"] == "PENDING_REVIEW"
    flowers, _ = db.flowers.query_by_organizer(org["userId"])
    assert len(flowers) == 2
    marigold = next(x for x in flowers if x["flowerType"] == DEMO_FLOWER_MARIGOLD_NAME)

    # Recovery records: one COMPLETED (food) and one PENDING (flowers).
    reqs_ngo, _ = db.requests.query_by_recipient(ngo["userId"])
    reqs_rec, _ = db.requests.query_by_recipient(rec["userId"])
    assert len(reqs_ngo) == 1 and reqs_ngo[0]["status"] == "COMPLETED"
    assert sorted(reqs_ngo[0]["confirmedBy"]) == ["ORGANIZER", "PARTNER"]
    assert len(reqs_rec) == 1 and reqs_rec[0]["status"] == "PENDING"

    # Quantity bookkeeping stays consistent after the completed recovery.
    eligible_after = db.food.get_by_id(eligible["foodId"])
    assert eligible_after["quantityAvailable"] == 19.0
    assert eligible_after["quantityReserved"] == 0.0
    assert eligible_after["listingStatus"] == "AVAILABLE"
    marigold_after = db.flowers.get_by_id(marigold["flowerId"])
    assert marigold_after["quantityAvailable"] == 6.0
    assert marigold_after["quantityReserved"] == 4.0
    assert marigold_after["listingStatus"] == "PARTIALLY_RESERVED"

    # Impact is derived from the confirmed completion; partners counted from verified orgs.
    impact = app.state.services.impact.platform()
    assert impact["foodKg"] == 6.0
    assert impact["completedCount"] == 1
    assert impact["donations"] == 1
    assert impact["partners"] == 2

    # Marker audit event exists.
    marker_items, _ = db.audit.list_by_entity(DEMO_SEED_MARKER_ENTITY)
    assert len(marker_items) == 1

    # No plaintext password anywhere in the persisted store.
    raw = json.loads(Path(cfg.local_storage_path).read_text(encoding="utf-8"))
    assert "DemoSeedTestPass123!" not in json.dumps(raw)


# ---------------------------------------------------------------------------
# Idempotency across restarts
# ---------------------------------------------------------------------------
def test_second_startup_does_not_duplicate(seeded_env):
    app, tc, store, cfg = seeded_env
    first = _table_sizes(app)

    app2 = create_app(cfg)  # simulated restart against the same store file
    second = _table_sizes(app2)

    assert second["users"] == first["users"] == 3
    assert second["organizations"] == first["organizations"] == 2
    assert second["weddings"] == first["weddings"] == 1
    assert second["food"] == first["food"] == 2
    assert second["flowers"] == first["flowers"] == 2
    assert second["requests"] == first["requests"] == 2

    db2 = app2.state.db
    marker_items, _ = db2.audit.list_by_entity(DEMO_SEED_MARKER_ENTITY)
    assert len(marker_items) == 1  # marker written once, seeding short-circuits afterwards

    # The eligible demo listing keeps its review state and quantities.
    org = db2.users.get_by_email("priya@example.com")
    food_items, _ = db2.food.query_by_organizer(org["userId"])
    eligible = next(x for x in food_items if x["foodName"] == DEMO_FOOD_ELIGIBLE_NAME)
    assert eligible["safetyStatus"] == "ELIGIBLE"
    assert eligible["quantityAvailable"] == 19.0


# ---------------------------------------------------------------------------
# User-created records survive restarts untouched
# ---------------------------------------------------------------------------
def test_user_records_survive_restart(seeded_env):
    app, tc, store, cfg = seeded_env

    reg = tc.post(
        "/api/v1/auth/register",
        json={"name": "Real Organizer", "email": "real.org@example.com", "password": "SafePassword123!", "role": "ORGANIZER", "city": "Pune"},
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["token"]
    hdr = {"Authorization": f"Bearer {token}"}

    wedding = tc.post(
        "/api/v1/weddings",
        json={"weddingName": "My Real Wedding", "eventDate": "2027-01-10", "venueName": "Real Venue", "city": "Pune", "guestCount": 200},
        headers=hdr,
    )
    assert wedding.status_code in (200, 201), wedding.text
    wedding_id = wedding.json()["weddingId"]

    food = tc.post(
        "/api/v1/food",
        json={
            "weddingId": wedding_id,
            "foodName": "My Real Listing",
            "category": "VEG",
            "quantityKg": 8,
            "preparedAt": "2027-01-10T10:00:00Z",
            "storageCondition": "Refrigerated",
            "storageDetails": "Sealed containers",
            "recoveryMode": "DONATE",
            "pickupDeadline": "2027-01-10T20:00:00Z",
            "city": "Pune",
        },
        headers=hdr,
    )
    assert food.status_code in (200, 201), food.text
    food_id = food.json()["foodId"]
    real_user_id = reg.json()["user"]["userId"]

    # Restart the application against the same store.
    app2 = create_app(cfg)
    db2 = app2.state.db

    kept_wedding = db2.weddings.get_by_id(wedding_id)
    kept_food = db2.food.get_by_id(food_id)
    assert kept_wedding and kept_wedding["weddingName"] == "My Real Wedding"
    assert kept_food and kept_food["foodName"] == "My Real Listing"
    assert kept_food["organizerId"] == real_user_id

    # Demo dataset was not duplicated and the user's records are not mixed into it.
    assert _table_sizes(app2)["users"] == 4  # 3 demo + 1 real
    demo_org = db2.users.get_by_email("priya@example.com")
    demo_weddings, _ = db2.weddings.list_by_organizer(demo_org["userId"])
    assert len(demo_weddings) == 1
    user_weddings, _ = db2.weddings.list_by_organizer(real_user_id)
    assert len(user_weddings) == 1 and user_weddings[0]["weddingId"] == wedding_id


# ---------------------------------------------------------------------------
# Fail-safe: seeding problems must never block startup
# ---------------------------------------------------------------------------
def test_seed_failure_does_not_block_startup(tmp_path: Path, monkeypatch):
    import app.demo_seed as demo_seed

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated seeding failure")

    monkeypatch.setattr(demo_seed, "seed_demo_data", _boom)
    app = create_app(_settings(tmp_path / "store.json"))
    with TestClient(app) as tc:
        assert tc.get("/health").status_code == 200
