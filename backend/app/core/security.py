"""Phase 1 security primitives: Argon2id, legacy SHA-256 migration, opaque sessions, CSRF."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Tuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)

ALGO_ARGON2ID = "argon2id"
ALGO_LEGACY_SHA256 = "legacy_sha256"


def hash_password(password: str) -> Tuple[str, str]:
    """Hash a plaintext password using Argon2id."""
    return _hasher.hash(password), ALGO_ARGON2ID


def verify_password(password: str, stored_hash: str, algo: str = ALGO_ARGON2ID) -> Tuple[bool, bool]:
    """Verify password.

    Returns (is_valid, needs_rehash).
    Legacy unsalted SHA-256 hashes are accepted once to allow transparent Argon2id migration on login.
    """
    if not stored_hash:
        return False, False
    if algo == ALGO_LEGACY_SHA256 or (len(stored_hash) == 64 and not stored_hash.startswith("$argon2")):
        candidate = hashlib.sha256(password.encode("utf-8")).hexdigest()
        valid = hmac.compare_digest(candidate, stored_hash)
        return valid, valid  # Always upgrade legacy hashes on valid login
    try:
        valid = _hasher.verify(stored_hash, password)
        needs_rehash = valid and _hasher.check_needs_rehash(stored_hash)
        return valid, needs_rehash
    except (VerifyMismatchError, InvalidHashError):
        return False, False


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Hash opaque session/CSRF tokens with SHA-256 before persistence or comparison."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token_hash(raw_token: str, expected_hash: str) -> bool:
    if not raw_token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(raw_token), expected_hash)


def hash_ip(ip_address: str, salt: str) -> str:
    return hmac.new(salt.encode("utf-8"), (ip_address or "unknown").encode("utf-8"), hashlib.sha256).hexdigest()[:24]
