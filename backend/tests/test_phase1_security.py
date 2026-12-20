"""Phase 1 security regression suite.

Run from the repository root: python -m pytest -q
"""
import copy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import main as backend_main
from backend.app.main import DB, app

_SEEDED_USERS = copy.deepcopy(DB["users"])
from backend.app.security import (
    SESSION_COOKIE,
    CSRF_COOKIE,
    CSRF_HEADER,
    LOGIN_LIMIT,
    hash_password,
    reset_rate_limits,
    verify_password,
)
from app.api import router as ai_router


@pytest.fixture()
def client():
    for table in ("weddings", "food", "flowers", "requests", "sessions"):
        DB[table].clear()
    # Restore seeded users (including original password hashes) so the legacy
    # migration test cannot leak state into later tests.
    DB["users"].clear()
    DB["users"].update(copy.deepcopy(_SEEDED_USERS))
    reset_rate_limits()
    with TestClient(app) as test_client:
        yield test_client


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str, password: str = "demo1234") -> dict:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def register_user(client: TestClient, role: str, email: str | None = None) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": f"Phase1 {role}",
            "email": email or f"phase1.{role.lower()}.{uuid4().hex[:6]}@example.com",
            "password": "strong-pass-123",
            "role": role,
            "city": "Pune",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_wedding(client: TestClient, token: str) -> str:
    response = client.post(
        "/api/v1/weddings",
        json={"weddingName": "Security Wedding", "eventDate": "2026-12-25", "venue": "Pune", "guestCount": 100, "city": "Pune"},
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    return response.json()["weddingId"]


def create_food(client: TestClient, token: str, wedding_id: str) -> str:
    response = client.post(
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
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    return response.json()["foodId"]


def create_flower(client: TestClient, token: str, wedding_id: str) -> str:
    response = client.post(
        "/api/v1/flowers",
        json={
            "weddingId": wedding_id,
            "flowerId": "unused",
            "flowerType": "Marigold",
            "quantityKg": 10,
            "condition": "GOOD",
            "contamination": "NONE",
            "recoveryMode": "DONATE",
            "askingPrice": None,
            "pickupDeadline": "2026-12-25T18:00:00Z",
            "city": "Pune",
        },
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    return response.json()["flowerId"]


# ---------------------------------------------------------------------------
# Password security
# ---------------------------------------------------------------------------
def test_argon2_hashing_and_valid_invalid_credentials(client):
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$argon2id$")
    ok, needs_upgrade = verify_password(hashed, "correct horse battery staple")
    assert ok and not needs_upgrade
    assert verify_password(hashed, "wrong-password")[0] is False

    assert login(client, "priya@example.com")["user"]["email"] == "priya@example.com"
    bad = client.post("/api/v1/auth/login", json={"email": "priya@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_LOGIN"


def test_legacy_sha256_password_is_migrated_on_successful_login(client):
    user = DB["users"]["org_1"]
    user["pw"] = __import__("hashlib").sha256(b"legacy-pass").hexdigest()
    assert login(client, "priya@example.com", "legacy-pass")["success"] is True
    assert user["pw"].startswith("$argon2id$")
    assert verify_password(user["pw"], "legacy-pass")[0] is True
    bad = client.post("/api/v1/auth/login", json={"email": "priya@example.com", "password": "demo1234"})
    assert bad.status_code == 401


def test_password_hash_never_appears_in_response_or_user_payload(client):
    data = login(client, "admin@reutsav.in")
    body = str(data)
    assert "pw" not in data["user"]
    assert DB["users"]["adm_1"]["pw"] not in body
    assert "demo1234" not in body


# ---------------------------------------------------------------------------
# Session security
# ---------------------------------------------------------------------------
def test_logout_revokes_session_and_clears_cookies(client):
    data = login(client, "priya@example.com")
    token = data["token"]
    assert client.get("/api/v1/users/me", headers=auth(token)).status_code == 200

    out = client.post("/api/v1/auth/logout", headers=auth(token))
    assert out.status_code == 200
    assert token not in DB["sessions"]
    assert client.get("/api/v1/users/me", headers=auth(token)).status_code == 401
    assert all(cookie.name not in {SESSION_COOKIE, CSRF_COOKIE} for cookie in client.cookies.jar)


def test_absolute_session_expiry_is_enforced(client):
    token = login(client, "priya@example.com")["token"]
    DB["sessions"][token]["expiresAt"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    response = client.get("/api/v1/users/me", headers=auth(token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert token not in DB["sessions"]


def test_idle_and_invalid_sessions_are_rejected(client):
    token = login(client, "help@annapurna.org")["token"]
    DB["sessions"][token]["lastSeen"] = (
        datetime.now(timezone.utc) - backend_main.__dict__["IDLE_TTL"] - timedelta(seconds=1)
    ).isoformat() if "IDLE_TTL" in backend_main.__dict__ else (
        datetime.now(timezone.utc) - timedelta(minutes=31)
    ).isoformat()
    assert client.get("/api/v1/users/me", headers=auth(token)).status_code == 401
    assert token not in DB["sessions"]

    for token_value in ("org_1", "not-a-session", "Bearer org_1"):
        response = client.get("/api/v1/users/me", headers=auth(token_value))
        assert response.status_code == 401


def test_cookie_authentication_requires_csrf_for_mutations(client):
    data = login(client, "priya@example.com")
    csrf = data["csrfToken"]
    assert csrf and csrf != data["token"]

    created = client.post(
        "/api/v1/weddings",
        json={"weddingName": "Cookie Wedding", "eventDate": "2026-12-25", "venue": "Pune", "guestCount": 10, "city": "Pune"},
    )
    assert created.status_code == 403
    assert created.json()["error"]["code"] == "CSRF_FAILED"

    allowed = client.post(
        "/api/v1/weddings",
        json={"weddingName": "Cookie Wedding", "eventDate": "2026-12-25", "venue": "Pune", "guestCount": 10, "city": "Pune"},
        headers={CSRF_HEADER: csrf},
    )
    assert allowed.status_code == 200, allowed.text

    # Safe methods with cookie auth do not require CSRF.
    assert client.get("/api/v1/users/me").status_code == 200


def test_csrf_cookie_is_not_httponly_but_session_cookie_is(client):
    response = client.post("/api/v1/auth/login", json={"email": "priya@example.com", "password": "demo1234"})
    assert response.status_code == 200
    set_cookies = response.headers.get_list("set-cookie")
    session_header = next(c for c in set_cookies if c.startswith(SESSION_COOKIE + "="))
    csrf_header = next(c for c in set_cookies if c.startswith(CSRF_COOKIE + "="))
    assert "HttpOnly" in session_header
    assert "HttpOnly" not in csrf_header
    assert "SameSite=lax" in session_header


# ---------------------------------------------------------------------------
# Authorization
# ---------------------------------------------------------------------------
def test_unauthenticated_users_cannot_access_protected_endpoints(client):
    for method, path in [
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/food"),
        ("GET", "/api/v1/flowers"),
        ("GET", "/api/v1/requests"),
        ("GET", "/api/v1/weddings"),
        ("GET", "/api/v1/impact/platform"),
        ("POST", "/api/v1/auth/logout"),
    ]:
        response = client.request(method, path)
        assert response.status_code == 401, (method, path, response.text)
        assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_organizer_cannot_access_another_organizers_wedding(client):
    owner = login(client, "priya@example.com")
    other = register_user(client, "ORGANIZER")
    wedding_id = create_wedding(client, owner["token"])
    denied = client.get(f"/api/v1/weddings/{wedding_id}", headers=auth(other["token"]))
    assert denied.status_code == 403


def test_listing_detail_endpoints_enforce_visibility(client):
    org = login(client, "priya@example.com")
    admin = login(client, "admin@reutsav.in")
    ngo = login(client, "help@annapurna.org")
    rec = login(client, "hello@phool.in")
    wedding_id = create_wedding(client, org["token"])
    food_id = create_food(client, org["token"], wedding_id)
    flower_id = create_flower(client, org["token"], wedding_id)

    # Unreviewed food is visible only to its organizer and admins.
    assert client.get(f"/api/v1/food/{food_id}", headers=auth(ngo["token"])).status_code == 403
    assert client.get(f"/api/v1/food/{food_id}", headers=auth(admin["token"])).status_code == 200
    assert client.get(f"/api/v1/food/{food_id}", headers=auth(org["token"])).status_code == 200

    client.post(f"/api/v1/food/{food_id}/safety-review", json={"status": "ELIGIBLE"}, headers=auth(admin["token"]))
    assert client.get(f"/api/v1/food/{food_id}", headers=auth(ngo["token"])).status_code == 200

    # Flowers belong to recyclers; NGOs cannot read them by changing an ID.
    assert client.get(f"/api/v1/flowers/{flower_id}", headers=auth(rec["token"])).status_code == 200
    assert client.get(f"/api/v1/flowers/{flower_id}", headers=auth(ngo["token"])).status_code == 403


def test_admin_only_operations_require_admin(client):
    org = login(client, "priya@example.com")
    admin = login(client, "admin@reutsav.in")
    assert client.get("/api/v1/users", headers=auth(org["token"])).status_code == 403
    assert client.get("/api/v1/users", headers=auth(admin["token"])).status_code == 200

    wedding_id = create_wedding(client, org["token"])
    food_id = create_food(client, org["token"], wedding_id)
    review = client.post(f"/api/v1/food/{food_id}/safety-review", json={"status": "ELIGIBLE"}, headers=auth(org["token"]))
    assert review.status_code == 403
    assert client.patch(f"/api/v1/users/{DB['users']['ngo_1']['userId']}/verify", headers=auth(org["token"])).status_code == 403


def test_role_restrictions_on_mutations(client):
    ngo = login(client, "help@annapurna.org")
    org = login(client, "priya@example.com")
    assert client.post("/api/v1/weddings", json={}, headers=auth(ngo["token"])).status_code == 403
    assert client.post("/api/v1/food", json={}, headers=auth(ngo["token"])).status_code == 403
    assert client.post("/api/v1/requests", json={"listingId": "x", "listingType": "FOOD", "requestedQuantityKg": 1}, headers=auth(org["token"])).status_code == 403


def test_cross_user_request_access_is_blocked(client):
    org = login(client, "priya@example.com")
    admin = login(client, "admin@reutsav.in")
    ngo = login(client, "help@annapurna.org")
    other_org = register_user(client, "ORGANIZER")
    other_ngo = register_user(client, "NGO")
    client.patch(f"/api/v1/users/{other_ngo['user']['userId']}/verify", headers=auth(admin["token"]))

    wedding_id = create_wedding(client, org["token"])
    food_id = create_food(client, org["token"], wedding_id)
    client.post(f"/api/v1/food/{food_id}/safety-review", json={"status": "ELIGIBLE"}, headers=auth(admin["token"]))
    request = client.post(
        "/api/v1/requests",
        json={"listingId": food_id, "listingType": "FOOD", "requestedQuantityKg": 5, "offeredPrice": None},
        headers=auth(ngo["token"]),
    )
    assert request.status_code == 200, request.text
    request_id = request.json()["requestId"]

    assert client.patch(f"/api/v1/requests/{request_id}", json={"status": "ACCEPTED", "pickupTime": "2026-12-25T17:00:00Z"}, headers=auth(other_org["token"])).status_code == 403
    assert client.post(f"/api/v1/requests/{request_id}/complete", headers=auth(other_ngo["token"])).status_code == 403


def test_ai_tools_inherit_backend_authenticated_actor(client):
    """The AI router derives identity from the verified session, never request JSON."""
    ai_app = FastAPI()
    ai_app.state.reutsav_user_resolver = lambda uid: DB["users"].get(uid)
    ai_app.add_middleware(backend_main.SecurityContextMiddleware)
    ai_app.include_router(ai_router)
    ai_client = TestClient(ai_app)

    payload = {"text": "20 kg of rice", "listingType": "FOOD"}
    assert ai_client.post("/api/v1/agent/parse-listing", json=payload).status_code == 401

    org = login(client, "priya@example.com")
    ngo = login(client, "help@annapurna.org")
    allowed = ai_client.post("/api/v1/agent/parse-listing", json=payload, headers=auth(org["token"]))
    assert allowed.status_code == 200, allowed.text

    denied = ai_client.post("/api/v1/agent/parse-listing", json=payload, headers=auth(ngo["token"]))
    assert denied.status_code == 403

    forged = ai_client.post(
        "/api/v1/agent/parse-listing",
        json={**payload, "actor": {"userId": "org_1", "roles": ["ORGANIZER"]}},
        headers=auth(ngo["token"]),
    )
    assert forged.status_code in (403, 422)


# ---------------------------------------------------------------------------
# API security
# ---------------------------------------------------------------------------
def test_cors_allowlist_and_credentials(client):
    allowed = client.get("/api/v1/users/me", headers={"Authorization": "Bearer invalid", "Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed.headers.get("access-control-allow-credentials") == "true"

    denied = client.get("/api/v1/users/me", headers={"Authorization": "Bearer invalid", "Origin": "https://evil.example"})
    assert denied.headers.get("access-control-allow-origin") is None

    preflight = client.options(
        "/api/v1/weddings",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-credentials") == "true"


def test_login_rate_limit_returns_consistent_envelope(client):
    codes = []
    for _ in range(LOGIN_LIMIT + 1):
        response = client.post("/api/v1/auth/login", json={"email": "priya@example.com", "password": "wrong-password"})
        codes.append(response.status_code)
    assert codes[-1] == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"


def test_mutation_rate_limit(client, monkeypatch):
    from backend.app import security

    monkeypatch.setattr(security, "MUTATION_LIMIT", 2)
    token = login(client, "priya@example.com")["token"]
    payload = {"weddingName": "Rate Wedding", "eventDate": "2026-12-25", "venue": "Pune", "guestCount": 10, "city": "Pune"}
    statuses = [client.post("/api/v1/weddings", json=payload, headers=auth(token)).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]


def test_input_validation_bounds_and_consistent_error_shape(client):
    token = login(client, "priya@example.com")["token"]
    response = client.post(
        "/api/v1/food",
        json={
            "weddingId": "w",
            "foodName": "Rice",
            "category": "VEG",
            "quantityKg": -1,
            "preparedAt": "now",
            "storageCondition": "cold",
            "recoveryMode": "DONATE",
            "askingPrice": None,
            "pickupDeadline": "later",
            "city": "Pune",
        },
        headers=auth(token),
    )
    assert response.status_code == 422
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
