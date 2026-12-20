"""Comprehensive API, FoodLoop, FlowerLoop, Matching, Security, Restart Persistence & Lifecycle tests."""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import ALGO_ARGON2ID, ALGO_LEGACY_SHA256
from app.main import create_app


def _future(hours: int = 8) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _make_settings(store_path: Path, **overrides) -> Settings:
    defaults = dict(
        app_env="testing",
        storage_backend="local_json",
        local_storage_path=str(store_path),
        cookie_secure=False,
        rate_limit_enabled=True,
        rate_limit_login_max=5,
        rate_limit_login_window_seconds=300,
        rate_limit_register_max=50,
        rate_limit_api_max=500,
        cursor_signing_secret="test-secret-signing-key-at-least-24-chars",
        cors_allowed_origins="http://localhost:5173,http://localhost:5175",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def env(tmp_path: Path):
    store_path = tmp_path / "store.json"
    cfg = _make_settings(store_path)
    app = create_app(cfg)
    with TestClient(app) as tc:
        yield app, tc, store_path


def _reg(tc: TestClient, name: str, email: str, role: str, city: str = "Pune", **extra):
    res = tc.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "SafePassword123!", "role": role, "city": city, **extra},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def _promote_admin(app, uid: str) -> None:
    u = app.state.db.users.get_by_id(uid)
    app.state.db.users.update(uid, {"role": "ADMIN", "roles": ["ADMIN"]}, expected_version=int(u["version"]))


def test_ai_router_mount_scope_in_phase_3(env):
    """Phase 3 adds only the read-only parse-listing route; other AI routes stay absent."""
    _app, tc, _ = env
    spec = tc.get("/openapi.json").json()
    agent_paths = [p for p in spec["paths"] if "/agent" in p]
    assert agent_paths == ["/api/v1/agent/parse-listing"]
    methods = {"get", "post", "put", "patch", "delete", "options", "head"}
    assert sum(key in methods for key in spec["paths"][agent_paths[0]]) == 1
    assert tc.post("/api/v1/agent/chat", json={"message": "hi"}).status_code == 404
    assert tc.post("/api/v1/agent/recommendations", json={"listingId": "x"}).status_code == 404


def test_cors_allowlist_strict(env):
    _app, tc, _ = env
    ok = tc.options(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:5175", "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5175"
    assert ok.headers.get("access-control-allow-credentials") == "true"

    bad = tc.options(
        "/api/v1/auth/login",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "POST"},
    )
    assert bad.headers.get("access-control-allow-origin") is None


def test_phase_1_security_argon2_opaque_tokens_csrf_and_legacy_migration(env):
    app, tc, _ = env
    reg = _reg(tc, "Priya", "priya@sec.in", "ORGANIZER")
    uid = reg["user"]["userId"]
    stored = app.state.db.users.get_by_id(uid)

    # Argon2id hash stored; never exposed in response
    assert stored["passwordHash"].startswith("$argon2id$")
    assert "passwordHash" not in reg["user"]
    assert "pw" not in reg["user"]

    # Raw userId MUST be rejected as Bearer token
    assert tc.get("/api/v1/users/me", headers=_hdr(uid)).status_code == 401

    # Cookie-based auth requires CSRF token on mutating requests
    cookie_client = TestClient(app)
    login_res = cookie_client.post("/api/v1/auth/login", json={"email": "priya@sec.in", "password": "SafePassword123!"})
    assert login_res.status_code == 200
    assert "ru_session" in cookie_client.cookies
    assert "ru_csrf" in cookie_client.cookies

    # Read works with cookie alone
    assert cookie_client.get("/api/v1/users/me").status_code == 200
    # Mutating without X-CSRF-Token is blocked (403)
    no_csrf = cookie_client.post(
        "/api/v1/weddings",
        json={"eventName": "No CSRF", "eventDate": "2026-12-22", "venueName": "Hall", "city": "Pune", "guestCount": 100},
    )
    assert no_csrf.status_code == 403
    # Mutating with valid X-CSRF-Token succeeds (201)
    with_csrf = cookie_client.post(
        "/api/v1/weddings",
        headers={"X-CSRF-Token": cookie_client.cookies["ru_csrf"]},
        json={"eventName": "With CSRF", "eventDate": "2026-12-22", "venueName": "Hall", "city": "Pune", "guestCount": 100},
    )
    assert with_csrf.status_code == 201

    # Logout revokes session
    logout_res = cookie_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": cookie_client.cookies["ru_csrf"]})
    assert logout_res.status_code == 200
    assert tc.get("/api/v1/users/me", headers=_hdr(login_res.json()["token"])).status_code == 401

    # Legacy SHA-256 hash transparently migrates to Argon2id on login
    legacy_uid = "usr_legacy_1"
    legacy_hash = hashlib.sha256(b"demo1234").hexdigest()
    app.state.db.users.put_new(
        {
            "userId": legacy_uid,
            "name": "Legacy User",
            "email": "legacy@sec.in",
            "passwordHash": legacy_hash,
            "passwordAlgo": ALGO_LEGACY_SHA256,
            "role": "ORGANIZER",
            "roles": ["ORGANIZER"],
            "accountStatus": "ACTIVE",
            "verificationStatus": "VERIFIED",
            "verified": True,
            "city": "Pune",
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "version": 1,
        }
    )
    mig = tc.post("/api/v1/auth/login", json={"email": "legacy@sec.in", "password": "demo1234"})
    assert mig.status_code == 200
    after = app.state.db.users.get_by_id(legacy_uid)
    assert after["passwordAlgo"] == ALGO_ARGON2ID
    assert after["passwordHash"].startswith("$argon2id$")


def test_expired_session_and_logout_all_and_rate_limiting(env):
    app, tc, _ = env
    reg = _reg(tc, "User A", "a@lim.in", "ORGANIZER")
    tok1 = reg["token"]
    tok2 = tc.post("/api/v1/auth/login", json={"email": "a@lim.in", "password": "SafePassword123!"}).json()["token"]

    # Expire tok1 in DB manually
    from app.core.security import hash_token

    ses = app.state.db.sessions.get_by_token_hash(hash_token(tok1))
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    app.state.db.local_store.transact(lambda d: d["sessions"][ses["sessionId"]].update(expiresAt=past))
    assert tc.get("/api/v1/users/me", headers=_hdr(tok1)).status_code == 401

    # logout-all revokes remaining tok2
    assert tc.post("/api/v1/auth/logout-all", headers=_hdr(tok2)).status_code == 200
    assert tc.get("/api/v1/users/me", headers=_hdr(tok2)).status_code == 401

    # Rate limit triggers 429 on repeated failed logins
    codes = [
        tc.post("/api/v1/auth/login", json={"email": "victim@lim.in", "password": "wrong"}).status_code
        for _ in range(6)
    ]
    assert 429 in codes


def test_persistence_across_application_restart(tmp_path: Path):
    store = tmp_path / "restart.json"
    cfg = _make_settings(store)

    app1 = create_app(cfg)
    with TestClient(app1) as tc1:
        reg = _reg(tc1, "Persist Org", "persist@reutsav.in", "ORGANIZER")
        tok = reg["token"]
        w = tc1.post(
            "/api/v1/weddings",
            headers=_hdr(tok),
            json={"eventName": "Restart Wedding", "eventDate": "2026-12-30", "venueName": "Garden", "city": "Pune", "guestCount": 180},
        ).json()
        wid = w["weddingId"]

    # Brand-new FastAPI app instance reading the same persistent store
    app2 = create_app(cfg)
    with TestClient(app2) as tc2:
        me = tc2.get("/api/v1/users/me", headers=_hdr(tok))
        assert me.status_code == 200
        assert me.json()["user"]["email"] == "persist@reutsav.in"
        got_w = tc2.get(f"/api/v1/weddings/{wid}", headers=_hdr(tok))
        assert got_w.status_code == 200
        assert got_w.json()["eventName"] == "Restart Wedding"


def test_foodloop_safety_matching_lifecycle_impact_audit_notifications(env):
    app, tc, _ = env
    adm = _reg(tc, "Admin", "adm@flow.in", "ORGANIZER")
    _promote_admin(app, adm["user"]["userId"])
    adm_tok = adm["token"]

    org = _reg(tc, "Priya", "org@flow.in", "ORGANIZER")
    other_org = _reg(tc, "Other Org", "other@flow.in", "ORGANIZER")
    ngo_good = _reg(tc, "Annapurna", "good@ngo.in", "NGO", supportedCategories=["VEG", "RICE"], maxCapacityKg=100)
    ngo_unverified = _reg(tc, "Pending NGO", "pend@ngo.in", "NGO", supportedCategories=["VEG"], maxCapacityKg=100)
    ngo_small = _reg(tc, "Tiny NGO", "tiny@ngo.in", "NGO", supportedCategories=["VEG"], maxCapacityKg=5)
    ngo_mumbai = _reg(tc, "Mumbai NGO", "mum@ngo.in", "NGO", city="Mumbai", supportedCategories=["VEG"], maxCapacityKg=100)

    for verified in (ngo_good, ngo_small, ngo_mumbai):
        tc.patch(f"/api/v1/users/{verified['user']['userId']}/verify", headers=_hdr(adm_tok), json={"verificationStatus": "VERIFIED"})

    # Cross-user ownership check
    w = tc.post(
        "/api/v1/weddings",
        headers=_hdr(org["token"]),
        json={"eventName": "Sharma Wedding", "eventDate": "2026-12-27", "venueName": "Palace", "city": "Pune", "guestCount": 300},
    ).json()
    wid = w["weddingId"]
    assert tc.get(f"/api/v1/weddings/{wid}", headers=_hdr(other_org["token"])).status_code == 403

    # SERVED food cannot be marked ELIGIBLE
    served_food = tc.post(
        "/api/v1/food",
        headers=_hdr(org["token"]),
        json={
            "weddingId": wid,
            "foodName": "Buffet Dal",
            "category": "VEG",
            "quantityAvailable": 10,
            "preparedAt": datetime.now(timezone.utc).isoformat(),
            "storageDetails": "Was on open buffet counter",
            "servingState": "SERVED",
            "recoveryMode": "DONATE",
            "pickupDeadline": _future(4),
            "city": "Pune",
        },
    ).json()
    blocked_rev = tc.post(
        f"/api/v1/food/{served_food['foodId']}/safety-review",
        headers=_hdr(adm_tok),
        json={"decision": "ELIGIBLE", "reason": "Trying to bypass"},
    )
    assert blocked_rev.status_code == 409
    assert blocked_rev.json()["error"]["code"] == "SAFETY_RULE_BLOCKED"

    # Safe untouched food starts PENDING_REVIEW and is hidden from NGOs
    food = tc.post(
        "/api/v1/food",
        headers=_hdr(org["token"]),
        json={
            "weddingId": wid,
            "foodName": "Sealed Veg Pulao",
            "category": "VEG",
            "quantityAvailable": 20,
            "preparedAt": datetime.now(timezone.utc).isoformat(),
            "storageDetails": "Sealed trays held at 65C",
            "servingState": "UNTOUCHED_SEALED",
            "recoveryMode": "AFFORDABLE_RECOVERY",
            "askingPrice": 500,
            "pickupDeadline": _future(6),
            "city": "Pune",
        },
    ).json()
    fid = food["foodId"]
    assert food["safetyStatus"] == "PENDING_REVIEW"

    # NGO cannot see or get unreviewed food
    assert all(x["foodId"] != fid for x in tc.get("/api/v1/food", headers=_hdr(ngo_good["token"])).json()["items"])
    assert tc.get(f"/api/v1/food/{fid}", headers=_hdr(ngo_good["token"])).status_code == 403
    # Non-admin cannot review food safety
    assert tc.post(f"/api/v1/food/{fid}/safety-review", headers=_hdr(org["token"]), json={"decision": "ELIGIBLE"}).status_code == 403
    # Cannot match before review
    assert tc.post(f"/api/v1/matching/food/{fid}", headers=_hdr(org["token"])).status_code == 409

    # Admin marks food ELIGIBLE
    rev = tc.post(
        f"/api/v1/food/{fid}/safety-review",
        headers=_hdr(adm_tok),
        json={"decision": "ELIGIBLE", "reason": "Approved checklist", "checklistRef": "CHK-01"},
    )
    assert rev.status_code == 200
    assert rev.json()["safetyStatus"] == "ELIGIBLE"

    # Deterministic matching: only Annapurna matches; others have structured incompatibility reasons
    m = tc.post(f"/api/v1/matching/food/{fid}", headers=_hdr(org["token"]))
    assert m.status_code == 200
    body = m.json()
    assert [x["partnerId"] for x in body["matches"]] == [ngo_good["user"]["userId"]]
    incomp_codes = {
        i["partnerId"]: {issue["code"] for issue in i["incompatibilities"]}
        for i in body["incompatible"]
    }
    assert "PARTNER_UNVERIFIED" in incomp_codes[ngo_unverified["user"]["userId"]]
    assert "CAPACITY_EXCEEDED" in incomp_codes[ngo_small["user"]["userId"]]
    assert "OUT_OF_SERVICE_AREA" in incomp_codes[ngo_mumbai["user"]["userId"]]

    # Unverified partner cannot submit request
    unv_req = tc.post(
        "/api/v1/requests",
        headers=_hdr(ngo_unverified["token"]),
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 10},
    )
    assert unv_req.status_code == 403

    # Verified NGO requests 20 kg with offer ₹500
    req = tc.post(
        "/api/v1/requests",
        headers=_hdr(ngo_good["token"]),
        json={"listingId": fid, "listingType": "FOOD", "requestedQuantity": 20, "offeredPrice": 500},
    )
    assert req.status_code == 201
    rid = req.json()["requestId"]

    # Impact is STILL 0 before dual confirmation!
    assert tc.get("/api/v1/impact/platform").json()["foodKg"] == 0

    # Accept requires pickupTime
    assert tc.patch(f"/api/v1/requests/{rid}", headers=_hdr(org["token"]), json={"status": "ACCEPTED"}).status_code == 422

    # Accept -> Schedule -> 1st Confirm (COLLECTED) -> 2nd Confirm (COMPLETED)
    assert tc.patch(f"/api/v1/requests/{rid}", headers=_hdr(org["token"]), json={"status": "ACCEPTED", "pickupTime": _future(2)}).status_code == 200
    assert tc.post(f"/api/v1/requests/{rid}/schedule-pickup", headers=_hdr(ngo_good["token"]), json={"pickupTime": _future(3)}).json()["status"] == "PICKUP_SCHEDULED"

    c1 = tc.post(f"/api/v1/requests/{rid}/confirm-pickup", headers=_hdr(org["token"]))
    assert c1.status_code == 200
    assert c1.json()["status"] == "COLLECTED"
    # Impact STILL 0 after only one party confirms!
    assert tc.get("/api/v1/impact/platform").json()["foodKg"] == 0

    c2 = tc.post(f"/api/v1/requests/{rid}/complete", headers=_hdr(ngo_good["token"]))
    assert c2.status_code == 200
    assert c2.json()["status"] == "COMPLETED"

    # Terminal state cannot be transitioned again
    assert tc.patch(f"/api/v1/requests/{rid}", headers=_hdr(org["token"]), json={"status": "CANCELLED"}).status_code == 409

    # NOW verified impact counts 20 kg & ₹500 commercial sale
    imp = tc.get("/api/v1/impact/platform").json()
    assert imp["foodKg"] == 20
    assert imp["sales"] == 1
    assert imp["donations"] == 0
    assert imp["moneyRecovered"] == 500.0
    assert tc.get(f"/api/v1/impact/weddings/{wid}", headers=_hdr(org["token"])).json()["foodKg"] == 20
    assert tc.get(f"/api/v1/impact/weddings/{wid}", headers=_hdr(other_org["token"])).status_code == 403

    # Audit trail recorded (admin only)
    assert tc.get(f"/api/v1/audit/entities/{fid}", headers=_hdr(org["token"])).status_code == 403
    aud = tc.get(f"/api/v1/audit/entities/{fid}", headers=_hdr(adm_tok))
    assert aud.status_code == 200
    actions = {e["action"] for e in aud.json()["items"]}
    assert "FOOD_LISTING_CREATED" in actions
    assert "FOOD_SAFETY_REVIEWED" in actions

    # Organizer received notifications (review + request + completion)
    notifs = tc.get("/api/v1/notifications", headers=_hdr(org["token"])).json()["items"]
    assert any(n["type"] == "FOOD_REVIEW_UPDATED" for n in notifs)
    assert any(n["type"] == "REQUEST_CREATED" for n in notifs)
    assert any(n["type"] == "REQUEST_COMPLETED" for n in notifs)


def test_flowerloop_contamination_matching_never_routes_incompatible(env):
    app, tc, _ = env
    adm = _reg(tc, "Admin Fl", "adm@fl.in", "ORGANIZER")
    _promote_admin(app, adm["user"]["userId"])
    adm_tok = adm["token"]

    org = _reg(tc, "Host Fl", "org@fl.in", "ORGANIZER")
    rec_clean = _reg(
        tc,
        "Clean Incense Co",
        "clean@rec.in",
        "RECYCLER",
        supportedCategories=["MARIGOLD", "ROSE"],
        acceptedContamination=["NONE"],
    )
    rec_industrial = _reg(
        tc,
        "Sort & Recycle Co",
        "ind@rec.in",
        "RECYCLER",
        supportedCategories=["MARIGOLD", "ROSE"],
        acceptedContamination=["NONE", "PLASTIC", "WIRE", "FOAM"],
    )
    for r in (rec_clean, rec_industrial):
        tc.patch(f"/api/v1/users/{r['user']['userId']}/verify", headers=_hdr(adm_tok), json={"verificationStatus": "VERIFIED"})

    w = tc.post(
        "/api/v1/weddings",
        headers=_hdr(org["token"]),
        json={"eventName": "Mehendi", "eventDate": "2026-12-28", "venueName": "Lawn", "city": "Pune", "guestCount": 120},
    ).json()
    contaminated = tc.post(
        "/api/v1/flowers",
        headers=_hdr(org["token"]),
        json={
            "weddingId": w["weddingId"],
            "flowerType": "Marigold",
            "quantityAvailable": 15,
            "condition": "MIXED",
            "hasPlastic": True,
            "hasWire": True,
            "hasFoam": True,
            "contaminationNotes": "Floral foam and wires from stage decor",
            "recoveryMode": "SELL",
            "askingPrice": 250,
            "pickupDeadline": _future(10),
            "city": "Pune",
        },
    ).json()
    fl_id = contaminated["flowerId"]
    assert set(contaminated["item"]["contamination"]) == {"PLASTIC", "WIRE", "FOAM"}

    m = tc.post(f"/api/v1/matching/flowers/{fl_id}", headers=_hdr(org["token"])).json()
    # ONLY Sort & Recycle Co matches; Clean Incense Co MUST be excluded due to contamination!
    assert [x["partnerId"] for x in m["matches"]] == [rec_industrial["user"]["userId"]]
    clean_incomp = next(x for x in m["incompatible"] if x["partnerId"] == rec_clean["user"]["userId"])
    assert any(i["code"] == "CONTAMINATION_INCOMPATIBLE" for i in clean_incomp["incompatibilities"])

    # Withdraw works when no active reservation exists
    wd = tc.delete(f"/api/v1/flowers/{fl_id}", headers=_hdr(org["token"]))
    assert wd.status_code == 200
    assert wd.json()["status"] == "CANCELLED"
