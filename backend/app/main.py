"""ReUtsav FastAPI application factory (Phase 2 — persistent backend & DynamoDB foundation).

NOTE: The Phase 3 AI router (/api/v1/agent/*) is intentionally NOT mounted in Phase 2.
"""
from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
"""ReUtsav API. In-memory store behind DB so DynamoDB repositories can replace it.

Phase 1: Argon2id password hashing, opaque expiring/revocable sessions,
HttpOnly cookie auth with CSRF, strict CORS, rate limiting and centralised
authorization. Bearer tokens remain supported for API clients and tests.
Secrets are loaded from environment variables; no credential is logged.
"""
import logging
import os
import re
from typing import Literal, Optional
from uuid import uuid4
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum

from app.api.deps import build_services
from app.api.v1 import auth, audit, flowers, food, impact, matching, notifications, organizations, requests, users, weddings
from app.core.config import Settings, get_settings
from app.core.errors import ApiError, DatabaseUnavailableError
from app.core.logging import configure_logging
from app.database.connection import DatabaseContainer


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

    app = FastAPI(
        title="ReUtsav API",
        version="2.0.0",
        description="Persistent, security-hardened backend for ReUtsav (FoodLoop & FlowerLoop). Phase 3 AI routes intentionally excluded.",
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

    # Mount /api/v1 routers (AI /agent router intentionally excluded in Phase 2)
    v1 = APIRouter(prefix=cfg.api_v1_prefix)
    for mod in (auth, users, organizations, weddings, food, flowers, matching, requests, impact, notifications, audit):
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
from pydantic import BaseModel, Field

from backend.app.security import (
    SESSION_TTL,
    SecurityContextMiddleware,
    clear_session_cookies,
    hash_password,
    issue_session,
    now_utc,
    revoke_session,
    session_store,
    set_session_cookies,
    verify_dummy_password,
    verify_password,
)

logger = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        self.code, self.message, self.status = code, message, status


def _cors_origins() -> list[str]:
    raw = os.getenv("REUTSAV_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    if not origins or "*" in origins:
        raise RuntimeError("REUTSAV_CORS_ORIGINS must contain at least one explicit origin and no wildcard")
    return origins



nid = lambda p: f"{p}_{uuid4().hex[:6]}"


def U(i, n, e, r, c, v=True, **x): return dict(userId=i, name=n, email=e, role=r, city=c, verified=v, createdAt=now_utc(), pw=hash_password("demo1234"), **x)
DB = {"users": {u["userId"]: u for u in [
    U("org_1", "Priya Sharma", "priya@example.com", "ORGANIZER", "Pune"),
    U("adm_1", "ReUtsav Admin", "admin@reutsav.in", "ADMIN", "Pune"),
    U("ngo_1", "Annapurna Foundation", "help@annapurna.org", "NGO", "Pune", accepts=["VEG", "NON_VEG"], distanceKm=3.1),
    U("rec_1", "Phool Upcycle Co.", "hello@phool.in", "RECYCLER", "Pune", accepts=["Marigold", "Rose"], distanceKm=4.2)]},
    "weddings": {}, "food": {}, "flowers": {}, "requests": {}, "sessions": session_store}


def issue_token(user_id: str) -> str:
    """Phase 0-compatible helper: issue an opaque token for a known user."""
    user = DB["users"].get(user_id)
    roles = (user["role"],) if user else ()
    return issue_session(user_id, roles)[0]


def me(request: Request):
    """Central authentication dependency. Identity comes only from the verified session."""
    u = getattr(request.state, "current_user", None)
    if not u:
        raise ApiError("UNAUTHORIZED", "Please log in", 401)
    return u


def require_roles(*roles: str):
    """Central authorization dependency factory."""
    def dependency(u=Depends(me)):
        need(u, *roles)
        return u
    return dependency


def need(u, *roles):
    if u["role"] not in roles: raise ApiError("FORBIDDEN", "Your role cannot do this", 403)


def get(table, i, label):
    if i not in DB[table]: raise ApiError("NOT_FOUND", f"{label} not found", 404)
    return DB[table][i]


pub = lambda u: {k: v for k, v in u.items() if k != "pw"}

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120); email: str = Field(max_length=254, pattern=r"^\S+@\S+\.\S+$")
    password: str = Field(min_length=6, max_length=256)
    role: Literal["ORGANIZER", "NGO", "RECYCLER"]; city: str = Field(min_length=1, max_length=120)
class LoginIn(BaseModel): email: str = Field(max_length=254); password: str = Field(min_length=1, max_length=256)
class WeddingIn(BaseModel):
    weddingName: str = Field(min_length=1, max_length=160); eventDate: str = Field(max_length=40)
    venue: str = Field(max_length=200); guestCount: int = Field(gt=0, le=100000); city: str = Field(min_length=1, max_length=120)
class WeddingPatch(BaseModel):
    weddingName: Optional[str] = Field(default=None, min_length=1, max_length=160); eventDate: Optional[str] = Field(default=None, max_length=40)
    venue: Optional[str] = Field(default=None, max_length=200); guestCount: Optional[int] = Field(default=None, gt=0, le=100000)
    city: Optional[str] = Field(default=None, min_length=1, max_length=120); status: Optional[str] = Field(default=None, min_length=1, max_length=40)
class FoodIn(BaseModel):
    weddingId: str = Field(min_length=1, max_length=128); foodName: str = Field(min_length=1, max_length=160)
    category: Literal["VEG", "NON_VEG"]; quantityKg: float = Field(gt=0, le=100000, description="Quantity must be greater than zero")
    preparedAt: str = Field(max_length=40); storageCondition: str = Field(max_length=120)
    recoveryMode: Literal["DONATE", "AFFORDABLE_SALE"]; askingPrice: Optional[float] = Field(default=None, ge=0, le=10000000)
    pickupDeadline: str = Field(max_length=40); city: str = Field(min_length=1, max_length=120)
class FlowerIn(BaseModel):
    weddingId: str = Field(min_length=1, max_length=128); flowerType: str = Field(min_length=1, max_length=120)
    quantityKg: float = Field(gt=0, le=100000); condition: Literal["GOOD", "MIXED", "DAMAGED"]
    contamination: str = Field(default="NONE", max_length=120); recoveryMode: Literal["SELL", "DONATE"]
    askingPrice: Optional[float] = Field(default=None, ge=0, le=10000000)
    pickupDeadline: str = Field(default="", max_length=40); city: str = Field(min_length=1, max_length=120)
class SafetyIn(BaseModel): status: Literal["ELIGIBLE", "REJECTED"]
class ReqIn(BaseModel):
    listingId: str = Field(min_length=1, max_length=128); listingType: Literal["FOOD", "FLOWER"]
    requestedQuantityKg: float = Field(gt=0, le=100000); offeredPrice: Optional[float] = Field(default=None, ge=0, le=10000000)
class ReqPatch(BaseModel): status: Literal["ACCEPTED", "REJECTED"]; pickupTime: Optional[str] = Field(default=None, max_length=40)
class TextIn(BaseModel): text: str = Field(min_length=5, max_length=4000)

r = APIRouter(prefix="/api/v1")

@r.post("/auth/register")
def register(b: RegisterIn, response: Response):
    if any(u["email"] == b.email for u in DB["users"].values()): raise ApiError("DUPLICATE", "Email already registered", 409)
    u = U(nid("usr"), b.name, b.email, b.role, b.city, v=b.role == "ORGANIZER")
    u["pw"] = hash_password(b.password)
    if b.role != "ORGANIZER": u.update(accepts=["VEG"] if b.role == "NGO" else ["Marigold", "Rose"], distanceKm=5)
    DB["users"][u["userId"]] = u
    token, csrf = issue_session(u["userId"], (u["role"],))
    set_session_cookies(response, token, csrf)
    return {"success": True, "token": token, "csrfToken": csrf, "user": pub(u)}


@r.post("/auth/login")
def login(b: LoginIn, response: Response):
    u = next((x for x in DB["users"].values() if x["email"] == b.email), None)
    if u:
        valid, needs_upgrade = verify_password(u["pw"], b.password)
    else:
        verify_dummy_password(b.password)
        valid, needs_upgrade = False, False
    if not valid: raise ApiError("INVALID_LOGIN", "Wrong email or password", 401)
    if needs_upgrade: u["pw"] = hash_password(b.password)
    token, csrf = issue_session(u["userId"], (u["role"],))
    set_session_cookies(response, token, csrf)
    return {"success": True, "token": token, "csrfToken": csrf, "user": pub(u)}


@r.post("/auth/logout")
def logout(request: Request, response: Response, u=Depends(me)):
    revoke_session(getattr(request.state, "session_token", None))
    clear_session_cookies(response)
    return {"success": True}


@r.get("/users/me")
def profile(request: Request, u=Depends(me)):
    session = getattr(request.state, "session", {}) or {}
    return {"success": True, "user": pub(u), "csrfToken": session.get("csrfToken")}
@r.get("/users/partners")
def partners(u=Depends(me)): return {"success": True, "partners": [pub(x) for x in DB["users"].values() if x["role"] in ("NGO", "RECYCLER") and x["verified"]]}
@r.get("/users")
def all_users(u=Depends(require_roles("ADMIN"))):
    return {"success": True, "users": [pub(x) for x in DB["users"].values() if x["role"] != "ORGANIZER"]}
@r.patch("/users/{uid}/verify")
def verify(uid: str, u=Depends(require_roles("ADMIN"))):
    t = get("users", uid, "User"); t["verified"] = not t["verified"]; return {"success": True, "user": pub(t)}

@r.post("/weddings")
def add_wedding(b: WeddingIn, u=Depends(require_roles("ORGANIZER"))):
    w = dict(b.model_dump(), weddingId=nid("wed"), organizerId=u["userId"], status="PLANNED"); DB["weddings"][w["weddingId"]] = w; return {"success": True, **w}
@r.get("/weddings")
def list_weddings(u=Depends(me)): return {"success": True, "items": [w for w in DB["weddings"].values() if w["organizerId"] == u["userId"]]}
@r.get("/weddings/{wid}")
def one_wedding(wid: str, u=Depends(me)):
    w = get("weddings", wid, "Wedding")
    if w["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your wedding", 403)
    return {"success": True, **w}
@r.patch("/weddings/{wid}")
def edit_wedding(wid: str, b: WeddingPatch, u=Depends(me)):
    w = one_wedding(wid, u)
    w.update({k: v for k, v in b.model_dump(exclude_unset=True).items() if v is not None})
    return {"success": True, **DB["weddings"][wid]}

def make_listing(table, idp, kind, b, u):
    need(u, "ORGANIZER"); w = get("weddings", b.weddingId, "Wedding")
    if w["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your wedding", 403)
    if b.recoveryMode in ("SELL", "AFFORDABLE_SALE") and not (b.askingPrice or 0) > 0: raise ApiError("VALIDATION_ERROR", "Asking price is required for sales")
    l = dict(b.model_dump(), organizerId=u["userId"], status="AVAILABLE", createdAt=now_utc()); l[idp] = nid(kind); l["id"] = l[idp]
    if kind == "food": l["safetyStatus"] = "PENDING"
    DB[table][l["id"]] = l; return {"success": True, idp: l["id"], "status": "AVAILABLE", "message": f"{kind.title()} listing created successfully"}


def browse(table, u, status, city):
    items = [l for l in DB[table].values() if (not status or l["status"] == status) and (not city or l["city"] == city)]
    if u["role"] == "ORGANIZER": items = [l for l in items if l["organizerId"] == u["userId"]]
    if table == "food" and u["role"] in ("NGO", "RECYCLER"): items = [l for l in items if l["safetyStatus"] == "ELIGIBLE"]
    if table == "flowers":
        if u["role"] == "NGO": items = []
        elif u["role"] == "RECYCLER": items = [l for l in items if l["status"] == "AVAILABLE"]
    return {"success": True, "items": items}


def can_view_listing(listing: dict, u: dict, table: str) -> bool:
    if u["role"] == "ADMIN": return True
    if u["role"] == "ORGANIZER": return listing.get("organizerId") == u["userId"]
    if table == "food": return u["role"] in ("NGO", "RECYCLER") and listing.get("safetyStatus") == "ELIGIBLE"
    return u["role"] == "RECYCLER" and listing.get("status") in ("AVAILABLE", "REQUESTED", "COMPLETED")


@r.post("/food")
def add_food(b: FoodIn, u=Depends(require_roles("ORGANIZER"))): return make_listing("food", "foodId", "food", b, u)
@r.get("/food")
def list_food(status: Optional[str] = None, city: Optional[str] = None, u=Depends(me)): return browse("food", u, status, city)
@r.get("/food/{i}")
def one_food(i: str, u=Depends(me)):
    listing = get("food", i, "Food listing")
    if not can_view_listing(listing, u, "food"): raise ApiError("FORBIDDEN", "Not allowed to view this listing", 403)
    return {"success": True, **listing}
@r.post("/food/{i}/safety-review")
def safety(i: str, b: SafetyIn, u=Depends(require_roles("ADMIN"))):
    l = get("food", i, "Food listing"); l["safetyStatus"] = b.status; l["reviewedBy"] = u["userId"]; return {"success": True, "safetyStatus": b.status}
@r.post("/flowers")
def add_flower(b: FlowerIn, u=Depends(require_roles("ORGANIZER"))): return make_listing("flowers", "flowerId", "flower", b, u)
@r.get("/flowers")
def list_flowers(status: Optional[str] = None, city: Optional[str] = None, u=Depends(me)): return browse("flowers", u, status, city)
@r.get("/flowers/{i}")
def one_flower(i: str, u=Depends(me)):
    listing = get("flowers", i, "Flower listing")
    if not can_view_listing(listing, u, "flowers"): raise ApiError("FORBIDDEN", "Not allowed to view this listing", 403)
    return {"success": True, **listing}

def score(l, p, kind):
    loc = max(0, 100 - p.get("distanceKm", 10) * 6); q = 95 if l["quantityKg"] <= 25 else 70; t = 90
    comp = 100 if (l["category"] if kind == "food" else l["flowerType"]) in p.get("accepts", []) else 0
    return round(.35 * loc + .3 * q + .2 * t + .15 * comp if kind == "food" else .35 * comp + .25 * q + .2 * loc + .2 * t), comp
def match(kind, i, u):
    need(u, "ORGANIZER"); l = get("food" if kind == "food" else "flowers", i, "Listing")
    if l["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your listing", 403)
    if kind == "food" and l["safetyStatus"] != "ELIGIBLE": raise ApiError("NOT_ELIGIBLE", "Food must pass the safety review before matching", 409)
    out = []
    for p in DB["users"].values():
        if p["role"] != ("NGO" if kind == "food" else "RECYCLER") or not p["verified"]: continue
        s, comp = score(l, p, kind)
        if comp: out.append(dict(partnerId=p["userId"], partnerName=p["name"], distanceKm=p.get("distanceKm"), compatibilityScore=s, status="AWAITING_CONFIRMATION",
                                 reason=f"Accepts this type, {p.get('distanceKm')} km away, can take {l['quantityKg']} kg"))
    return {"listingId": i, "recommendations": sorted(out, key=lambda x: -x["compatibilityScore"])}
@r.post("/matching/food/{i}")
def match_food(i: str, u=Depends(require_roles("ORGANIZER"))): return match("food", i, u)
@r.post("/matching/flowers/{i}")
def match_flowers(i: str, u=Depends(require_roles("ORGANIZER"))): return match("flowers", i, u)

@r.post("/requests")
def add_request(b: ReqIn, u=Depends(require_roles("NGO", "RECYCLER"))):
    if not u["verified"]: raise ApiError("NOT_VERIFIED", "Only verified partners can send requests", 403)
    if (u["role"] == "NGO") != (b.listingType == "FOOD"): raise ApiError("FORBIDDEN", "NGOs request food and recyclers request flowers", 403)
    l = get("food" if b.listingType == "FOOD" else "flowers", b.listingId, "Listing")
    if l["status"] != "AVAILABLE": raise ApiError("UNAVAILABLE", "Listing is no longer available", 409)
    if b.listingType == "FOOD" and l["safetyStatus"] != "ELIGIBLE": raise ApiError("NOT_ELIGIBLE", "Food has not passed the safety review", 409)
    if b.requestedQuantityKg > l["quantityKg"]: raise ApiError("VALIDATION_ERROR", f"Quantity cannot exceed {l['quantityKg']} kg")
    if any(x["listingId"] == b.listingId and x["recipientId"] == u["userId"] and x["status"] in ("PENDING", "ACCEPTED") for x in DB["requests"].values()):
        raise ApiError("DUPLICATE", "You already requested this listing", 409)
    q = dict(b.model_dump(), requestId=nid("req"), organizerId=l["organizerId"], recipientId=u["userId"], recipientName=u["name"], status="PENDING", confirmedBy=[], createdAt=now_utc())
    DB["requests"][q["requestId"]] = q; l["status"] = "REQUESTED"; return {"success": True, "requestId": q["requestId"], "status": "PENDING"}
@r.get("/requests")
def list_requests(u=Depends(me)):
    k = {"ORGANIZER": "organizerId", "NGO": "recipientId", "RECYCLER": "recipientId"}.get(u["role"])
    return {"success": True, "items": [q for q in DB["requests"].values() if not k or q[k] == u["userId"]]}
def listing_of(q): return DB["food" if q["listingType"] == "FOOD" else "flowers"][q["listingId"]]
@r.patch("/requests/{i}")
def decide(i: str, b: ReqPatch, u=Depends(require_roles("ORGANIZER"))):
    q = get("requests", i, "Request")
    if q["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your request", 403)
    if q["status"] != "PENDING": raise ApiError("INVALID_TRANSITION", f"A {q['status'].lower()} request cannot change", 409)
    if b.status == "ACCEPTED" and not b.pickupTime: raise ApiError("VALIDATION_ERROR", "Choose a pickup time to accept")
    q["status"], q["pickupTime"] = b.status, b.pickupTime; listing_of(q)["status"] = "REQUESTED" if b.status == "ACCEPTED" else "AVAILABLE"; return {"success": True, "status": q["status"]}
@r.post("/requests/{i}/complete")
def complete(i: str, u=Depends(me)):
    q = get("requests", i, "Request"); side = "ORGANIZER" if u["userId"] == q["organizerId"] else "PARTNER" if u["userId"] == q["recipientId"] else None
    if not side: raise ApiError("FORBIDDEN", "Not your request", 403)
    if q["status"] != "ACCEPTED": raise ApiError("INVALID_TRANSITION", "Only accepted requests can be completed", 409)
    if side not in q["confirmedBy"]: q["confirmedBy"].append(side)
    if len(q["confirmedBy"]) == 2: q["status"] = "COMPLETED"; listing_of(q)["status"] = "COMPLETED"
    return {"success": True, "status": q["status"], "confirmedBy": q["confirmedBy"]}

def totals(reqs):
    d = [x for x in reqs if x["status"] == "COMPLETED"]; kg = lambda t: sum(x["requestedQuantityKg"] for x in d if x["listingType"] == t)
    return dict(foodKg=kg("FOOD"), flowerKg=kg("FLOWER"), donations=sum(1 for x in d if not x.get("offeredPrice")), sales=sum(1 for x in d if x.get("offeredPrice")),
                moneyRecovered=sum(x.get("offeredPrice") or 0 for x in d), partners=sum(1 for p in DB["users"].values() if p["role"] in ("NGO", "RECYCLER") and p["verified"]))
@r.get("/impact/organizer/{oid}")
def impact_org(oid: str, u=Depends(me)):
    if u["userId"] != oid and u["role"] != "ADMIN": raise ApiError("FORBIDDEN", "Not allowed", 403)
    return {"success": True, **totals([x for x in DB["requests"].values() if x["organizerId"] == oid])}
@r.get("/impact/platform")
def impact_all(u=Depends(me)): return {"success": True, **totals(DB["requests"].values())}

@r.post("/agent/parse-listing")
def parse(b: TextIn, u=Depends(require_roles("ORGANIZER", "ADMIN"))):
    """Placeholder extractor. Replace with the Strands agent; drafts are never auto-published."""
    t, out = b.text.lower(), []
    kg = lambda w: next((float(a or c) for a, c in re.findall(rf"(\d+)\s*kg[^.,]*?(?:{w})|(?:{w})[^.,]*?(\d+)\s*kg", t) if a or c), 0)
    mode = "SELL" if re.search(r"sell|price", t) else "DONATE"
    for f in ("marigold", "rose"):
        if kg(f): out.append(dict(type="FLOWER", flowerType=f.title(), quantityKg=kg(f), recoveryMode=mode))
    if kg("food|rice|dal|curry|pulao|paneer|roti"): out.append(dict(type="FOOD", foodName="Surplus food", quantityKg=kg("food|rice|dal|curry|pulao|paneer|roti"), recoveryMode="DONATE" if mode == "DONATE" else "AFFORDABLE_SALE"))
    return {"success": True, "drafts": out, "note": "Review and edit before publishing"}

app = FastAPI(title="ReUtsav API", version="1.0.0")
app.state.reutsav_user_resolver = lambda uid: DB["users"].get(uid)
app.add_middleware(SecurityContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)
app.include_router(r)


@app.get("/health")
def health(): return {"status": "healthy", "application": "ReUtsav"}


@app.exception_handler(ApiError)
async def api_err(_: Request, e: ApiError):
    return JSONResponse({"success": False, "error": {"code": e.code, "message": e.message}}, e.status)


@app.exception_handler(RequestValidationError)
async def val_err(_: Request, e: RequestValidationError):
    m = e.errors()[0]
    return JSONResponse({"success": False, "error": {"code": "VALIDATION_ERROR", "message": f"{'.'.join(str(x) for x in m['loc'][1:])}: {m['msg']}"}}, 422)


@app.exception_handler(Exception)
async def unhandled_err(_: Request, e: Exception):
    logger.error("Unhandled API exception: %s", type(e).__name__, exc_info=True)
    return JSONResponse({"success": False, "error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred"}}, 500)


handler = Mangum(app)
