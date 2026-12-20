"""Opt-in demo data initialization for development deployments.

The deployed hackathon demo runs with local JSON storage and no Render Shell,
so demo content cannot be seeded manually. This module initializes a small,
fictional demo dataset automatically when the application starts and ALL of
these conditions hold:

    APP_ENV=development  AND  STORAGE_BACKEND=local_json  AND  ALLOW_DEMO_SEED=true

Design rules (details in audit/DEMO_DATA_INITIALIZATION_REPORT.md):

- Idempotent: a persistent marker audit event short-circuits the full seed on
  later startups; every record creation is additionally guarded by existence
  checks and the repositories' duplicate errors, so partial runs resume
  without duplicating or overwriting anything.
- Password reconciliation: on every gated startup the three demo accounts'
  password hashes are re-checked against DEMO_SEED_PASSWORD and repaired when
  stale (e.g. when the first seed ran before DEMO_SEED_PASSWORD was set).
  Reconciliation touches ONLY the known synthetic demo user IDs/emails whose
  stored userId matches the demo spec exactly; normal users are never touched.
- Never touches user-created records: demo content lives exclusively under
  dedicated demo accounts; existing records are only read, never updated
  (the single exception is completing the safety-review state of a demo food
  listing that a previous partial run left pending).
- No ADMIN account and no published default password: demo account passwords
  come from DEMO_SEED_PASSWORD when set; otherwise a one-time random password
  is generated and logged once to the server log (visible only to the
  deployment owner). The startup auto-seed never creates an ADMIN account.
- All content is created through the existing services/repositories, so
  validation, audit trails, notifications, quantity reservations, and impact
  aggregation stay consistent.
- Fails safe: any seeding error is logged and application startup continues.
"""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.api.deps import ServiceContainer
from app.core.config import Settings
from app.core.security import ALGO_ARGON2ID, hash_password, verify_password
from app.database.connection import DatabaseContainer
from app.database.repositories.base import DuplicateRecordError, VersionConflictError
from app.models.enums import normalize_city
from app.schemas.listing import FlowerIn, FoodIn
from app.schemas.request import RequestIn, RequestPatch
from app.schemas.wedding import WeddingIn

DEMO_ORGANIZER_USER_ID = "usr_demo_org_1"
DEMO_NGO_USER_ID = "usr_demo_ngo_1"
DEMO_RECYCLER_USER_ID = "usr_demo_rec_1"
DEMO_NGO_ORG_ID = "org_demo_ngo_1"
DEMO_RECYCLER_ORG_ID = "org_demo_rec_1"
DEMO_ADMIN_USER_ID = "usr_demo_adm_1"  # CLI seed script only; never created at startup

DEMO_SEED_MARKER_ENTITY = "DEMO_SEED"
DEMO_SEED_MARKER_ACTION = "DEMO_DATA_SEEDED"
DEMO_RECORD_NOTE = "DEMO RECORD — synthetic demo data; never a real commitment."

DEMO_WEDDING_NAME = "Sharma Family Wedding (Demo)"
DEMO_FOOD_ELIGIBLE_NAME = "Party Rice Buffet (Demo)"
DEMO_FOOD_PENDING_NAME = "Festival Sweets Platter (Demo)"
DEMO_FLOWER_MARIGOLD_NAME = "Marigold Garlands (Demo)"
DEMO_FLOWER_ROSE_NAME = "Rose Petals (Demo)"


@dataclass(frozen=True)
class DemoAccountSpec:
    user_id: str
    name: str
    email: str
    role: str
    city: str
    organization_id: Optional[str] = None
    verification_status: str = "VERIFIED"


# Startup auto-seed accounts. Deliberately excludes any ADMIN account.
DEMO_ACCOUNTS: tuple[DemoAccountSpec, ...] = (
    DemoAccountSpec(DEMO_ORGANIZER_USER_ID, "Priya Sharma", "priya@example.com", "ORGANIZER", "Pune"),
    DemoAccountSpec(DEMO_NGO_USER_ID, "Annapurna Foundation", "help@annapurna.org", "NGO", "Pune", DEMO_NGO_ORG_ID),
    DemoAccountSpec(DEMO_RECYCLER_USER_ID, "Phool Upcycle Co.", "hello@phool.in", "RECYCLER", "Pune", DEMO_RECYCLER_ORG_ID),
)

DEMO_ADMIN_SPEC = DemoAccountSpec(DEMO_ADMIN_USER_ID, "ReUtsav Admin", "admin@reutsav.in", "ADMIN", "Pune")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def demo_seed_enabled(settings: Settings) -> bool:
    """True only for the exact demo configuration: development + local_json + explicit flag."""
    return (
        settings.app_env == "development"
        and settings.storage_backend == "local_json"
        and settings.allow_demo_seed
    )


def build_demo_org_records(ts: str) -> dict[str, dict[str, Any]]:
    """Verified NGO/recycler organization records mirroring the registration service shape."""
    return {
        DEMO_NGO_ORG_ID: {
            "organizationId": DEMO_NGO_ORG_ID,
            "ownerUserId": DEMO_NGO_USER_ID,
            "organizationName": "Annapurna Foundation",
            "organizationType": "NGO",
            "city": "Pune",
            "cityLower": normalize_city("Pune"),
            "address": "Demo Service Area, Pune",
            "serviceAreas": ["pune"],
            "contactEmail": "help@annapurna.org",
            "contactPhone": "",
            "verificationStatus": "VERIFIED",
            "verificationCitySort": f"VERIFIED#pune#{DEMO_NGO_ORG_ID}",
            "verificationNotes": DEMO_RECORD_NOTE,
            "supportedCategories": ["VEG", "NON_VEG", "RICE", "CURRY", "BREAD"],
            "acceptedConditions": [],
            "acceptedContamination": [],
            "minCapacityKg": 1.0,
            "maxCapacityKg": 150.0,
            "supportsDonation": True,
            "supportsCommercial": True,
            "distanceKm": 3.1,
            "pickupHours": "08:00-23:00",
            "operationalNotes": DEMO_RECORD_NOTE,
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        },
        DEMO_RECYCLER_ORG_ID: {
            "organizationId": DEMO_RECYCLER_ORG_ID,
            "ownerUserId": DEMO_RECYCLER_USER_ID,
            "organizationName": "Phool Upcycle Co.",
            "organizationType": "RECYCLER",
            "city": "Pune",
            "cityLower": normalize_city("Pune"),
            "address": "Demo Recycling Unit, Pune",
            "serviceAreas": ["pune"],
            "contactEmail": "hello@phool.in",
            "contactPhone": "",
            "verificationStatus": "VERIFIED",
            "verificationCitySort": f"VERIFIED#pune#{DEMO_RECYCLER_ORG_ID}",
            "verificationNotes": DEMO_RECORD_NOTE,
            "supportedCategories": ["MARIGOLD", "ROSE", "MIXED"],
            "acceptedConditions": ["GOOD", "FAIR", "MIXED"],
            "acceptedContamination": ["NONE", "THREAD"],
            "minCapacityKg": 2.0,
            "maxCapacityKg": 200.0,
            "supportsDonation": True,
            "supportsCommercial": True,
            "distanceKm": 4.2,
            "pickupHours": "07:00-21:00",
            "operationalNotes": DEMO_RECORD_NOTE,
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        },
    }


def build_demo_user_record(
    spec: DemoAccountSpec,
    pw_hash: str,
    pw_algo: str,
    org: Optional[dict[str, Any]],
    ts: str,
) -> dict[str, Any]:
    """User record mirroring the registration service shape (Argon2id hash only, never plaintext)."""
    return {
        "userId": spec.user_id,
        "name": spec.name,
        "email": spec.email,
        "phone": "",
        "passwordHash": pw_hash,
        "passwordAlgo": pw_algo,
        "role": spec.role,
        "roles": [spec.role],
        "accountStatus": "ACTIVE",
        "verificationStatus": spec.verification_status,
        "verified": spec.verification_status == "VERIFIED",
        "organizationId": spec.organization_id,
        "organizationName": org["organizationName"] if org else None,
        "city": spec.city,
        "accepts": org["supportedCategories"] if org else [],
        "distanceKm": org["distanceKm"] if org else None,
        "createdAt": ts,
        "updatedAt": ts,
        "version": 1,
    }


def ensure_demo_accounts(
    db: DatabaseContainer,
    pw_hash: str,
    pw_algo: str,
    specs: tuple[DemoAccountSpec, ...] = DEMO_ACCOUNTS,
) -> tuple[list[DemoAccountSpec], list[DemoAccountSpec]]:
    """Create any missing demo accounts (with organizations). Returns (created, existing).

    Existing accounts are never modified; duplicates are treated as already-existing.
    """
    ts = _now()
    orgs = build_demo_org_records(ts)
    created: list[DemoAccountSpec] = []
    existing: list[DemoAccountSpec] = []
    for spec in specs:
        if db.users.get_by_email(spec.email):
            existing.append(spec)
            continue
        org = orgs.get(spec.organization_id) if spec.organization_id else None
        user = build_demo_user_record(spec, pw_hash, pw_algo, org, ts)
        try:
            db.tx.register_user_with_email_lock(user, org=org)
            created.append(spec)
        except DuplicateRecordError:
            existing.append(spec)
    return created, existing


def demo_seed_password() -> str:
    """Configured demo password (empty string when unset). Never logged verbatim."""
    return os.getenv("DEMO_SEED_PASSWORD", "").strip()


def reconcile_demo_account_passwords(
    db: DatabaseContainer,
    password: str,
    logger: Optional[logging.Logger] = None,
    services: Optional[ServiceContainer] = None,
) -> dict[str, Any]:
    """Repair demo account password hashes so they match ``password``.

    Safety rules (strictly enforced):
    - Only the three synthetic demo specs in DEMO_ACCOUNTS are considered.
    - An account is only modified when its stored userId equals the demo spec's
      userId AND its email equals the demo spec email. A record occupying a demo
      email under a different userId (e.g. a real registered user) is never
      touched; it is skipped with a warning instead.
    - Accounts whose stored hash already verifies against ``password`` are left
      untouched (no write, no version bump).
    - When ``password`` is empty (DEMO_SEED_PASSWORD unset) nothing is modified.

    Returns a summary dict. Never logs passwords or hashes.
    """
    log = logger or logging.getLogger("reutsav.demo_seed")
    summary: dict[str, Any] = {
        "checked": 0,
        "alreadyCorrect": [],
        "reconciled": [],
        "missing": [],
        "skippedForeignRecord": [],
        "skippedNoPassword": not bool(password),
    }
    if not password:
        return summary

    for spec in DEMO_ACCOUNTS:
        user = db.users.get_by_email(spec.email)
        summary["checked"] += 1
        if user is None:
            summary["missing"].append(spec.email)
            log.info("Demo account %s (%s) does not exist yet.", spec.email, spec.role)
            continue
        if str(user.get("userId", "")) != spec.user_id:
            # The demo email is occupied by a non-demo record: never touch it.
            summary["skippedForeignRecord"].append(spec.email)
            log.warning(
                "Demo email %s is held by a different user id; refusing to modify that record.",
                spec.email,
            )
            continue
        stored_hash = str(user.get("passwordHash") or "")
        algo = str(user.get("passwordAlgo") or ALGO_ARGON2ID)
        valid, _needs_rehash = verify_password(password, stored_hash, algo)
        if valid:
            summary["alreadyCorrect"].append(spec.email)
            log.info("Demo account %s (%s) exists; password already matches DEMO_SEED_PASSWORD.", spec.email, spec.role)
            continue
        new_hash, new_algo = hash_password(password)
        try:
            db.users.update(
                spec.user_id,
                {
                    "passwordHash": new_hash,
                    "passwordAlgo": new_algo,
                    "updatedAt": _now(),
                },
                expected_version=int(user.get("version", 1)),
            )
        except (VersionConflictError, DuplicateRecordError) as exc:
            summary["missing"].append(spec.email)
            log.warning("Could not reconcile demo account %s (%s): %s", spec.email, type(exc).__name__, exc)
            continue
        summary["reconciled"].append(spec.email)
        log.info(
            "Demo account %s (%s) existed with a stale password hash; reconciled to DEMO_SEED_PASSWORD.",
            spec.email,
            spec.role,
        )

    if summary["reconciled"] and services is not None:
        services.audit.record(
            actor_id="system",
            action="DEMO_PASSWORD_RECONCILED",
            resource_type="DEMO_SEED",
            resource_id=DEMO_SEED_MARKER_ENTITY,
            metadata={"accounts": summary["reconciled"]},
        )
    return summary


def demo_seed_marker_present(db: DatabaseContainer) -> bool:
    """Marker check via the persistent audit trail (no TTL on audit events)."""
    items, _ = db.audit.list_by_entity(DEMO_SEED_MARKER_ENTITY, limit=1)
    return bool(items)


def _ensure_demo_wedding(db: DatabaseContainer, services: ServiceContainer, organizer: dict[str, Any]) -> tuple[str, str]:
    """Create the demo wedding or reuse one from a previous partial run. Returns (wedding_id, state)."""
    now = datetime.now(timezone.utc)
    items, _ = db.weddings.list_by_organizer(organizer["userId"], limit=50)
    for w in items:
        if w.get("eventName") == DEMO_WEDDING_NAME or w.get("weddingName") == DEMO_WEDDING_NAME:
            return str(w["weddingId"]), "reused"
    wedding = services.weddings.create(
        organizer,
        WeddingIn(
            eventName=DEMO_WEDDING_NAME,
            eventDate=(now + timedelta(days=4)).date().isoformat(),
            venueName="Demo Banquet Hall, Pune",
            city="Pune",
            guestCount=450,
        ),
        correlation_id=DEMO_SEED_MARKER_ENTITY,
    )
    return str(wedding["weddingId"]), "created"


def _ensure_demo_food_listings(
    db: DatabaseContainer,
    services: ServiceContainer,
    organizer: dict[str, Any],
    wedding_id: str,
    ts: str,
) -> dict[str, Any]:
    """Create (or reuse) demo food listings. The first is marked ELIGIBLE so the
    partner recovery flow works without an admin reviewer on a fresh instance;
    the second stays PENDING_REVIEW to exercise the human-review workflow.
    Returns {"eligible": record|None, "pending": record|None}."""
    now = datetime.now(timezone.utc)
    existing, _ = db.food.query_by_organizer(organizer["userId"], limit=50)
    by_name = {str(x.get("foodName", "")): x for x in existing}

    specs = (
        {
            "key": "eligible",
            "foodName": DEMO_FOOD_ELIGIBLE_NAME,
            "category": "RICE",
            "quantity": 25.0,
            "deadline": (now + timedelta(hours=72)).isoformat(),
            "eligible": True,
        },
        {
            "key": "pending",
            "foodName": DEMO_FOOD_PENDING_NAME,
            "category": "SWEETS",
            "quantity": 12.0,
            "deadline": (now + timedelta(hours=96)).isoformat(),
            "eligible": False,
        },
    )

    result: dict[str, Any] = {}
    for spec in specs:
        found = by_name.get(spec["foodName"])
        if found:
            record = db.food.get_by_id(str(found["foodId"])) or found
            if spec["eligible"] and record.get("safetyStatus") == "PENDING_REVIEW":
                # Resume a previous partial run: complete the demo safety-review state.
                db.food.update(
                    str(record["foodId"]),
                    {
                        "safetyStatus": "ELIGIBLE",
                        "reviewedAt": ts,
                        "reviewReason": f"Pre-reviewed synthetic listing for demo deployments. {DEMO_RECORD_NOTE}",
                        "updatedAt": ts,
                    },
                    expected_version=int(record.get("version", 1)),
                )
                record = db.food.get_by_id(str(record["foodId"])) or record
            result[spec["key"]] = record
            continue

        created = services.food.create(
            organizer,
            FoodIn(
                weddingId=wedding_id,
                foodName=spec["foodName"],
                category=spec["category"],
                quantityAvailable=spec["quantity"],
                preparedAt=ts,
                storageCondition=f"Refrigerated in sealed containers — {DEMO_RECORD_NOTE}",
                storageDetails=f"Kept covered and refrigerated immediately after the demo event. {DEMO_RECORD_NOTE}",
                servingState="UNTOUCHED_COVERED",
                recoveryMode="DONATE",
                pickupDeadline=spec["deadline"],
                city="Pune",
            ),
            correlation_id=DEMO_SEED_MARKER_ENTITY,
        )
        if spec["eligible"]:
            db.food.update(
                str(created["foodId"]),
                {
                    "safetyStatus": "ELIGIBLE",
                    "reviewedAt": ts,
                    "reviewReason": f"Pre-reviewed synthetic listing for demo deployments. {DEMO_RECORD_NOTE}",
                    "updatedAt": ts,
                },
                expected_version=int(created.get("version", 1)),
            )
            created = db.food.get_by_id(str(created["foodId"])) or created
        result[spec["key"]] = created
    return result


def _ensure_demo_flower_listings(
    db: DatabaseContainer,
    services: ServiceContainer,
    organizer: dict[str, Any],
    wedding_id: str,
) -> dict[str, Any]:
    """Create (or reuse) demo flower listings compatible with the demo recycler.
    Returns {"marigold": record|None, "rose": record|None}."""
    now = datetime.now(timezone.utc)
    existing, _ = db.flowers.query_by_organizer(organizer["userId"], limit=50)
    by_name = {str(x.get("flowerType", "")): x for x in existing}

    specs = (
        {
            "key": "marigold",
            "flowerType": DEMO_FLOWER_MARIGOLD_NAME,
            "condition": "GOOD",
            "contamination": ["NONE"],
            "quantity": 10.0,
            "recoveryMode": "DONATE",
        },
        {
            "key": "rose",
            "flowerType": DEMO_FLOWER_ROSE_NAME,
            "condition": "MIXED",
            "contamination": ["THREAD"],
            "quantity": 6.0,
            "recoveryMode": "SELL",
        },
    )

    result: dict[str, Any] = {}
    for spec in specs:
        found = by_name.get(spec["flowerType"])
        if found:
            result[spec["key"]] = db.flowers.get_by_id(str(found["flowerId"])) or found
            continue
        payload: dict[str, Any] = {
            "weddingId": wedding_id,
            "flowerType": spec["flowerType"],
            "quantityAvailable": spec["quantity"],
            "condition": spec["condition"],
            "contamination": spec["contamination"],
            "contaminationNotes": DEMO_RECORD_NOTE,
            "recoveryMode": spec["recoveryMode"],
            "pickupDeadline": (now + timedelta(hours=72)).isoformat(),
            "city": "Pune",
        }
        if spec["recoveryMode"] == "SELL":
            payload["askingPrice"] = 150.0
        result[spec["key"]] = services.flowers.create(organizer, FlowerIn(**payload), correlation_id=DEMO_SEED_MARKER_ENTITY)
    return result


def _ensure_demo_requests(
    db: DatabaseContainer,
    services: ServiceContainer,
    organizer: dict[str, Any],
    ngo: dict[str, Any],
    recycler: dict[str, Any],
    food_id: Optional[str],
    marigold_id: Optional[str],
) -> dict[str, Any]:
    """Create demo recovery requests. Only requests created in this run are driven
    through the lifecycle; pre-existing requests are left exactly as they are.

    - NGO requests 6 kg of the ELIGIBLE food listing and the full two-party
      confirmation runs, producing a COMPLETED recovery and real impact data.
    - Recycler requests 4 kg of the marigold listing and is left PENDING so the
      organizer can practice the accept/confirm flow live.
    """
    summary: dict[str, Any] = {"created": 0, "reused": 0, "completed": False}
    ts = _now()

    if food_id:
        existing = db.requests.query_by_listing(food_id)
        if existing:
            summary["reused"] += 1
        else:
            req = services.requests.create(
                ngo,
                RequestIn(
                    listingId=food_id,
                    listingType="FOOD",
                    requestedQuantity=6.0,
                    notes=f"Demo recovery — Annapurna Foundation collection. {DEMO_RECORD_NOTE}",
                ),
                correlation_id=DEMO_SEED_MARKER_ENTITY,
            )
            summary["created"] += 1
            request_id = str(req["requestId"])
            services.requests.transition(
                organizer,
                request_id,
                RequestPatch(status="ACCEPTED", pickupTime=ts, pickupNotes="Demo pickup window"),
                correlation_id=DEMO_SEED_MARKER_ENTITY,
            )
            services.requests.confirm_handover(
                organizer, request_id, notes=f"Organizer confirmed demo handover. {DEMO_RECORD_NOTE}",
                correlation_id=DEMO_SEED_MARKER_ENTITY,
            )
            services.requests.confirm_handover(
                ngo, request_id, notes=f"Partner confirmed demo handover. {DEMO_RECORD_NOTE}",
                correlation_id=DEMO_SEED_MARKER_ENTITY,
            )
            summary["completed"] = True

    if marigold_id:
        existing = db.requests.query_by_listing(marigold_id)
        if existing:
            summary["reused"] += 1
        else:
            services.requests.create(
                recycler,
                RequestIn(
                    listingId=marigold_id,
                    listingType="FLOWER",
                    requestedQuantity=4.0,
                    notes=f"Demo recovery — Phool Upcycle Co. evaluation. {DEMO_RECORD_NOTE}",
                ),
                correlation_id=DEMO_SEED_MARKER_ENTITY,
            )
            summary["created"] += 1
    return summary


def seed_demo_data(db: DatabaseContainer, services: ServiceContainer, logger: Optional[logging.Logger] = None) -> dict[str, Any]:
    """Run the full idempotent demo seed. Callers must gate-check first (see demo_seed_enabled).

    Returns a summary dict. Safe to re-run: every step skips records that already exist.
    """
    log = logger or logging.getLogger("reutsav.demo_seed")
    ts = _now()

    env_password = demo_seed_password()
    generated_password = not env_password
    password = env_password or secrets.token_urlsafe(12)
    pw_hash, pw_algo = hash_password(password)

    created_accounts, existing_accounts = ensure_demo_accounts(db, pw_hash, pw_algo)
    # Repair hashes of accounts left over from earlier partial runs (they were
    # never modified by ensure_demo_accounts). Freshly created accounts already
    # match and are verified no-ops here.
    password_summary = reconcile_demo_account_passwords(
        db, env_password, logger=log, services=services if env_password else None
    )
    if generated_password and created_accounts:
        # The one-time credential is shown only in the server log (deployment-owner
        # access). It is never stored, committed, or sent to the browser.
        log.warning(
            "Demo accounts created with a one-time generated password (server-log only): %s. "
            "Set DEMO_SEED_PASSWORD to choose your own value.",
            password,
        )

    organizer = db.users.get_by_email("priya@example.com")
    ngo_user = db.users.get_by_email("help@annapurna.org")
    recycler_user = db.users.get_by_email("hello@phool.in")
    if not organizer or not ngo_user or not recycler_user:
        raise RuntimeError("Demo accounts could not be resolved after seeding.")

    wedding_id, wedding_state = _ensure_demo_wedding(db, services, organizer)
    food = _ensure_demo_food_listings(db, services, organizer, wedding_id, ts)
    flowers = _ensure_demo_flower_listings(db, services, organizer, wedding_id)
    requests_summary = _ensure_demo_requests(
        db,
        services,
        organizer,
        ngo_user,
        recycler_user,
        str(food["eligible"]["foodId"]) if food.get("eligible") else None,
        str(flowers["marigold"]["flowerId"]) if flowers.get("marigold") else None,
    )

    services.audit.record(
        actor_id="system",
        action=DEMO_SEED_MARKER_ACTION,
        resource_type="DEMO_SEED",
        resource_id=DEMO_SEED_MARKER_ENTITY,
        metadata={
            "accountsCreated": [s.email for s in created_accounts],
            "accountsExisting": [s.email for s in existing_accounts],
            "wedding": wedding_state,
            "requests": requests_summary,
        },
    )

    return {
        "accountsCreated": len(created_accounts),
        "accountsExisting": len(existing_accounts),
        "passwordReconciliation": password_summary,
        "wedding": wedding_state,
        "foodListings": {k: ("created" if v else None) for k, v in food.items()},
        "flowerListings": {k: ("created" if v else None) for k, v in flowers.items()},
        "requests": requests_summary,
    }


def maybe_seed_demo_data(
    db: DatabaseContainer,
    services: ServiceContainer,
    settings: Settings,
    logger: Optional[logging.Logger] = None,
) -> None:
    """Startup entry point. Seeds demo data only for the exact demo configuration.

    When the marker audit event is already present the full seed is skipped, but
    demo account password hashes are still reconciled against DEMO_SEED_PASSWORD
    (strictly limited to the known synthetic demo accounts) so a store seeded
    before the password env var was set can still be logged into. Never crashes
    startup.
    """
    log = logger or logging.getLogger("reutsav.demo_seed")
    if not demo_seed_enabled(settings):
        log.debug(
            "Automatic demo seeding disabled (requires APP_ENV=development, "
            "STORAGE_BACKEND=local_json, ALLOW_DEMO_SEED=true)."
        )
        return
    log.info("Automatic demo seeding enabled (development + local_json + ALLOW_DEMO_SEED=true).")
    try:
        if demo_seed_marker_present(db):
            log.info("Demo seed marker present; skipping full seed. Reconciling demo account passwords only.")
            env_password = demo_seed_password()
            if not env_password:
                log.warning(
                    "DEMO_SEED_PASSWORD is not set; existing demo account passwords cannot be "
                    "reconciled. Set DEMO_SEED_PASSWORD and restart to repair demo logins."
                )
            summary = reconcile_demo_account_passwords(db, env_password, logger=log, services=services)
            log.info("Demo password reconciliation on startup: %s", summary)
            return
        summary = seed_demo_data(db, services, logger=log)
        log.info("Demo data initialized for hackathon demo deployment: %s", summary)
    except Exception as exc:  # fail safe: demo seeding must never block startup
        log.warning("Demo data initialization failed (%s): %s", type(exc).__name__, exc)
