"""Phase 0 security regression tests for the opaque session-token fix.

Run from the repository root: python -m pytest -q
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import main as backend_main
from backend.app.main import DB, app
from backend.app.security import reset_rate_limits


@pytest.fixture()
def client():
    # Keep seeded users; reset all mutable state so tests are independent.
    for table in ("weddings", "food", "flowers", "requests", "sessions"):
        DB[table].clear()
    reset_rate_limits()
    with TestClient(app) as test_client:
        yield test_client


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "demo1234"}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_raw_user_id_bearer_is_rejected(client):
    """The historical bypass (Bearer org_1) must no longer authenticate."""
    response = client.get("/api/v1/users/me", headers=auth("org_1"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_login_issues_opaque_expiring_session_token(client):
    data = login(client, "priya@example.com")
    token = data["token"]
    assert token and token != data["user"]["userId"]
    assert len(token) >= 32

    me = client.get("/api/v1/users/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "priya@example.com"

    session = DB["sessions"][token]
    assert session["userId"] == data["user"]["userId"]
    assert datetime.fromisoformat(session["expiresAt"]) > datetime.now(timezone.utc)


def test_register_issues_opaque_token_not_raw_id(client):
    email = f"new.organizer.{uuid4().hex[:6]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "New Organizer",
            "email": email,
            "password": "strong-pass-123",
            "role": "ORGANIZER",
            "city": "Pune",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["token"] != data["user"]["userId"]
    assert client.get("/api/v1/users/me", headers=auth(data["token"])).status_code == 200
    assert client.get(
        "/api/v1/users/me", headers=auth(data["user"]["userId"])
    ).status_code == 401


def test_missing_malformed_and_expired_tokens_are_rejected(client):
    for header in (None, "org_1", "Basic org_1", "Bearer "):
        kwargs = {} if header is None else {"headers": {"Authorization": header}}
        response = client.get("/api/v1/users/me", **kwargs)
        assert response.status_code == 401, header

    token = login(client, "admin@reutsav.in")["token"]
    DB["sessions"][token]["expiresAt"] = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).isoformat()
    response = client.get("/api/v1/users/me", headers=auth(token))
    assert response.status_code == 401
    assert token not in DB["sessions"]


def test_core_food_workflow_still_works_with_session_tokens(client):
    """Regression: login -> wedding -> listing -> review -> request -> completion."""
    org = login(client, "priya@example.com")
    admin = login(client, "admin@reutsav.in")
    ngo = login(client, "help@annapurna.org")
    h_org, h_admin, h_ngo = auth(org["token"]), auth(admin["token"]), auth(ngo["token"])

    wedding = client.post(
        "/api/v1/weddings",
        json={
            "weddingName": "Phase 0 Wedding",
            "eventDate": "2026-12-25",
            "venue": "Pune",
            "guestCount": 100,
            "city": "Pune",
        },
        headers=h_org,
    )
    assert wedding.status_code == 200, wedding.text
    wedding_id = wedding.json()["weddingId"]

    food = client.post(
        "/api/v1/food",
        json={
            "weddingId": wedding_id,
            "foodName": "Surplus rice",
            "category": "VEG",
            "quantityKg": 20,
            "preparedAt": "2026-12-25T08:00:00Z",
            "storageCondition": "REFRIGERATED",
            "recoveryMode": "DONATE",
            "askingPrice": None,
            "pickupDeadline": "2026-12-25T18:00:00Z",
            "city": "Pune",
        },
        headers=h_org,
    )
    assert food.status_code == 200, food.text
    food_id = food.json()["foodId"]

    review = client.post(
        f"/api/v1/food/{food_id}/safety-review",
        json={"status": "ELIGIBLE"},
        headers=h_admin,
    )
    assert review.status_code == 200, review.text

    request = client.post(
        "/api/v1/requests",
        json={
            "listingId": food_id,
            "listingType": "FOOD",
            "requestedQuantityKg": 5,
            "offeredPrice": None,
        },
        headers=h_ngo,
    )
    assert request.status_code == 200, request.text
    request_id = request.json()["requestId"]

    accepted = client.patch(
        f"/api/v1/requests/{request_id}",
        json={"status": "ACCEPTED", "pickupTime": "2026-12-25T17:00:00Z"},
        headers=h_org,
    )
    assert accepted.status_code == 200, accepted.text

    assert client.post(f"/api/v1/requests/{request_id}/complete", headers=h_org).status_code == 200
    completed = client.post(f"/api/v1/requests/{request_id}/complete", headers=h_ngo)
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "COMPLETED"

    impact = client.get("/api/v1/impact/platform", headers=h_org)
    assert impact.status_code == 200
    assert impact.json()["foodKg"] >= 5


def test_backend_module_exposes_session_helper():
    assert callable(backend_main.issue_token)
    assert backend_main.SESSION_TTL == timedelta(hours=24)
