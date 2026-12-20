"""Development-only illustrative demo seed script.

Refuses to run when APP_ENV=production or ALLOW_DEMO_SEED is not true.
All passwords are hashed with Argon2id (never stored in plaintext).

The shared demo account/organization definitions live in ``app.demo_seed`` so
this CLI and the startup auto-initialization stay in sync. This script
additionally seeds the local-development ADMIN account; the startup auto-seed
never creates an admin and never uses a hardcoded default password.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.connection import DatabaseContainer
from app.database.repositories.base import DuplicateRecordError
from app.demo_seed import (
    DEMO_ADMIN_SPEC,
    build_demo_user_record,
    ensure_demo_accounts,
)


def seed_demo_data() -> None:
    settings = get_settings()
    if settings.app_env == "production" or not settings.allow_demo_seed:
        raise RuntimeError("Demo seeding is forbidden unless APP_ENV!=production and ALLOW_DEMO_SEED=true.")

    db = DatabaseContainer(settings)
    pw_hash, pw_algo = hash_password(os.getenv("DEMO_SEED_PASSWORD", "DemoPass#1234"))

    created, existing = ensure_demo_accounts(db, pw_hash, pw_algo)
    for spec in created:
        print(f"[seeded] {spec.email} ({spec.role})")
    for spec in existing:
        print(f"[exists] {spec.email} ({spec.role})")

    # Local-development admin account (development tooling only).
    admin_record = build_demo_user_record(DEMO_ADMIN_SPEC, pw_hash, pw_algo, None, datetime.now(timezone.utc).isoformat())
    try:
        db.tx.register_user_with_email_lock(admin_record)
        print(f"[seeded] {DEMO_ADMIN_SPEC.email} (ADMIN)")
    except DuplicateRecordError:
        print(f"[exists] {DEMO_ADMIN_SPEC.email} (ADMIN)")


if __name__ == "__main__":
    seed_demo_data()
