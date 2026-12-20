"""Development-only illustrative demo seed script.

Refuses to run when APP_ENV=production or ALLOW_DEMO_SEED is not true.
All passwords are hashed with Argon2id (never stored in plaintext).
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
from app.models.enums import normalize_city


def seed_demo_data() -> None:
    settings = get_settings()
    if settings.app_env == "production" or not settings.allow_demo_seed:
        raise RuntimeError("Demo seeding is forbidden unless APP_ENV!=production and ALLOW_DEMO_SEED=true.")

    db = DatabaseContainer(settings)
    ts = datetime.now(timezone.utc).isoformat()
    pw_hash, pw_algo = hash_password(os.getenv("DEMO_SEED_PASSWORD", "DemoPass#1234"))

    accounts = [
        ("usr_demo_org_1", "Priya Sharma", "priya@example.com", "ORGANIZER", "Pune", "VERIFIED", None),
        ("usr_demo_adm_1", "ReUtsav Admin", "admin@reutsav.in", "ADMIN", "Pune", "VERIFIED", None),
        ("usr_demo_ngo_1", "Annapurna Foundation", "help@annapurna.org", "NGO", "Pune", "VERIFIED", "org_demo_ngo_1"),
        ("usr_demo_rec_1", "Phool Upcycle Co.", "hello@phool.in", "RECYCLER", "Pune", "VERIFIED", "org_demo_rec_1"),
    ]
    orgs = {
        "org_demo_ngo_1": {
            "organizationId": "org_demo_ngo_1",
            "ownerUserId": "usr_demo_ngo_1",
            "organizationName": "Annapurna Foundation",
            "organizationType": "NGO",
            "city": "Pune",
            "cityLower": normalize_city("Pune"),
            "address": "Demo Service Area, Pune",
            "serviceAreas": ["pune"],
            "contactEmail": "help@annapurna.org",
            "contactPhone": "",
            "verificationStatus": "VERIFIED",
            "verificationCitySort": "VERIFIED#pune#org_demo_ngo_1",
            "verificationNotes": "Illustrative demo seed partner",
            "supportedCategories": ["VEG", "NON_VEG", "RICE", "CURRY", "BREAD"],
            "acceptedConditions": [],
            "acceptedContamination": [],
            "minCapacityKg": 1.0,
            "maxCapacityKg": 150.0,
            "supportsDonation": True,
            "supportsCommercial": True,
            "distanceKm": 3.1,
            "pickupHours": "08:00-23:00",
            "operationalNotes": "DEMO RECORD",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        },
        "org_demo_rec_1": {
            "organizationId": "org_demo_rec_1",
            "ownerUserId": "usr_demo_rec_1",
            "organizationName": "Phool Upcycle Co.",
            "organizationType": "RECYCLER",
            "city": "Pune",
            "cityLower": normalize_city("Pune"),
            "address": "Demo Recycling Unit, Pune",
            "serviceAreas": ["pune"],
            "contactEmail": "hello@phool.in",
            "contactPhone": "",
            "verificationStatus": "VERIFIED",
            "verificationCitySort": "VERIFIED#pune#org_demo_rec_1",
            "verificationNotes": "Illustrative demo seed partner",
            "supportedCategories": ["MARIGOLD", "ROSE", "MIXED"],
            "acceptedConditions": ["GOOD", "FAIR", "MIXED"],
            "acceptedContamination": ["NONE", "THREAD"],
            "minCapacityKg": 2.0,
            "maxCapacityKg": 200.0,
            "supportsDonation": True,
            "supportsCommercial": True,
            "distanceKm": 4.2,
            "pickupHours": "07:00-21:00",
            "operationalNotes": "DEMO RECORD",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        },
    }

    for uid, name, email, role, city, ver, org_id in accounts:
        org = orgs.get(org_id) if org_id else None
        user = {
            "userId": uid,
            "name": name,
            "email": email,
            "phone": "",
            "passwordHash": pw_hash,
            "passwordAlgo": pw_algo,
            "role": role,
            "roles": [role],
            "accountStatus": "ACTIVE",
            "verificationStatus": ver,
            "verified": ver == "VERIFIED",
            "organizationId": org_id,
            "organizationName": org["organizationName"] if org else None,
            "city": city,
            "accepts": org["supportedCategories"] if org else [],
            "distanceKm": org["distanceKm"] if org else None,
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }
        try:
            db.tx.register_user_with_email_lock(user, org=org)
            print(f"[seeded] {email} ({role})")
        except DuplicateRecordError:
            print(f"[exists] {email}")


if __name__ == "__main__":
    seed_demo_data()
