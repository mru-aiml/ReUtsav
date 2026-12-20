"""ReUtsav FastAPI application factory (Phase 2 — persistent backend & DynamoDB foundation).

Phase 3 mounts only the read-only listing-extraction route at /api/v1/agent/parse-listing.
"""
from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum

from app.api.deps import build_services
from app.api.v1 import agent, auth, audit, flowers, food, impact, matching, notifications, organizations, requests, users, weddings
from app.core.config import Settings, get_settings
from app.core.errors import ApiError, DatabaseUnavailableError
from app.core.logging import configure_logging
from app.database.connection import DatabaseContainer
from app.demo_seed import maybe_seed_demo_data


def create_app(
    settings: Optional[Settings] = None,
    *,
    boto_resource: Any = None,
    boto_client: Any = None,
) -> FastAPI:
    cfg = settings or get_settings()
    logger = configure_logging(cfg.log_level)

    db = DatabaseContainer(cfg, boto_resource=boto_resource, boto_client=boto_client)
    services = build_services(cfg, db)

    # Opt-in demo data for development deployments (local_json only). Requires
    # ALLOW_DEMO_SEED=true, is idempotent via a marker audit event, never seeds
    # in production or with DynamoDB, and never blocks startup on failure.
    maybe_seed_demo_data(db, services, cfg, logger=logger)

    app = FastAPI(
        title="ReUtsav API",
        version="2.0.0",
        description="Persistent, security-hardened backend for ReUtsav (FoodLoop & FlowerLoop) with a read-only Phase 3 listing assistant.",
    )
    app.state.settings = cfg
    app.state.db = db
    app.state.services = services

    # Strict CORS allowlist (never wildcard with credentials)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("x-request-id") or f"req_{uuid4().hex[:12]}"
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Mount /api/v1 routers once (Phase 3: read-only /agent/parse-listing only)
    v1 = APIRouter(prefix=cfg.api_v1_prefix)
    for mod in (agent, auth, users, organizations, weddings, food, flowers, matching, requests, impact, notifications, audit):
        v1.include_router(mod.router)
    app.include_router(v1)

    @app.get("/health", tags=["Health"])
    def health():
        return {
            "status": "healthy",
            "application": cfg.app_name,
            "version": "2.0.0",
            "environment": cfg.app_env,
            "storageBackend": cfg.storage_backend,
        }

    @app.get("/health/ready", tags=["Health"])
    def readiness():
        try:
            db_status = db.health_check()
            return {"status": "ready", "database": db_status}
        except DatabaseUnavailableError as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "error": {"code": exc.code, "message": exc.message},
                },
            )

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        req_id = getattr(request.state, "request_id", "")
        return JSONResponse(
            status_code=exc.status,
            content={
                "success": False,
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "requestId": req_id,
                    **({"details": exc.details} if exc.details else {}),
                },
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        req_id = getattr(request.state, "request_id", "")
        first = exc.errors()[0]
        loc = ".".join(str(x) for x in first["loc"][1:]) if len(first["loc"]) > 1 else str(first["loc"][0])
        msg = f"{loc}: {first['msg']}" if loc else first["msg"]
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": msg,
                    "requestId": req_id,
                },
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        req_id = getattr(request.state, "request_id", "")
        logger.exception("Unhandled error", extra={"request_id": req_id, "extra_data": {"path": request.url.path}})
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred",
                    "requestId": req_id,
                },
            },
        )

    return app


app = create_app()
handler = Mangum(app)
