"""Trusted actor context injected by authenticated API middleware."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ActorContext:
    user_id: str
    roles: frozenset[str]

    def has_role(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))
