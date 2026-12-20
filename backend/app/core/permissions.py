"""Centralized role-based access control and resource ownership checks."""
from __future__ import annotations

from typing import Any

from app.core.errors import ForbiddenError


def user_roles(user: dict[str, Any]) -> set[str]:
    roles = set(user.get("roles") or [])
    if user.get("role"):
        roles.add(user["role"])
    return roles


def has_role(user: dict[str, Any], *allowed_roles: str) -> bool:
    return bool(user_roles(user).intersection(allowed_roles))


def require_roles(user: dict[str, Any], *allowed_roles: str) -> None:
    if not has_role(user, *allowed_roles):
        raise ForbiddenError("Your role cannot perform this action")


def require_active_account(user: dict[str, Any]) -> None:
    if user.get("accountStatus", "ACTIVE") != "ACTIVE":
        raise ForbiddenError("Your account is not active")


def require_verified_partner(user: dict[str, Any], org: dict[str, Any] | None = None) -> None:
    user_ok = user.get("verificationStatus") == "VERIFIED" or bool(user.get("verified"))
    org_ok = True if org is None else org.get("verificationStatus") == "VERIFIED"
    if not (user_ok and org_ok):
        raise ForbiddenError("Only verified partners can perform this action")


def require_owner_or_admin(user: dict[str, Any], owner_id: str, label: str = "resource") -> None:
    if user["userId"] != owner_id and not has_role(user, "ADMIN"):
        raise ForbiddenError(f"You do not have access to this {label}")


def require_request_participant(user: dict[str, Any], req: dict[str, Any]) -> str:
    """Return actor side: ORGANIZER | PARTNER | ADMIN, or raise ForbiddenError."""
    if user["userId"] == req["organizerId"]:
        return "ORGANIZER"
    if user["userId"] == req["recipientId"]:
        return "PARTNER"
    if has_role(user, "ADMIN"):
        return "ADMIN"
    raise ForbiddenError("You are not authorized to access this request")


def public_user(user: dict[str, Any], include_private: bool = False) -> dict[str, Any]:
    """Strip secrets and optionally private contact details before returning a user record."""
    hidden = {"passwordHash", "passwordAlgo", "pw"}
    if not include_private:
        hidden.update({"phone"})
    data = {k: v for k, v in user.items() if k not in hidden}
    data["verified"] = data.get("verificationStatus") == "VERIFIED" or bool(data.get("verified"))
    return data
