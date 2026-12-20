"""Canonical DynamoDB table, key, GSI, and TTL definitions."""
from __future__ import annotations

from typing import Any

TABLE_NAMES = {
    "users": "Users",
    "organizations": "Organizations",
    "weddings": "Weddings",
    "food": "FoodListings",
    "flowers": "FlowerListings",
    "requests": "RecoveryRequests",
    "sessions": "Sessions",
    "rate_limits": "RateLimits",
    "audit": "AuditEvents",
    "notifications": "Notifications",
    "unique_keys": "UniqueKeys",
}


def table_name(prefix: str, key: str) -> str:
    return f"{prefix}{TABLE_NAMES[key]}"


def get_table_definitions(prefix: str = "reutsav-dev-") -> list[dict[str, Any]]:
    """Return boto3 create_table specs matching backend/template.yaml."""
    return [
        {
            "TableName": table_name(prefix, "users"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "userId", "AttributeType": "S"},
                {"AttributeName": "email", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "userId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "email-index",
                    "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        },
        {
            "TableName": table_name(prefix, "organizations"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "organizationId", "AttributeType": "S"},
                {"AttributeName": "organizationType", "AttributeType": "S"},
                {"AttributeName": "verificationCitySort", "AttributeType": "S"},
                {"AttributeName": "ownerUserId", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "organizationId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "type-verification-index",
                    "KeySchema": [
                        {"AttributeName": "organizationType", "KeyType": "HASH"},
                        {"AttributeName": "verificationCitySort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "ownerUserId-index",
                    "KeySchema": [{"AttributeName": "ownerUserId", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": table_name(prefix, "weddings"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "weddingId", "AttributeType": "S"},
                {"AttributeName": "organizerId", "AttributeType": "S"},
                {"AttributeName": "createdAt", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "weddingId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "organizerId-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "organizerId", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        },
        {
            "TableName": table_name(prefix, "food"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "foodId", "AttributeType": "S"},
                {"AttributeName": "organizerId", "AttributeType": "S"},
                {"AttributeName": "createdAt", "AttributeType": "S"},
                {"AttributeName": "cityLower", "AttributeType": "S"},
                {"AttributeName": "statusDeadlineSort", "AttributeType": "S"},
                {"AttributeName": "safetyStatus", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "foodId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "organizerId-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "organizerId", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "city-status-index",
                    "KeySchema": [
                        {"AttributeName": "cityLower", "KeyType": "HASH"},
                        {"AttributeName": "statusDeadlineSort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "safetyStatus-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "safetyStatus", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": table_name(prefix, "flowers"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "flowerId", "AttributeType": "S"},
                {"AttributeName": "organizerId", "AttributeType": "S"},
                {"AttributeName": "createdAt", "AttributeType": "S"},
                {"AttributeName": "cityLower", "AttributeType": "S"},
                {"AttributeName": "statusDeadlineSort", "AttributeType": "S"},
                {"AttributeName": "listingStatus", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "flowerId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "organizerId-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "organizerId", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "city-status-index",
                    "KeySchema": [
                        {"AttributeName": "cityLower", "KeyType": "HASH"},
                        {"AttributeName": "statusDeadlineSort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "status-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "listingStatus", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": table_name(prefix, "requests"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "requestId", "AttributeType": "S"},
                {"AttributeName": "organizerId", "AttributeType": "S"},
                {"AttributeName": "recipientId", "AttributeType": "S"},
                {"AttributeName": "statusCreatedSort", "AttributeType": "S"},
                {"AttributeName": "listingId", "AttributeType": "S"},
                {"AttributeName": "createdAt", "AttributeType": "S"},
                {"AttributeName": "status", "AttributeType": "S"},
                {"AttributeName": "completedAtSort", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "requestId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "organizerId-status-index",
                    "KeySchema": [
                        {"AttributeName": "organizerId", "KeyType": "HASH"},
                        {"AttributeName": "statusCreatedSort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "recipientId-status-index",
                    "KeySchema": [
                        {"AttributeName": "recipientId", "KeyType": "HASH"},
                        {"AttributeName": "statusCreatedSort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "listingId-createdAt-index",
                    "KeySchema": [
                        {"AttributeName": "listingId", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "status-completedAt-index",
                    "KeySchema": [
                        {"AttributeName": "status", "KeyType": "HASH"},
                        {"AttributeName": "completedAtSort", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": table_name(prefix, "sessions"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "sessionId", "AttributeType": "S"},
                {"AttributeName": "tokenHash", "AttributeType": "S"},
                {"AttributeName": "userId", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "sessionId", "KeyType": "HASH"}],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "tokenHash-index",
                    "KeySchema": [{"AttributeName": "tokenHash", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "userId-index",
                    "KeySchema": [{"AttributeName": "userId", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        },
        {
            "TableName": table_name(prefix, "rate_limits"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "bucketKey", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "bucketKey", "KeyType": "HASH"}],
        },
        {
            "TableName": table_name(prefix, "audit"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "entityId", "AttributeType": "S"},
                {"AttributeName": "sortKey", "AttributeType": "S"},
                {"AttributeName": "resourceType", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "entityId", "KeyType": "HASH"},
                {"AttributeName": "sortKey", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "resourceType-timestamp-index",
                    "KeySchema": [
                        {"AttributeName": "resourceType", "KeyType": "HASH"},
                        {"AttributeName": "sortKey", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        },
        {
            "TableName": table_name(prefix, "notifications"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "recipientUserId", "AttributeType": "S"},
                {"AttributeName": "sortKey", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "recipientUserId", "KeyType": "HASH"},
                {"AttributeName": "sortKey", "KeyType": "RANGE"},
            ],
        },
        {
            "TableName": table_name(prefix, "unique_keys"),
            "BillingMode": "PAY_PER_REQUEST",
            "AttributeDefinitions": [
                {"AttributeName": "pk", "AttributeType": "S"},
            ],
            "KeySchema": [{"AttributeName": "pk", "KeyType": "HASH"}],
        },
    ]


TTL_TABLES = {
    "sessions": "ttl",
    "rate_limits": "ttl",
    "unique_keys": "ttl",
}
