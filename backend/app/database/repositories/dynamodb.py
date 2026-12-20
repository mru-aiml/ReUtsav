"""Production AWS DynamoDB repositories (boto3).

- Zero table scans in normal request paths (every list/lookup uses GetItem or Query on PK/GSI).
- Uses ConditionExpression and TransactWriteItems for uniqueness, optimistic locking, and atomic reservations.
- Uses TTL attributes for Sessions, RateLimits, and UniqueKeys idempotency entries.
"""
from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Optional

from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import BotoCoreError, ClientError

from app.core.errors import DatabaseUnavailableError
from app.database.repositories.base import (
    DuplicateRecordError,
    PreconditionFailedError,
    VersionConflictError,
    build_update_expression,
    from_dynamodb,
    to_dynamodb,
)
from app.database.schema import table_name

_serializer = TypeSerializer()
_deserializer = TypeDeserializer()


def _serialize_item(item: dict[str, Any]) -> dict[str, Any]:
    cleaned = to_dynamodb(item)
    return {k: _serializer.serialize(v) for k, v in cleaned.items()}


def _serialize_value(val: Any) -> dict[str, Any]:
    return _serializer.serialize(to_dynamodb(val))


def _is_conditional_failure(exc: ClientError) -> bool:
    code = exc.response.get("Error", {}).get("Code", "")
    return code in ("ConditionalCheckFailedException", "TransactionCanceledException")


def _wrap_dynamo_error(exc: Exception) -> DatabaseUnavailableError:
    return DatabaseUnavailableError(f"Database operation failed: {type(exc).__name__}")


def _tx_cancel_reasons(exc: ClientError) -> list[str]:
    return [r.get("Code", "None") for r in exc.response.get("CancellationReasons", [])]


class _DynamoUserRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def get_by_id(self, user_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={"userId": user_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_email(self, email: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="email-index",
                KeyConditionExpression=Key("email").eq(email.strip().lower()),
                Limit=1,
            )
            items = resp.get("Items", [])
            return from_dynamodb(items[0]) if items else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_partners_verified(self, role: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        # Avoid table scans: queried via OrganizationsTable instead; kept only for fallback interface parity
        return []

    def update(self, user_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        expr, names, values = build_update_expression(fields, expected_version)
        try:
            resp = self.table.update_item(
                Key={"userId": user_id},
                UpdateExpression=expr,
                ConditionExpression="#ver = :cur_ver",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb(resp["Attributes"])
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise VersionConflictError("User record was modified concurrently") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item), ConditionExpression="attribute_not_exists(userId)")
            return item
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise DuplicateRecordError("User already exists") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_all_for_admin(self, limit: int = 50, start_key: Optional[dict[str, Any]] = None) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        # Note: DynamoDB Users table has no global role partition; admin-only bounded paginated read.
        try:
            kwargs: dict[str, Any] = {"Limit": limit}
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.scan(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoOrgRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item), ConditionExpression="attribute_not_exists(organizationId)")
            return item
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise DuplicateRecordError("Organization already exists") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_id(self, org_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={"organizationId": org_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_owner(self, owner_user_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="ownerUserId-index",
                KeyConditionExpression=Key("ownerUserId").eq(owner_user_id),
                Limit=1,
            )
            items = resp.get("Items", [])
            return from_dynamodb(items[0]) if items else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_by_type(
        self,
        org_type: str,
        verification_status: Optional[str] = None,
        city_lower: Optional[str] = None,
        limit: int = 50,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            key_cond = Key("organizationType").eq(org_type)
            if verification_status and city_lower:
                key_cond = key_cond & Key("verificationCitySort").begins_with(f"{verification_status}#{city_lower}#")
            elif verification_status:
                key_cond = key_cond & Key("verificationCitySort").begins_with(f"{verification_status}#")
            kwargs: dict[str, Any] = {
                "IndexName": "type-verification-index",
                "KeyConditionExpression": key_cond,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def update(self, org_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        expr, names, values = build_update_expression(fields, expected_version)
        try:
            resp = self.table.update_item(
                Key={"organizationId": org_id},
                UpdateExpression=expr,
                ConditionExpression="#ver = :cur_ver",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb(resp["Attributes"])
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise VersionConflictError("Organization was modified concurrently") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoWeddingRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item), ConditionExpression="attribute_not_exists(weddingId)")
            return item
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise DuplicateRecordError("Wedding already exists") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_id(self, wedding_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={"weddingId": wedding_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_by_organizer(
        self,
        organizer_id: str,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "IndexName": "organizerId-createdAt-index",
                "KeyConditionExpression": Key("organizerId").eq(organizer_id),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def update(self, wedding_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        expr, names, values = build_update_expression(fields, expected_version)
        try:
            resp = self.table.update_item(
                Key={"weddingId": wedding_id},
                UpdateExpression=expr,
                ConditionExpression="#ver = :cur_ver",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb(resp["Attributes"])
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise VersionConflictError("Wedding was modified concurrently") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoListingRepo:
    def __init__(self, table: Any, pk_name: str) -> None:
        self.table = table
        self.pk_name = pk_name

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(
                Item=to_dynamodb(item),
                ConditionExpression=f"attribute_not_exists({self.pk_name})",
            )
            return item
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise DuplicateRecordError("Listing already exists") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_id(self, listing_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={self.pk_name: listing_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def update(self, listing_id: str, fields: dict[str, Any], expected_version: int) -> dict[str, Any]:
        expr, names, values = build_update_expression(fields, expected_version)
        try:
            resp = self.table.update_item(
                Key={self.pk_name: listing_id},
                UpdateExpression=expr,
                ConditionExpression="#ver = :cur_ver",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb(resp["Attributes"])
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise VersionConflictError("Listing was modified concurrently") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_organizer(
        self, organizer_id: str, limit: int = 20, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "IndexName": "organizerId-createdAt-index",
                "KeyConditionExpression": Key("organizerId").eq(organizer_id),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_city_status(
        self,
        city_lower: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            key_cond = Key("cityLower").eq(city_lower)
            if status:
                key_cond = key_cond & Key("statusDeadlineSort").begins_with(f"{status}#")
            kwargs: dict[str, Any] = {
                "IndexName": "city-status-index",
                "KeyConditionExpression": key_cond,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_index_eq(
        self,
        index_name: str,
        hash_attr: str,
        hash_value: str,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
        scan_forward: bool = False,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "IndexName": index_name,
                "KeyConditionExpression": Key(hash_attr).eq(hash_value),
                "ScanIndexForward": scan_forward,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoRequestRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def get_by_id(self, request_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={"requestId": request_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_organizer(
        self,
        organizer_id: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        return self._query_party("organizerId-status-index", "organizerId", organizer_id, status, limit, start_key)

    def query_by_recipient(
        self,
        recipient_id: str,
        status: Optional[str] = None,
        limit: int = 20,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        return self._query_party("recipientId-status-index", "recipientId", recipient_id, status, limit, start_key)

    def _query_party(
        self,
        index_name: str,
        pk_attr: str,
        pk_val: str,
        status: Optional[str],
        limit: int,
        start_key: Optional[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            key_cond = Key(pk_attr).eq(pk_val)
            if status:
                key_cond = key_cond & Key("statusCreatedSort").begins_with(f"{status}#")
            kwargs: dict[str, Any] = {
                "IndexName": index_name,
                "KeyConditionExpression": key_cond,
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_listing(self, listing_id: str, limit: int = 50) -> list[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="listingId-createdAt-index",
                KeyConditionExpression=Key("listingId").eq(listing_id),
                ScanIndexForward=False,
                Limit=limit,
            )
            return [from_dynamodb(x) for x in resp.get("Items", [])]
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_by_status(
        self,
        status: str,
        limit: int = 200,
        start_key: Optional[dict[str, Any]] = None,
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "IndexName": "status-completedAt-index",
                "KeyConditionExpression": Key("status").eq(status),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def query_completed_all(self, organizer_id: Optional[str] = None, wedding_id: Optional[str] = None) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        last_key = None
        while True:
            if organizer_id:
                page, last_key = self.query_by_organizer(organizer_id, status="COMPLETED", limit=100, start_key=last_key)
            else:
                page, last_key = self.query_by_status("COMPLETED", limit=100, start_key=last_key)
            for item in page:
                if wedding_id and item.get("weddingId") != wedding_id:
                    continue
                results.append(item)
            if not last_key:
                break
        return results


class _DynamoSessionRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def put_new(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item), ConditionExpression="attribute_not_exists(sessionId)")
            return item
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_id(self, session_id: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.get_item(Key={"sessionId": session_id}, ConsistentRead=True)
            item = resp.get("Item")
            return from_dynamodb(item) if item else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def get_by_token_hash(self, token_hash: str) -> Optional[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="tokenHash-index",
                KeyConditionExpression=Key("tokenHash").eq(token_hash),
                Limit=1,
            )
            items = resp.get("Items", [])
            return from_dynamodb(items[0]) if items else None
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def touch(self, session_id: str, last_activity_at: str) -> None:
        try:
            self.table.update_item(
                Key={"sessionId": session_id},
                UpdateExpression="SET lastActivityAt = :t",
                ConditionExpression="attribute_exists(sessionId) AND attribute_not_exists(revokedAt)",
                ExpressionAttributeValues={":t": last_activity_at},
            )
        except ClientError as exc:
            if not _is_conditional_failure(exc):
                raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def revoke(self, session_id: str, revoked_at: str) -> None:
        try:
            self.table.update_item(
                Key={"sessionId": session_id},
                UpdateExpression="SET revokedAt = :r",
                ConditionExpression="attribute_exists(sessionId)",
                ExpressionAttributeValues={":r": revoked_at},
            )
        except ClientError as exc:
            if not _is_conditional_failure(exc):
                raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

    def revoke_all_for_user(self, user_id: str, revoked_at: str) -> int:
        try:
            resp = self.table.query(
                IndexName="userId-index",
                KeyConditionExpression=Key("userId").eq(user_id),
            )
            count = 0
            for item in resp.get("Items", []):
                if not item.get("revokedAt"):
                    self.revoke(item["sessionId"], revoked_at)
                    count += 1
            return count
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoRateLimitRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def increment_and_check(self, bucket_key: str, window_seconds: int, max_requests: int) -> tuple[bool, int]:
        """Atomically increment fixed-window counter in DynamoDB with TTL."""
        now_ts = int(time.time())
        ttl_ts = now_ts + window_seconds + 60
        try:
            resp = self.table.update_item(
                Key={"bucketKey": bucket_key},
                UpdateExpression="SET #cnt = if_not_exists(#cnt, :zero) + :one, #ttl = :ttl, windowStart = if_not_exists(windowStart, :now)",
                ExpressionAttributeNames={"#cnt": "count", "#ttl": "ttl"},
                ExpressionAttributeValues={":zero": 0, ":one": 1, ":ttl": ttl_ts, ":now": now_ts},
                ReturnValues="ALL_NEW",
            )
            count = int(resp["Attributes"]["count"])
            return count <= max_requests, count
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoAuditRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def append(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item))
            return item
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_by_entity(
        self, entity_id: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "KeyConditionExpression": Key("entityId").eq(entity_id),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_by_resource_type(
        self, resource_type: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "IndexName": "resourceType-timestamp-index",
                "KeyConditionExpression": Key("resourceType").eq(resource_type),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoNotificationRepo:
    def __init__(self, table: Any) -> None:
        self.table = table

    def append(self, item: dict[str, Any]) -> dict[str, Any]:
        try:
            self.table.put_item(Item=to_dynamodb(item))
            return item
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def list_for_user(
        self, recipient_user_id: str, limit: int = 30, start_key: Optional[dict[str, Any]] = None
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]]]:
        try:
            kwargs: dict[str, Any] = {
                "KeyConditionExpression": Key("recipientUserId").eq(recipient_user_id),
                "ScanIndexForward": False,
                "Limit": limit,
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            resp = self.table.query(**kwargs)
            return [from_dynamodb(x) for x in resp.get("Items", [])], resp.get("LastEvaluatedKey")
        except (ClientError, BotoCoreError) as exc:
            raise _wrap_dynamo_error(exc) from exc

    def mark_read(self, recipient_user_id: str, sort_key: str, read_at: str) -> dict[str, Any]:
        try:
            resp = self.table.update_item(
                Key={"recipientUserId": recipient_user_id, "sortKey": sort_key},
                UpdateExpression="SET readAt = :r",
                ConditionExpression="attribute_exists(recipientUserId) AND attribute_exists(sortKey)",
                ExpressionAttributeValues={":r": read_at},
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb(resp["Attributes"])
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise PreconditionFailedError("Notification not found") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc


class _DynamoTx:
    """Atomic multi-item DynamoDB transactions via transact_write_items."""

    def __init__(self, client: Any, prefix: str) -> None:
        self.client = client
        self.prefix = prefix

    def _t(self, key: str) -> str:
        return table_name(self.prefix, key)

    def register_user_with_email_lock(self, user: dict[str, Any], org: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        email_lock = {
            "pk": f"EMAIL#{user['email'].strip().lower()}",
            "refId": user["userId"],
            "kind": "EMAIL",
            "createdAt": user["createdAt"],
        }
        items: list[dict[str, Any]] = [
            {
                "Put": {
                    "TableName": self._t("unique_keys"),
                    "Item": _serialize_item(email_lock),
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            },
            {
                "Put": {
                    "TableName": self._t("users"),
                    "Item": _serialize_item(user),
                    "ConditionExpression": "attribute_not_exists(userId)",
                }
            },
        ]
        if org is not None:
            items.append(
                {
                    "Put": {
                        "TableName": self._t("organizations"),
                        "Item": _serialize_item(org),
                        "ConditionExpression": "attribute_not_exists(organizationId)",
                    }
                }
            )
        try:
            self.client.transact_write_items(TransactItems=items)
            return user
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise DuplicateRecordError("Email already registered") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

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
        transact_items: list[dict[str, Any]] = [
            {
                "Put": {
                    "TableName": self._t("unique_keys"),
                    "Item": _serialize_item(
                        {
                            "pk": active_lock_pk,
                            "refId": request_item["requestId"],
                            "kind": "ACTIVE_REQUEST",
                            "createdAt": updated_at,
                        }
                    ),
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            },
            {
                "Update": {
                    "TableName": self._t(listing_table_key),
                    "Key": {listing_pk_name: _serialize_value(listing_id)},
                    "UpdateExpression": (
                        "SET quantityAvailable = :avail, quantityReserved = :resv, "
                        "listingStatus = :st, #statusAlias = :st, statusDeadlineSort = :sds, "
                        "updatedAt = :ua, #ver = :nver"
                    ),
                    "ConditionExpression": "#ver = :cver AND quantityAvailable >= :reqQty",
                    "ExpressionAttributeNames": {"#ver": "version", "#statusAlias": "status"},
                    "ExpressionAttributeValues": {
                        ":avail": _serialize_value(Decimal(str(new_available_qty))),
                        ":resv": _serialize_value(Decimal(str(new_reserved_qty))),
                        ":st": _serialize_value(new_listing_status),
                        ":sds": _serialize_value(new_status_deadline_sort),
                        ":ua": _serialize_value(updated_at),
                        ":nver": _serialize_value(expected_listing_version + 1),
                        ":cver": _serialize_value(expected_listing_version),
                        ":reqQty": _serialize_value(Decimal(str(request_item["requestedQuantity"]))),
                    },
                }
            },
            {
                "Put": {
                    "TableName": self._t("requests"),
                    "Item": _serialize_item(request_item),
                    "ConditionExpression": "attribute_not_exists(requestId)",
                }
            },
        ]
        if idempotency_pk:
            transact_items.append(
                {
                    "Put": {
                        "TableName": self._t("unique_keys"),
                        "Item": _serialize_item(
                            {
                                "pk": idempotency_pk,
                                "refId": request_item["requestId"],
                                "kind": "IDEMPOTENCY",
                                "createdAt": updated_at,
                                "ttl": int(time.time()) + 86400,
                            }
                        ),
                        "ConditionExpression": "attribute_not_exists(pk)",
                    }
                }
            )
        try:
            self.client.transact_write_items(TransactItems=transact_items)
            return request_item
        except ClientError as exc:
            if _is_conditional_failure(exc):
                reasons = _tx_cancel_reasons(exc)
                if reasons and reasons[0] == "ConditionalCheckFailed":
                    raise DuplicateRecordError("You already have an active request for this listing") from exc
                if len(reasons) >= 4 and reasons[3] == "ConditionalCheckFailed":
                    raise DuplicateRecordError("Duplicate idempotency key") from exc
                raise PreconditionFailedError("Listing availability changed. Please retry.") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc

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
        r_expr, r_names, r_vals = build_update_expression(request_fields, expected_request_version)
        items: list[dict[str, Any]] = [
            {
                "Update": {
                    "TableName": self._t("requests"),
                    "Key": {"requestId": _serialize_value(request_id)},
                    "UpdateExpression": r_expr,
                    "ConditionExpression": "#ver = :cur_ver",
                    "ExpressionAttributeNames": r_names,
                    "ExpressionAttributeValues": {k: _serialize_value(v) for k, v in r_vals.items()},
                }
            }
        ]
        if listing_table_key and listing_pk_name and listing_id and listing_fields is not None and expected_listing_version is not None:
            l_expr, l_names, l_vals = build_update_expression(listing_fields, expected_listing_version)
            items.append(
                {
                    "Update": {
                        "TableName": self._t(listing_table_key),
                        "Key": {listing_pk_name: _serialize_value(listing_id)},
                        "UpdateExpression": l_expr,
                        "ConditionExpression": "#ver = :cur_ver",
                        "ExpressionAttributeNames": l_names,
                        "ExpressionAttributeValues": {k: _serialize_value(v) for k, v in l_vals.items()},
                    }
                }
            )
        if delete_active_lock_pk:
            items.append(
                {
                    "Delete": {
                        "TableName": self._t("unique_keys"),
                        "Key": {"pk": _serialize_value(delete_active_lock_pk)},
                    }
                }
            )
        try:
            self.client.transact_write_items(TransactItems=items)
        except ClientError as exc:
            if _is_conditional_failure(exc):
                raise VersionConflictError("Request or listing was modified concurrently") from exc
            raise _wrap_dynamo_error(exc) from exc
        except BotoCoreError as exc:
            raise _wrap_dynamo_error(exc) from exc


class DynamoDBRepositories:
    def __init__(self, resource: Any, client: Any, prefix: str) -> None:
        def tbl(k: str) -> Any:
            return resource.Table(table_name(prefix, k))

        self.users = _DynamoUserRepo(tbl("users"))
        self.organizations = _DynamoOrgRepo(tbl("organizations"))
        self.weddings = _DynamoWeddingRepo(tbl("weddings"))
        self.food = _DynamoListingRepo(tbl("food"), "foodId")
        self.flowers = _DynamoListingRepo(tbl("flowers"), "flowerId")
        self.requests = _DynamoRequestRepo(tbl("requests"))
        self.sessions = _DynamoSessionRepo(tbl("sessions"))
        self.rate_limits = _DynamoRateLimitRepo(tbl("rate_limits"))
        self.audit = _DynamoAuditRepo(tbl("audit"))
        self.notifications = _DynamoNotificationRepo(tbl("notifications"))
        self.tx = _DynamoTx(client, prefix)
