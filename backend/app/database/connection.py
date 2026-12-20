"""Database connection factory and readiness health checks."""
from __future__ import annotations

from typing import Any, Optional

from app.core.config import Settings
from app.core.errors import DatabaseUnavailableError
from app.database.local_store import LocalJsonStore
from app.database.schema import TABLE_NAMES, table_name


class DatabaseContainer:
    """Holds the active persistent storage client and typed repositories."""

    def __init__(self, settings: Settings, boto_resource: Any = None, boto_client: Any = None) -> None:
        self.settings = settings
        self.backend = settings.storage_backend
        self.local_store: Optional[LocalJsonStore] = None
        self.dynamodb_resource: Any = None
        self.dynamodb_client: Any = None

        if self.backend == "dynamodb":
            import boto3
            from botocore.config import Config

            cfg = Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=3, read_timeout=5)
            kwargs: dict[str, Any] = {"region_name": settings.aws_region, "config": cfg}
            if settings.dynamodb_endpoint_url:
                kwargs["endpoint_url"] = settings.dynamodb_endpoint_url
            self.dynamodb_resource = boto_resource or boto3.resource("dynamodb", **kwargs)
            self.dynamodb_client = boto_client or boto3.client("dynamodb", **kwargs)
        elif self.backend == "local_json":
            if settings.app_env == "production":
                raise RuntimeError("local_json storage backend is strictly forbidden in production.")
            self.local_store = LocalJsonStore(settings.local_storage_path)
        else:
            raise RuntimeError(f"Unsupported STORAGE_BACKEND: {self.backend}")

        self._init_repositories()

    def _init_repositories(self) -> None:
        if self.backend == "dynamodb":
            from app.database.repositories.dynamodb import DynamoDBRepositories

            repos = DynamoDBRepositories(
                resource=self.dynamodb_resource,
                client=self.dynamodb_client,
                prefix=self.settings.dynamodb_table_prefix,
            )
        else:
            from app.database.repositories.local_json import LocalJsonRepositories

            assert self.local_store is not None
            repos = LocalJsonRepositories(self.local_store)

        self.users = repos.users
        self.organizations = repos.organizations
        self.weddings = repos.weddings
        self.food = repos.food
        self.flowers = repos.flowers
        self.requests = repos.requests
        self.sessions = repos.sessions
        self.rate_limits = repos.rate_limits
        self.audit = repos.audit
        self.notifications = repos.notifications
        self.tx = repos.tx

    def health_check(self) -> dict[str, Any]:
        if self.backend == "local_json":
            assert self.local_store is not None
            return self.local_store.ping()

        try:
            checked = []
            for key in TABLE_NAMES:
                tname = table_name(self.settings.dynamodb_table_prefix, key)
                resp = self.dynamodb_client.describe_table(TableName=tname)
                status = resp["Table"]["TableStatus"]
                if status != "ACTIVE":
                    raise DatabaseUnavailableError(f"DynamoDB table {tname} status is {status}")
                checked.append(tname)
            return {
                "backend": "dynamodb",
                "status": "ready",
                "region": self.settings.aws_region,
                "tables": len(checked),
                "tableNames": checked,
            }
        except DatabaseUnavailableError:
            raise
        except Exception as exc:
            raise DatabaseUnavailableError(f"DynamoDB readiness check failed: {type(exc).__name__}") from exc
