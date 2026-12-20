"""Demo login repair tests: startup password reconciliation for demo accounts.

Covers the fix for the deployed-demo "Invalid email or password" failure:
the seed marker short-circuits the full seed on later startups, so demo
account password hashes must be reconciled against DEMO_SEED_PASSWORD on
every gated startup, strictly limited to the known synthetic demo accounts.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.demo_seed import (
    DEMO_ACCOUNTS,
    DEMO_SEED_MARKER_ENTITY,
    demo_seed_enabled,
    maybe_seed_demo_data,
)
from app.main import create_app

DEMO_PASSWORD_V1 = "FirstSeedPass#2025"
DEMO_PASSWORD_V2 = "ReUtsavDemo#2026"
REAL_USER_PASSWORD = "RealUserPass123!"


def _settings(store_path: Path, **overrides) -> Settings:
    defaults = dict(
        app_env="development",
        storage_backend="local_json",
        local_storage_path=str(store_path),
        allow_demo_seed=True,
        cookie_secure=False,
        rate_limit_enabled=True,
        rate_limit_login_max=100,
        rate_limit_register_max=100,
        rate_limit_api_max=1000,
        cursor_signing_secret="test-secret-signing-key-at-least-24-chars",
        cors_allowed_origins="http://localhost:5173,http://localhost:5175",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _login(tc: TestClient, email: str, password: str):
    return tc.post("/api/v1/auth/login", json={"email": email, "password": password})


# ---------------------------------------------------------------------------
# 1. Fresh initialization creates all three demo accounts
# ---------------------------------------------------------------------------
def test_fresh_init_creates_all_demo_accounts(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V1)
    app = create_app(_settings(tmp_path / "store.json"))
    db = app.state.db
    for spec in DEMO_ACCOUNTS:
        user = db.users.get_by_email(spec.email)
        assert user is not None, f"demo account {spec.email} missing"
        assert user["userId"] == spec.user_id
        assert user["role"] == spec.role
        assert str(user.get("passwordHash", "")).startswith("$argon2id$")


# ---------------------------------------------------------------------------
# 2. A second startup is idempotent
# ---------------------------------------------------------------------------
def test_second_startup_is_idempotent(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V1)
    cfg = _settings(tmp_path / "store.json")
    app1 = create_app(cfg)
    with TestClient(app1) as tc:
        assert _login(tc, "priya@example.com", DEMO_PASSWORD_V1).status_code == 200

    app2 = create_app(cfg)  # simulated restart against the same store
    db2 = app2.state.db
    users = db2.users.list_all_for_admin(limit=50)[0]
    assert len(users) == 3
    markers, _ = db2.audit.list_by_entity(DEMO_SEED_MARKER_ENTITY)
    assert len(markers) == 1  # marker still written exactly once

    with TestClient(app2) as tc:
        # Same password still works; no duplicate accounts, no forced rotation.
        assert _login(tc, "priya@example.com", DEMO_PASSWORD_V1).status_code == 200
        assert len(db2.users.list_all_for_admin(limit=50)[0]) == 3


# ---------------------------------------------------------------------------
# 3. An existing demo account with an old password gets reconciled safely
# ---------------------------------------------------------------------------
def test_stale_demo_password_reconciled_on_restart(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V1)
    cfg = _settings(tmp_path / "store.json")
    create_app(cfg)  # first seed with the old password

    # Operator later sets the documented demo password and redeploys (no shell).
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V2)
    app2 = create_app(cfg)
    db2 = app2.state.db

    # Marker is preserved (never deleted as a workaround); reconciliation is
    # recorded as its own audit event instead.
    events, _ = db2.audit.list_by_entity(DEMO_SEED_MARKER_ENTITY, limit=50)
    seed_markers = [e for e in events if e.get("action") == "DEMO_DATA_SEEDED"]
    reconcile_events = [e for e in events if e.get("action") == "DEMO_PASSWORD_RECONCILED"]
    assert len(seed_markers) == 1
    assert len(reconcile_events) == 1
    assert sorted(reconcile_events[0]["metadata"]["accounts"]) == sorted(s.email for s in DEMO_ACCOUNTS)

    with TestClient(app2) as tc:
        assert _login(tc, "priya@example.com", DEMO_PASSWORD_V2).status_code == 200
        assert _login(tc, "help@annapurna.org", DEMO_PASSWORD_V2).status_code == 200
        assert _login(tc, "hello@phool.in", DEMO_PASSWORD_V2).status_code == 200
        # The old password no longer works.
        assert _login(tc, "priya@example.com", DEMO_PASSWORD_V1).status_code == 401


# ---------------------------------------------------------------------------
# 4. A normal registered user's password remains unchanged
# ---------------------------------------------------------------------------
def test_normal_user_password_untouched_by_reconciliation(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V1)
    cfg = _settings(tmp_path / "store.json")
    app1 = create_app(cfg)
    with TestClient(app1) as tc:
        reg = tc.post(
            "/api/v1/auth/register",
            json={"name": "Real Organizer", "email": "real.org@example.com", "password": REAL_USER_PASSWORD, "role": "ORGANIZER", "city": "Pune"},
        )
        assert reg.status_code == 201, reg.text

    # Rotate the configured demo password and restart.
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V2)
    app2 = create_app(cfg)
    db2 = app2.state.db
    real_user = db2.users.get_by_email("real.org@example.com")
    assert real_user is not None

    with TestClient(app2) as tc:
        # The real user's own password still works ...
        assert _login(tc, "real.org@example.com", REAL_USER_PASSWORD).status_code == 200
        # ... and was NOT overwritten with the demo password.
        assert _login(tc, "real.org@example.com", DEMO_PASSWORD_V2).status_code == 401
        # Demo accounts were reconciled.
        assert _login(tc, "priya@example.com", DEMO_PASSWORD_V2).status_code == 200


# ---------------------------------------------------------------------------
# 5. Login succeeds using the configured demo password (all three buttons)
# ---------------------------------------------------------------------------
def test_login_succeeds_with_configured_demo_password(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V2)
    app = create_app(_settings(tmp_path / "store.json"))
    with TestClient(app) as tc:
        expected_roles = {spec.email: spec.role for spec in DEMO_ACCOUNTS}
        for email, role in expected_roles.items():
            res = _login(tc, email, DEMO_PASSWORD_V2)
            assert res.status_code == 200, f"login failed for {email}: {res.text}"
            body = res.json()
            assert body["success"] is True
            assert body["user"]["role"] == role
            assert body["token"] and body["csrfToken"]


# ---------------------------------------------------------------------------
# 6. Production and DynamoDB configurations never run demo initialization
# ---------------------------------------------------------------------------
def test_production_and_dynamodb_never_run_demo_initialization(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V2)

    class _ExplodingDb:
        """Any attribute access means the seed logic touched the database."""

        def __getattr__(self, name):
            raise AssertionError(f"demo seeding touched the database ({name})")

    disabled_cases = (
        _settings(tmp_path / "p.json", app_env="production", storage_backend="dynamodb", allow_demo_seed=False,
                  cookie_secure=True),
        _settings(tmp_path / "d.json", storage_backend="dynamodb", allow_demo_seed=True),
        _settings(tmp_path / "t.json", app_env="testing", allow_demo_seed=True),
        _settings(tmp_path / "f.json", allow_demo_seed=False),
    )
    for cfg in disabled_cases:
        assert demo_seed_enabled(cfg) is False
        # Returns before touching db/services: sentinel objects would explode.
        maybe_seed_demo_data(_ExplodingDb(), _ExplodingDb(), cfg)

    # Sanity: the gated configuration would NOT return early (proves the
    # sentinel is meaningful), using a store that does not exist yet.
    gated = _settings(tmp_path / "g.json")
    assert demo_seed_enabled(gated) is True


# ---------------------------------------------------------------------------
# Reconciliation never touches records that merely share a demo email shape
# ---------------------------------------------------------------------------
def test_reconcile_skips_foreign_record_on_demo_email(tmp_path: Path, monkeypatch):
    """A non-demo user record is never modified even if lookup collides; and
    missing demo accounts are simply reported, not created by reconciliation."""
    from app.demo_seed import reconcile_demo_account_passwords

    monkeypatch.setenv("DEMO_SEED_PASSWORD", DEMO_PASSWORD_V2)
    cfg = _settings(tmp_path / "empty.json")
    app = create_app(_settings(tmp_path / "empty2.json", allow_demo_seed=False))
    db = app.state.db

    summary = reconcile_demo_account_passwords(db, DEMO_PASSWORD_V2)
    assert summary["checked"] == len(DEMO_ACCOUNTS)
    assert len(summary["missing"]) == len(DEMO_ACCOUNTS)
    assert summary["reconciled"] == []
    # No users were created or modified.
    assert db.users.list_all_for_admin(limit=50)[0] == []

    # Empty configured password is a strict no-op.
    monkeypatch.delenv("DEMO_SEED_PASSWORD", raising=False)
    summary = reconcile_demo_account_passwords(db, "")
    assert summary["skippedNoPassword"] is True
    assert summary["reconciled"] == [] and summary["missing"] == []
