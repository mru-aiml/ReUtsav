"""Authentication and DB-backed opaque session service (Phase 1 + Phase 2)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.config import Settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.permissions import public_user
from app.core.security import (
    ALGO_ARGON2ID,
    generate_opaque_token,
    hash_ip,
    hash_password,
    hash_token,
    verify_password,
    verify_token_hash,
)
from app.database.connection import DatabaseContainer
from app.database.repositories.base import DuplicateRecordError, VersionConflictError
from app.models.enums import normalize_city, normalize_contamination
from app.schemas.auth import LoginIn, RegisterIn
from app.services.audit import AuditService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _nid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class AuthService:
    def __init__(self, db: DatabaseContainer, settings: Settings, audit: AuditService) -> None:
        self.db = db
        self.settings = settings
        self.audit = audit

    def register(self, payload: RegisterIn, user_agent: str = "", ip: str = "", correlation_id: str = "") -> dict[str, Any]:
        ts = _now()
        user_id = _nid("usr")
        role = payload.role
        assert role is not None
        pw_hash, pw_algo = hash_password(payload.password)

        is_partner = role in ("NGO", "RECYCLER")
        ver_status = "PENDING" if is_partner else "VERIFIED"
        org_id = _nid("org") if is_partner else None

        org_record: Optional[dict[str, Any]] = None
        if is_partner and org_id:
            org_name = (payload.organizationName or payload.name).strip()
            default_cats = ["VEG"] if role == "NGO" else ["MARIGOLD", "ROSE"]
            cats = [c.strip().upper() for c in (payload.supportedCategories or default_cats) if c.strip()]
            contam = normalize_contamination(payload.acceptedContamination or ["NONE"])
            service_areas = sorted({normalize_city(a) for a in (payload.serviceAreas or [payload.city]) if a.strip()})
            org_record = {
                "organizationId": org_id,
                "ownerUserId": user_id,
                "organizationName": org_name,
                "organizationType": role,
                "city": payload.city,
                "cityLower": normalize_city(payload.city),
                "address": (payload.address or "").strip(),
                "serviceAreas": service_areas,
                "contactEmail": payload.email,
                "contactPhone": (payload.phone or "").strip(),
                "verificationStatus": "PENDING",
                "verificationCitySort": f"PENDING#{normalize_city(payload.city)}#{org_id}",
                "verificationNotes": "",
                "supportedCategories": cats,
                "acceptedConditions": ["GOOD", "FAIR", "MIXED"],
                "acceptedContamination": contam,
                "minCapacityKg": 1.0,
                "maxCapacityKg": float(payload.maxCapacityKg or 100.0),
                "supportsDonation": True,
                "supportsCommercial": True,
                "distanceKm": 5.0,
                "pickupHours": "",
                "operationalNotes": "",
                "createdAt": ts,
                "updatedAt": ts,
                "version": 1,
            }

        user_record: dict[str, Any] = {
            "userId": user_id,
            "name": payload.name,
            "email": payload.email,
            "phone": (payload.phone or "").strip(),
            "passwordHash": pw_hash,
            "passwordAlgo": pw_algo,
            "role": role,
            "roles": [role],
            "accountStatus": "ACTIVE",
            "verificationStatus": ver_status,
            "verified": ver_status == "VERIFIED",
            "organizationId": org_id,
            "organizationName": org_record["organizationName"] if org_record else None,
            "city": payload.city,
            "accepts": org_record["supportedCategories"] if org_record else [],
            "distanceKm": org_record["distanceKm"] if org_record else None,
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }

        try:
            self.db.tx.register_user_with_email_lock(user_record, org=org_record)
        except DuplicateRecordError as exc:
            raise ConflictError("DUPLICATE", "Email already registered") from exc

        session_bundle = self._create_session(user_record, user_agent=user_agent, ip=ip)
        self.audit.record(
            actor_id=user_id,
            action="USER_REGISTERED",
            resource_type="USER",
            resource_id=user_id,
            metadata={"role": role, "city": payload.city, "organizationId": org_id},
            correlation_id=correlation_id,
        )
        return {
            "success": True,
            "token": session_bundle["raw_token"],
            "csrfToken": session_bundle["raw_csrf"],
            "expiresAt": session_bundle["session"]["expiresAt"],
            "user": public_user(user_record, include_private=True),
            "organization": org_record,
        }

    def login(self, payload: LoginIn, user_agent: str = "", ip: str = "", correlation_id: str = "") -> dict[str, Any]:
        user = self.db.users.get_by_email(payload.email)
        if not user:
            # Constant-ish rejection without revealing account existence
            raise UnauthorizedError("Invalid email or password")

        stored_hash = user.get("passwordHash") or user.get("pw") or ""
        algo = user.get("passwordAlgo") or ("legacy_sha256" if "pw" in user and not user.get("passwordHash") else ALGO_ARGON2ID)
        valid, needs_rehash = verify_password(payload.password, stored_hash, algo)
        if not valid:
            self.audit.record(
                actor_id=user["userId"],
                action="LOGIN_FAILED",
                resource_type="USER",
                resource_id=user["userId"],
                metadata={"reason": "bad_password"},
                correlation_id=correlation_id,
            )
            raise UnauthorizedError("Invalid email or password")

        if user.get("accountStatus", "ACTIVE") != "ACTIVE":
            raise UnauthorizedError("Your account is suspended or inactive")

        # Transparent legacy SHA-256 -> Argon2id migration on successful login
        if needs_rehash:
            new_hash, new_algo = hash_password(payload.password)
            try:
                user = self.db.users.update(
                    user["userId"],
                    {
                        "passwordHash": new_hash,
                        "passwordAlgo": new_algo,
                        "pw": None,
                        "updatedAt": _now(),
                    },
                    expected_version=int(user.get("version", 1)),
                )
                self.audit.record(
                    actor_id=user["userId"],
                    action="PASSWORD_HASH_MIGRATED",
                    resource_type="USER",
                    resource_id=user["userId"],
                    metadata={"fromAlgo": algo, "toAlgo": new_algo},
                    correlation_id=correlation_id,
                )
            except VersionConflictError:
                pass

        session_bundle = self._create_session(user, user_agent=user_agent, ip=ip)
        self.audit.record(
            actor_id=user["userId"],
            action="LOGIN_SUCCEEDED",
            resource_type="SESSION",
            resource_id=session_bundle["session"]["sessionId"],
            metadata={"via": "password"},
            correlation_id=correlation_id,
        )
        return {
            "success": True,
            "token": session_bundle["raw_token"],
            "csrfToken": session_bundle["raw_csrf"],
            "expiresAt": session_bundle["session"]["expiresAt"],
            "user": public_user(user, include_private=True),
        }

    def _create_session(self, user: dict[str, Any], user_agent: str = "", ip: str = "") -> dict[str, Any]:
        ts_dt = datetime.now(timezone.utc)
        exp_dt = ts_dt + timedelta(hours=self.settings.session_ttl_hours)
        raw_token = generate_opaque_token(32)
        raw_csrf = generate_opaque_token(24)
        session_id = _nid("ses")
        session = {
            "sessionId": session_id,
            "userId": user["userId"],
            "role": user["role"],
            "tokenHash": hash_token(raw_token),
            "csrfTokenHash": hash_token(raw_csrf),
            "createdAt": ts_dt.isoformat(),
            "expiresAt": exp_dt.isoformat(),
            "ttl": int(exp_dt.timestamp()),
            "lastActivityAt": ts_dt.isoformat(),
            "revokedAt": None,
            "userAgent": (user_agent or "")[:200],
            "ipHash": hash_ip(ip, self.settings.cursor_signing_secret),
        }
        self.db.sessions.put_new(session)
        return {"session": session, "raw_token": raw_token, "raw_csrf": raw_csrf}

    def resolve_session(self, raw_token: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """Validate opaque session token against persistent Sessions table."""
        if not raw_token or len(raw_token) < 20:
            raise UnauthorizedError("Invalid session token")
        token_hash = hash_token(raw_token)
        session = self.db.sessions.get_by_token_hash(token_hash)
        if not session:
            raise UnauthorizedError("Invalid or expired session")
        if session.get("revokedAt"):
            raise UnauthorizedError("Session has been revoked")
        expires_at = datetime.fromisoformat(session["expiresAt"].replace("Z", "+00:00"))
        if expires_at <= datetime.now(timezone.utc):
            raise UnauthorizedError("Session has expired")

        user = self.db.users.get_by_id(session["userId"])
        if not user:
            raise UnauthorizedError("Account no longer exists")
        if user.get("accountStatus", "ACTIVE") != "ACTIVE":
            raise UnauthorizedError("Account is not active")

        # Update lastActivityAt lazily (> 60s since last touch) to minimize writes
        try:
            last = datetime.fromisoformat(session["lastActivityAt"].replace("Z", "+00:00"))
            if (datetime.now(timezone.utc) - last).total_seconds() > 60:
                self.db.sessions.touch(session["sessionId"], _now())
        except Exception:
            pass
        return user, session

    def verify_csrf(self, session: dict[str, Any], csrf_header: Optional[str]) -> bool:
        return verify_token_hash(csrf_header or "", session.get("csrfTokenHash", ""))

    def logout(self, session: dict[str, Any], correlation_id: str = "") -> None:
        self.db.sessions.revoke(session["sessionId"], _now())
        self.audit.record(
            actor_id=session["userId"],
            action="LOGOUT",
            resource_type="SESSION",
            resource_id=session["sessionId"],
            correlation_id=correlation_id,
        )

    def logout_all(self, user_id: str, correlation_id: str = "") -> int:
        count = self.db.sessions.revoke_all_for_user(user_id, _now())
        self.audit.record(
            actor_id=user_id,
            action="LOGOUT_ALL_SESSIONS",
            resource_type="USER",
            resource_id=user_id,
            metadata={"revokedCount": count},
            correlation_id=correlation_id,
        )
        return count
