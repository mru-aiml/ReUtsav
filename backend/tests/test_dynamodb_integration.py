"""Real boto3 DynamoDB integration tests using moto (mock_aws).

Exercises the exact production DynamoDBRepositories path:
- All 11 tables and GSIs from app.database.schema
- Atomic TransactWriteItems for email uniqueness & quantity reservation
- ConditionExpression optimistic concurrency
- Signed opaque cursor pagination
- Database unavailability handling & /health/ready 503
- Production config guardrails
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
from pydantic import ValidationError

from app.core.config import Settings
from app.database.repositories.base import VersionConflictError
from app.database.schema import TTL_TABLES, get_table_definitions, table_name
from app.main import create_app


PREFIX = "reutsav-test-"
REGION = "ap-south-1"


def _future(hours: int = 6) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _create_all_tables(client) -> None:
    for spec in get_table_definitions(PREFIX):
        client.create_table(**spec)
    for key, ttl_attr in TTL_TABLES.items():
        client.update_time_to_live(
            TableName=table_name(PREFIX, key),
            TimeToLiveSpecification={"Enabled": True, "AttributeName": ttl_attr},
        )


def _dynamo_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="testing",
        storage_backend="dynamodb",
        aws_region=REGION,
        dynamodb_table_prefix=PREFIX,
        cookie_secure=False,
        rate_limit_enabled=True,
        rate_limit_login_max=20,
        rate_limit_register_max=50,
        rate_limit_api_max=500,
        cursor_signing_secret="test-secret-signing-key-at-least-24-chars",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def dynamo_app():
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = REGION
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)
        resource = boto3.resource("dynamodb", region_name=REGION)
        _create_all_tables(client)
        cfg = _dynamo_settings()
        app = create_app(cfg, boto_resource=resource, boto_client=client)
        with TestClient(app) as tc:
            yield app, tc


def _register(tc: TestClient, name: str, email: str, role: str, city: str = "Pune", **extra):
    res = tc.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPassword1!", "role": role, "city": city, **extra},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_admin(app, tc: TestClient, email: str = "admin@test.in") -> str:
    reg = _register(tc, "Test Admin", email, "ORGANIZER", "Pune")
    uid = reg["user"]["userId"]
    u = app.state.db.users.get_by_id(uid)
    app.state.db.users.update(uid, {"role": "ADMIN", "roles": ["ADMIN"]}, expected_version=int(u["version"]))
    return reg["token"]


def test_production_guardrails_reject_unsafe_config():
    with pytest.raises(ValidationError, match="dynamodb"):
        Settings(
            app_env="production",
            storage_backend="local_json",
            cookie_secure=True,
            cursor_signing_secret="x" * 32,
        )
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            app_env="production",
            storage_backend="dynamodb",
            cookie_secure=False,
            cursor_signing_secret="x" * 32,
        )
    with pytest.raises(ValidationError, match="CURSOR_SIGNING_SECRET"):
        Settings(
            app_env="production",
            storage_backend="dynamodb",
            cookie_secure=True,
            cursor_signing_secret="short",
        )
    with pytest.raises(ValidationError, match="ALLOW_DEMO_SEED"):
        Settings(
            app_env="production",
            storage_backend="dynamodb",
            cookie_secure=True,
            cursor_signing_secret="x" * 32,
            allow_demo_seed=True,
        )


def test_dynamodb_health_and_readiness(dynamo_app):
    _app, tc = dynamo_app
    h = tc.get("/health")
    assert h.status_code == 200
    assert h.json()["storageBackend"] == "dynamodb"

    r = tc.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"
    assert r.json()["database"]["tables"] == 11


def test_dynamodb_readiness_returns_503_when_table_missing():
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)
        resource = boto3.resource("dynamodb", region_name=REGION)
        # Intentionally do NOT create tables
        app = create_app(_dynamo_settings(), boto_resource=resource, boto_client=client)
        with TestClient(app) as tc:
            r = tc.get("/health/ready")
            assert r.status_code == 503
            assert r.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_dynamodb_email_uniqueness_and_session_ttl(dynamo_app):
    app, tc = dynamo_app
    first = _register(tc, "Priya", "priya@dyn.in", "ORGANIZER")
    dup = tc.post(
        "/api/v1/auth/register",
        json={"name": "Priya Two", "email": "PRIYA@DYN.IN", "password": "StrongPassword1!", "role": "ORGANIZER", "city": "Pune"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE"

    # Session stored with hash (never raw token) and TTL > now
    from app.core.security import hash_token

    raw_token = first["token"]
    ses = app.state.db.sessions.get_by_token_hash(hash_token(raw_token))
    assert ses is not None
    assert ses["tokenHash"] != raw_token
    assert int(ses["ttl"]) > int(time.time())


def test_dynamodb_optimistic_concurrency_version_conflict(dynamo_app):
    app, tc = dynamo_app
    org = _register(tc, "Org", "org@dyn.in", "ORGANIZER")
    w = tc.post(
        "/api/v1/weddings",
        headers=_hdr(org["token"]),
        json={"eventName": "Sangeet", "eventDate": "2026-12-25", "venueName": "Hall A", "city": "Pune", "guestCount": 200},
    ).json()
    wid = w["weddingId"]
    # First update succeeds (v1 -> v2)
    app.state.db.weddings.update(wid, {"guestCount": 250}, expected_version=1)
    # Stale update using v1 fails cleanly
    with pytest.raises(VersionConflictError):
        app.state.db.weddings.update(wid, {"guestCount": 300}, expected_version=1)


def test_dynamodb_pagination_and_tampered_cursor(dynamo_app):
    _app, tc = dynamo_app
    org = _register(tc, "Org Pag", "pag@dyn.in", "ORGANIZER")
    hdr = _hdr(org["token"])
    for i in range(4):
        res = tc.post(
            "/api/v1/weddings",
            headers=hdr,
            json={"eventName": f"Event {i}", "eventDate": "2026-12-25", "venueName": "Hall", "city": "Pune", "guestCount": 100},
        )
        assert res.status_code == 201

    p1 = tc.get("/api/v1/weddings?limit=2", headers=hdr)
    assert p1.status_code == 200
    assert len(p1.json()["items"]) == 2
    nt = p1.json()["nextToken"]
    assert nt

    p2 = tc.get(f"/api/v1/weddings?limit=2&nextToken={nt}", headers=hdr)
    assert p2.status_code == 200
    assert len(p2.json()["items"]) == 2

    bad = tc.get("/api/v1/weddings?limit=2&nextToken=tampered-invalid-cursor", headers=hdr)
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_CURSOR"


def test_dynamodb_atomic_quantity_reservation_and_duplicate_block(dynamo_app):
    app, tc = dynamo_app
    admin_tok = _make_admin(app, tc)
    org = _register(tc, "Host", "host@dyn.in", "ORGANIZER")
    ngo1 = _register(tc, "NGO One", "ngo1@dyn.in", "NGO", supportedCategories=["VEG", "RICE"])
    ngo2 = _register(tc, "NGO Two", "ngo2@dyn.in", "NGO", supportedCategories=["VEG", "RICE"])

    # Admin verifies both NGOs
    for n in (ngo1, ngo2):
        rv = tc.patch(f"/api/v1/users/{n['user']['userId']}/verify", headers=_hdr(admin_tok), json={"verificationStatus": "VERIFIED"})
        assert rv.status_code == 200

    # Organizer creates wedding + 10 kg food listing
    w = tc.post(
        "/api/v1/weddings",
        headers=_hdr(org["token"]),
        json={"eventName": "Reception", "eventDate": "2026-12-26", "venueName": "Royal Lawn", "city": "Pune", "guestCount": 300},
    ).json()
    food = tc.post(
        "/api/v1/food",
        headers=_hdr(org["token"]),
        json={
            "weddingId": w["weddingId"],
            "foodName": "Veg Pulao",
            "category": "VEG",
            "quantityAvailable": 10,
            "preparedAt": datetime.now(timezone.utc).isoformat(),
            "storageDetails": "Kept sealed in insulated hot containers at 65C",
            "servingState": "UNTOUCHED_SEALED",
            "recoveryMode": "DONATE",
            "pickupDeadline": _future(6),
            "city": "Pune",
        },
    ).json()
    fid = food["foodId"]

    # Admin approves safety review
    rev = tc.post(
        f"/api/v1/food/{fid}/safety-review",
        headers=_hdr(admin_tok),
        json={"decision": "ELIGIBLE", "reason": "Checklist verified"},
    )
    assert rev.status_code == 200

    # NGO 1 reserves 6 kg (leaves 4 kg)
    r1 = tc.post(
        "/api/v1/requests",
        headers={**_hdr(ngo1["token"]), "Idempotency-Key": "idem-1"},
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 6},
    )
    assert r1.status_code == 201, r1.text

    # Duplicate active request by NGO 1 is blocked atomically
    r1_dup = tc.post(
        "/api/v1/requests",
        headers=_hdr(ngo1["token"]),
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 2},
    )
    assert r1_dup.status_code == 409
    assert r1_dup.json()["error"]["code"] == "DUPLICATE"

    # NGO 2 cannot over-reserve remaining 4 kg with a 5 kg request
    r2_over = tc.post(
        "/api/v1/requests",
        headers=_hdr(ngo2["token"]),
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 5},
    )
    assert r2_over.status_code == 422

    # NGO 2 reserves exact remaining 4 kg -> listing becomes RESERVED
    r2 = tc.post(
        "/api/v1/requests",
        headers=_hdr(ngo2["token"]),
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 4},
    )
    assert r2.status_code == 201

    updated_food = tc.get(f"/api/v1/food/{fid}", headers=_hdr(org["token"])).json()
    assert updated_food["quantityAvailable"] == 0
    assert updated_food["quantityReserved"] == 10
    assert updated_food["listingStatus"] == "RESERVED"

    # Rejecting NGO 2's request releases the 4 kg atomically
    rej = tc.patch(
        f"/api/v1/requests/{r2.json()['requestId']}",
        headers=_hdr(org["token"]),
        json={"status": "REJECTED", "reason": "Timing conflict"},
    )
    assert rej.status_code == 200
    after_rej = tc.get(f"/api/v1/food/{fid}", headers=_hdr(org["token"])).json()
    assert after_rej["quantityAvailable"] == 4
    assert after_rej["quantityReserved"] == 6
    assert after_rej["listingStatus"] == "PARTIALLY_RESERVED"


def test_dynamodb_end_to_end_concurrent_reservation_no_overbooking(dynamo_app):
    app, tc = dynamo_app
    admin_tok = _make_admin(app, tc, "adm_race@dyn.in")
    org = _register(tc, "Host Race", "host_race@dyn.in", "ORGANIZER")
    w = tc.post(
        "/api/v1/weddings",
        headers=_hdr(org["token"]),
        json={"eventName": "Race Wedding", "eventDate": "2026-12-26", "venueName": "Hall", "city": "Pune", "guestCount": 200},
    ).json()
    fl = tc.post(
        "/api/v1/flowers",
        headers=_hdr(org["token"]),
        json={
            "weddingId": w["weddingId"],
            "flowerType": "Marigold",
            "quantityAvailable": 10,
            "condition": "GOOD",
            "contamination": ["NONE"],
            "recoveryMode": "DONATE",
            "pickupDeadline": _future(8),
            "city": "Pune",
        },
    ).json()
    fl_id = fl["flowerId"]

    rec_tokens = []
    for i in range(4):
        rec = _register(tc, f"Rec {i}", f"rec{i}@dyn.in", "RECYCLER", supportedCategories=["MARIGOLD"])
        tc.patch(f"/api/v1/users/{rec['user']['userId']}/verify", headers=_hdr(admin_tok), json={"verificationStatus": "VERIFIED"})
        rec_tokens.append(rec["token"])

    def attempt(tok: str) -> int:
        res = tc.post(
            "/api/v1/requests",
            headers=_hdr(tok),
            json={"listingId": fl_id, "listingType": "FLOWER", "requestedQuantity": 10},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=4) as ex:
        statuses = list(ex.map(attempt, rec_tokens))

    # Exactly ONE winner must reserve the 10 kg; all others get 409/422
    assert statuses.count(201) == 1
    assert all(s in (201, 409, 422) for s in statuses)
