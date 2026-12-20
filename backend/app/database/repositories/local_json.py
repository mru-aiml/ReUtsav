"""Persistent atomic JSON-file repositories (DEVELOPMENT & TESTING ONLY).

Mirrors DynamoDBRepositories exactly — including unique key locks, optimistic locking,
atomic multi-entity transactions, TTL expiration, and deterministic cursor pagination.
"""
from __future__ import annotations

import copy
import time
from decimal import Decimal
from typing import Any, Optional

from app.database.local_store import LocalJsonStore
from app.database.repositories.base import (
    DuplicateRecordError,
    PreconditionFailedError,
    VersionConflictError,
    paginate_in_memory_slice,
)


def _apply_fields(record: dict[str, Any], fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
    if int(record.get("version", 1)) != expected_version:
        raise VersionConflictError("Concurrent modification detected")
    for k, v in fields.items():
        if k == "version":
            continue
        if v is None:
            record.pop(k, None)
        else:
            record[k] = copy.deepcopy(v)
    record["version"] = expected_version + 1
    return record


class _LocalUserRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def get_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d["users"].get(user_id))

    def get_by_email(self, email: str) -> Optional[dict[str, Any]]:
        target = email.strip().lower()
        return self.store.read(lambda d: next((u for u in d["users"].values() if u.get("email") == target), None))

    def list_partners_verified(self, role: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        return self.store.read(
            lambda d: [
                u
                for u in d["users"].values()
                if u.get("role") in ("NGO", "RECYCLER")
                and (not role or u.get("role") == role)
                and (u.get("verificationStatus") == "VERIFIED" or u.get("verified"))
            ][:limit]
        )

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            if item["userId"] in d["users"]:
                raise DuplicateRecordError("User already exists")
            d["users"][item["userId"]] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def update(self, user_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            rec = d["users"].get(user_id)
            if not rec:
                raise PreconditionFailedError("User not found")
            return _apply_fields(rec, fields, expected_version)

        return self.store.transact(op)

    def list_all_for_admin(
        self, limit: int = 50, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = sorted(d["users"].values(), key=lambda x: x.get("createdAt", ""), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "userId")

        return self.store.read(op)


class _LocalOrgRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            if item["organizationId"] in d["organizations"]:
                raise DuplicateRecordError("Organization already exists")
            d["organizations"][item["organizationId"]] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def get_by_id(self, org_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d["organizations"].get(org_id))

    def get_by_owner(self, owner_user_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(
            lambda d: next((o for o in d["organizations"].values() if o.get("ownerUserId") == owner_user_id), None)
        )

    def list_by_type(
        self,
        org_type: str,
        verification_status: Optional[str] = None,
        city_lower: Optional[str] = None,
        limit: int = 50,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            prefix = ""
            if verification_status and city_lower:
                prefix = f"{verification_status}#{city_lower}#"
            elif verification_status:
                prefix = f"{verification_status}#"
            items = [
                o
                for o in d["organizations"].values()
                if o.get("organizationType") == org_type
                and (not prefix or o.get("verificationCitySort", "").startswith(prefix))
            ]
            items.sort(key=lambda x: x.get("verificationCitySort", ""))
            return paginate_in_memory_slice(items, limit, start_key, "organizationId")

        return self.store.read(op)

    def update(self, org_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            rec = d["organizations"].get(org_id)
            if not rec:
                raise PreconditionFailedError("Organization not found")
            return _apply_fields(rec, fields, expected_version)

        return self.store.transact(op)


class _LocalWeddingRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            if item["weddingId"] in d["weddings"]:
                raise DuplicateRecordError("Wedding already exists")
            d["weddings"][item["weddingId"]] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def get_by_id(self, wedding_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d["weddings"].get(wedding_id))

    def list_by_organizer(
        self, organizer_id: str, limit: int = 20, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [w for w in d["weddings"].values() if w.get("organizerId") == organizer_id]
            items.sort(key=lambda x: (x.get("createdAt", ""), x.get("weddingId", "")), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "weddingId")

        return self.store.read(op)

    def update(self, wedding_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            rec = d["weddings"].get(wedding_id)
            if not rec:
                raise PreconditionFailedError("Wedding not found")
            return _apply_fields(rec, fields, expected_version)

        return self.store.transact(op)


class _LocalListingRepo:
    def __init__(self, store: LocalJsonStore, table_key: str, pk_name: str) -> None:
        self.store = store
        self.table_key = table_key
        self.pk_name = pk_name

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            pk = item[self.pk_name]
            if pk in d[self.table_key]:
                raise DuplicateRecordError("Listing already exists")
            d[self.table_key][pk] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def get_by_id(self, listing_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d[self.table_key].get(listing_id))

    def update(self, listing_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            rec = d[self.table_key].get(listing_id)
            if not rec:
                raise PreconditionFailedError("Listing not found")
            return _apply_fields(rec, fields, expected_version)

        return self.store.transact(op)

    def query_by_organizer(
        self, organizer_id: str, limit: int = 20, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [x for x in d[self.table_key].values() if x.get("organizerId") == organizer_id]
            items.sort(key=lambda x: (x.get("createdAt", ""), x.get(self.pk_name, "")), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, self.pk_name)

        return self.store.read(op)

    def query_by_city_status(
        self,
        city_lower: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [
                x
                for x in d[self.table_key].values()
                if x.get("cityLower") == city_lower
                and (not status or x.get("statusDeadlineSort", "").startswith(f"{status}#"))
            ]
            items.sort(key=lambda x: x.get("statusDeadlineSort", ""))
            return paginate_in_memory_slice(items, limit, start_key, self.pk_name)

        return self.store.read(op)

    def query_by_index_eq(
        self,
        index_name: str,
        hash_attr: str,
        hash_value: str,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
        scan_forward: bool = False,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [x for x in d[self.table_key].values() if x.get(hash_attr) == hash_value]
            items.sort(key=lambda x: (x.get("createdAt", ""), x.get(self.pk_name, "")), reverse=not scan_forward)
            return paginate_in_memory_slice(items, limit, start_key, self.pk_name)

        return self.store.read(op)


class _LocalRequestRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def get_by_id(self, request_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d["requests"].get(request_id))

    def query_by_organizer(
        self,
        organizer_id: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        return self._query_party("organizerId", organizer_id, status, limit, start_key)

    def query_by_recipient(
        self,
        recipient_id: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        return self._query_party("recipientId", recipient_id, status, limit, start_key)

    def _query_party(
        self,
        field: str,
        val: str,
        status: Optional[str],
        limit: int,
        start_key: Optional[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [
                r
                for r in d["requests"].values()
                if r.get(field) == val and (not status or r.get("status") == status)
            ]
            items.sort(key=lambda x: (x.get("statusCreatedSort", ""), x.get("requestId", "")), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "requestId")

        return self.store.read(op)

    def query_by_listing(self, listing_id: str, limit: int = 50) -> list[dict[str, Any]]:
        def op(d: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
            items = [r for r in d["requests"].values() if r.get("listingId") == listing_id]
            items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
            return items[:limit]

        return self.store.read(op)

    def query_by_status(
        self, status: str, limit: int = 200, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [r for r in d["requests"].values() if r.get("status") == status]
            items.sort(key=lambda x: x.get("completedAtSort", ""), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "requestId")

        return self.store.read(op)

    def query_completed_all(self, organizer_id: Optional[str] = None, wedding_id: Optional[str] = None) -> list[dict[str, Any]]:
        def op(d: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
            return [
                r
                for r in d["requests"].values()
                if r.get("status") == "COMPLETED"
                and (not organizer_id or r.get("organizerId") == organizer_id)
                and (not wedding_id or r.get("weddingId") == wedding_id)
            ]

        return self.store.read(op)


class _LocalSessionRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            d["sessions"][item["sessionId"]] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def get_by_id(self, session_id: str) -> Optional[dict[str, Any]]:
        return self.store.read(lambda d: d["sessions"].get(session_id))

    def get_by_token_hash(self, token_hash: str) -> Optional[dict[str, Any]]:
        return self.store.read(
            lambda d: next((s for s in d["sessions"].values() if s.get("tokenHash") == token_hash), None)
        )

    def touch(self, session_id: str, last_activity_at: str) -> None:
        def op(d: dict[str, dict[str, Any]]) -> None:
            s = d["sessions"].get(session_id)
            if s and not s.get("revokedAt"):
                s["lastActivityAt"] = last_activity_at

        self.store.transact(op)

    def revoke(self, session_id: str, revoked_at: str) -> None:
        def op(d: dict[str, dict[str, Any]]) -> None:
            s = d["sessions"].get(session_id)
            if s:
                s["revokedAt"] = revoked_at

        self.store.transact(op)

    def revoke_all_for_user(self, user_id: str, revoked_at: str) -> int:
        def op(d: dict[str, dict[str, Any]]) -> int:
            count = 0
            for s in d["sessions"].values():
                if s.get("userId") == user_id and not s.get("revokedAt"):
                    s["revokedAt"] = revoked_at
                    count += 1
            return count

        return self.store.transact(op)


class _LocalRateLimitRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def increment_and_check(self, bucket_key: str, window_seconds: int, max_requests: int) -> tuple[bool, int]:
        now_ts = int(time.time())
        ttl_ts = now_ts + window_seconds + 60

        def op(d: dict[str, dict[str, Any]]) -> tuple[bool, int]:
            rec = d["rate_limits"].get(bucket_key)
            if not rec:
                rec = {"bucketKey": bucket_key, "count": 0, "windowStart": now_ts, "ttl": ttl_ts}
                d["rate_limits"][bucket_key] = rec
            rec["count"] = int(rec["count"]) + 1
            rec["ttl"] = ttl_ts
            return rec["count"] <= max_requests, rec["count"]

        return self.store.transact(op)


class _LocalAuditRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def append(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            key = f"{item['entityId']}|{item['sortKey']}"
            d["audit"][key] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def list_by_entity(
        self, entity_id: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [e for e in d["audit"].values() if e.get("entityId") == entity_id]
            items.sort(key=lambda x: x.get("sortKey", ""), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "sortKey")

        return self.store.read(op)

    def list_by_resource_type(
        self, resource_type: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [e for e in d["audit"].values() if e.get("resourceType") == resource_type]
            items.sort(key=lambda x: x.get("sortKey", ""), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "sortKey")

        return self.store.read(op)


class _LocalNotificationRepo:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def append(self, item: dict[str, Any]) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            key = f"{item['recipientUserId']}|{item['sortKey']}"
            d["notifications"][key] = copy.deepcopy(item)
            return item

        return self.store.transact(op)

    def list_for_user(
        self, recipient_user_id: str, limit: int = 30, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        def op(d: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
            items = [n for n in d["notifications"].values() if n.get("recipientUserId") == recipient_user_id]
            items.sort(key=lambda x: x.get("sortKey", ""), reverse=True)
            return paginate_in_memory_slice(items, limit, start_key, "sortKey")

        return self.store.read(op)

    def mark_read(self, recipient_user_id: str, sort_key: str, read_at: str) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            key = f"{recipient_user_id}|{sort_key}"
            rec = d["notifications"].get(key)
            if not rec:
                raise PreconditionFailedError("Notification not found")
            rec["readAt"] = read_at
            return rec

        return self.store.transact(op)


class _LocalTx:
    def __init__(self, store: LocalJsonStore) -> None:
        self.store = store

    def register_user_with_email_lock(self, user: dict[str, Any], org: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        email_pk = f"EMAIL#{user['email'].strip().lower()}"

        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            if email_pk in d["unique_keys"]:
                raise DuplicateRecordError("Email already registered")
            if user["userId"] in d["users"]:
                raise DuplicateRecordError("User already exists")
            d["unique_keys"][email_pk] = {
                "pk": email_pk,
                "refId": user["userId"],
                "kind": "EMAIL",
                "createdAt": user["createdAt"],
            }
            d["users"][user["userId"]] = copy.deepcopy(user)
            if org is not None:
                d["organizations"][org["organizationId"]] = copy.deepcopy(org)
            return user

        return self.store.transact(op)

    def create_request_and_reserve_listing(
        self,
        *,
        listing_table_key: str,
        listing_pk_name: str,
        listing_id: str,
        expected_listing_version: int,
        new_available_qty: float,
        new_reserved_qty: float,
        new_listing_status: str,
        new_status_deadline_sort: str,
        request_item: dict[str, Any],
        active_lock_pk: str,
        idempotency_pk: Optional[str] = None,
        updated_at: str,
    ) -> dict[str, Any]:
        def op(d: dict[str, dict[str, Any]]) -> dict[str, Any]:
            if active_lock_pk in d["unique_keys"]:
                raise DuplicateRecordError("You already have an active request for this listing")
            if idempotency_pk and idempotency_pk in d["unique_keys"]:
                raise DuplicateRecordError("Duplicate idempotency key")
            listing = d[listing_table_key].get(listing_id)
            if not listing or int(listing.get("version", 1)) != expected_listing_version:
                raise PreconditionFailedError("Listing availability changed. Please retry.")
            avail = Decimal(str(listing.get("quantityAvailable", 0)))
            req_qty = Decimal(str(request_item["requestedQuantity"]))
            if avail < req_qty:
                raise PreconditionFailedError("Requested quantity exceeds remaining available quantity")
            d["unique_keys"][active_lock_pk] = {
                "pk": active_lock_pk,
                "refId": request_item["requestId"],
                "kind": "ACTIVE_REQUEST",
                "createdAt": updated_at,
            }
            if idempotency_pk:
                d["unique_keys"][idempotency_pk] = {
                    "pk": idempotency_pk,
                    "refId": request_item["requestId"],
                    "kind": "IDEMPOTENCY",
                    "createdAt": updated_at,
                    "ttl": int(time.time()) + 86400,
                }
            listing["quantityAvailable"] = new_available_qty
            listing["quantityReserved"] = new_reserved_qty
            listing["listingStatus"] = new_listing_status
            listing["status"] = new_listing_status
            listing["statusDeadlineSort"] = new_status_deadline_sort
            listing["updatedAt"] = updated_at
            listing["version"] = expected_listing_version + 1
            d["requests"][request_item["requestId"]] = copy.deepcopy(request_item)
            return request_item

        return self.store.transact(op)

    def update_request_with_listing(
        self,
        *,
        request_id: str,
        expected_request_version: int,
        request_fields: dict[str, Any],
        listing_table_key: Optional[str] = None,
        listing_pk_name: Optional[str] = None,
        listing_id: Optional[str] = None,
        expected_listing_version: Optional[int] = None,
        listing_fields: Optional[dict[str, Any]] = None,
        delete_active_lock_pk: Optional[str] = None,
    ) -> None:
        def op(d: dict[str, dict[str, Any]]) -> None:
            req = d["requests"].get(request_id)
            if not req:
                raise VersionConflictError("Request not found")
            _apply_fields(req, request_fields, expected_request_version)
            if listing_table_key and listing_id and listing_fields is not None and expected_listing_version is not None:
                listing = d[listing_table_key].get(listing_id)
                if not listing:
                    raise VersionConflictError("Listing not found")
                _apply_fields(listing, listing_fields, expected_listing_version)
            if delete_active_lock_pk:
                d["unique_keys"].pop(delete_active_lock_pk, None)

        self.store.transact(op)


class LocalJsonRepositories:
    def __init__(self, store: LocalJsonStore) -> None:
        self.users = _LocalUserRepo(store)
        self.organizations = _LocalOrgRepo(store)
        self.weddings = _LocalWeddingRepo(store)
        self.food = _LocalListingRepo(store, "food", "foodId")
        self.flowers = _LocalListingRepo(store, "flowers", "flowerId")
        self.requests = _LocalRequestRepo(store)
        self.sessions = _LocalSessionRepo(store)
        self.rate_limits = _LocalRateLimitRepo(store)
        self.audit = _LocalAuditRepo(store)
        self.notifications = _LocalNotificationRepo(store)
        self.tx = _LocalTx(store)
