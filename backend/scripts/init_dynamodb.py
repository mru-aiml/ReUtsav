"""Idempotent DynamoDB table & TTL creation script (AWS or DynamoDB Local)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3
from botocore.exceptions import ClientError

from app.database.schema import TTL_TABLES, get_table_definitions, table_name


def ensure_tables(client, prefix: str = "reutsav-dev-") -> list[str]:
    existing = set(client.list_tables().get("TableNames", []))
    created: list[str] = []
    for spec in get_table_definitions(prefix):
        name = spec["TableName"]
        if name not in existing:
            client.create_table(**spec)
            waiter = client.get_waiter("table_exists")
            waiter.wait(TableName=name)
            created.append(name)
            print(f"[created] {name}")
        else:
            print(f"[exists]  {name}")

    for key, ttl_attr in TTL_TABLES.items():
        name = table_name(prefix, key)
        try:
            client.update_time_to_live(
                TableName=name,
                TimeToLiveSpecification={"Enabled": True, "AttributeName": ttl_attr},
            )
            print(f"[ttl]     {name}.{ttl_attr}")
        except ClientError as exc:
            if "already enabled" in str(exc).lower():
                continue
            print(f"[ttl-warn] {name}: {exc.response['Error']['Message']}")
    return created


if __name__ == "__main__":
    region = os.getenv("AWS_REGION", "ap-south-1")
    prefix = os.getenv("DYNAMODB_TABLE_PREFIX", "reutsav-dev-")
    endpoint = os.getenv("DYNAMODB_ENDPOINT_URL") or None
    kwargs = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    ddb_client = boto3.client("dynamodb", **kwargs)
    ensure_tables(ddb_client, prefix=prefix)
