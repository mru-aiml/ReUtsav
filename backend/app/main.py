"""ReUtsav API. In-memory store behind DB so DynamoDB repositories can replace it.
Dev auth only: login/register issue an opaque session token; send it as
"Authorization: Bearer <token>". Raw user IDs are never accepted as credentials.
Use Cognito or signed tokens before any pilot."""
import hashlib, re, secrets
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from uuid import uuid4
from fastapi import APIRouter, Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum
from pydantic import BaseModel, Field

class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        self.code, self.message, self.status = code, message, status

now = lambda: datetime.now(timezone.utc).isoformat()
nid = lambda p: f"{p}_{uuid4().hex[:6]}"
h = lambda p: hashlib.sha256(p.encode()).hexdigest()
SESSION_TTL = timedelta(hours=24)
def U(i, n, e, r, c, v=True, **x): return dict(userId=i, name=n, email=e, role=r, city=c, verified=v, createdAt=now(), pw=h("demo1234"), **x)
DB = {"users": {u["userId"]: u for u in [
    U("org_1", "Priya Sharma", "priya@example.com", "ORGANIZER", "Pune"),
    U("adm_1", "ReUtsav Admin", "admin@reutsav.in", "ADMIN", "Pune"),
    U("ngo_1", "Annapurna Foundation", "help@annapurna.org", "NGO", "Pune", accepts=["VEG", "NON_VEG"], distanceKm=3.1),
    U("rec_1", "Phool Upcycle Co.", "hello@phool.in", "RECYCLER", "Pune", accepts=["Marigold", "Rose"], distanceKm=4.2)]},
    "weddings": {}, "food": {}, "flowers": {}, "requests": {}, "sessions": {}}

def issue_token(user_id: str) -> str:
    """Create an opaque, expiring session token. Never use the raw user ID."""
    token = secrets.token_urlsafe(32)
    DB["sessions"][token] = {"userId": user_id, "expiresAt": (datetime.now(timezone.utc) + SESSION_TTL).isoformat()}
    return token

def me(authorization: Optional[str] = Header(None)):
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token: raise ApiError("UNAUTHORIZED", "Please log in", 401)
    session = DB["sessions"].get(token)
    if not session: raise ApiError("UNAUTHORIZED", "Please log in", 401)
    if datetime.fromisoformat(session["expiresAt"]) <= datetime.now(timezone.utc):
        DB["sessions"].pop(token, None)
        raise ApiError("UNAUTHORIZED", "Please log in", 401)
    u = DB["users"].get(session["userId"])
    if not u: raise ApiError("UNAUTHORIZED", "Please log in", 401)
    return u
def need(u, *roles):
    if u["role"] not in roles: raise ApiError("FORBIDDEN", "Your role cannot do this", 403)
def get(table, i, label):
    if i not in DB[table]: raise ApiError("NOT_FOUND", f"{label} not found", 404)
    return DB[table][i]
pub = lambda u: {k: v for k, v in u.items() if k != "pw"}

class RegisterIn(BaseModel):
    name: str = Field(min_length=2); email: str = Field(pattern=r"^\S+@\S+\.\S+$"); password: str = Field(min_length=6)
    role: Literal["ORGANIZER", "NGO", "RECYCLER"]; city: str = Field(min_length=1)
class LoginIn(BaseModel): email: str; password: str
class WeddingIn(BaseModel): weddingName: str; eventDate: str; venue: str; guestCount: int = Field(gt=0); city: str
class FoodIn(BaseModel):
    weddingId: str; foodName: str; category: Literal["VEG", "NON_VEG"]; quantityKg: float = Field(gt=0, description="Quantity must be greater than zero")
    preparedAt: str; storageCondition: str; recoveryMode: Literal["DONATE", "AFFORDABLE_SALE"]; askingPrice: Optional[float] = None; pickupDeadline: str; city: str
class FlowerIn(BaseModel):
    weddingId: str; flowerType: str; quantityKg: float = Field(gt=0); condition: Literal["GOOD", "MIXED", "DAMAGED"]
    contamination: str = "NONE"; recoveryMode: Literal["SELL", "DONATE"]; askingPrice: Optional[float] = None; pickupDeadline: str = ""; city: str
class SafetyIn(BaseModel): status: Literal["ELIGIBLE", "REJECTED"]
class ReqIn(BaseModel):
    listingId: str; listingType: Literal["FOOD", "FLOWER"]; requestedQuantityKg: float = Field(gt=0); offeredPrice: Optional[float] = None
class ReqPatch(BaseModel): status: Literal["ACCEPTED", "REJECTED"]; pickupTime: Optional[str] = None
class TextIn(BaseModel): text: str = Field(min_length=5)

r = APIRouter(prefix="/api/v1")

@r.post("/auth/register")
def register(b: RegisterIn):
    if any(u["email"] == b.email for u in DB["users"].values()): raise ApiError("DUPLICATE", "Email already registered", 409)
    u = U(nid("usr"), b.name, b.email, b.role, b.city, v=b.role == "ORGANIZER"); u["pw"] = h(b.password)
    if b.role != "ORGANIZER": u.update(accepts=["VEG"] if b.role == "NGO" else ["Marigold", "Rose"], distanceKm=5)
    DB["users"][u["userId"]] = u; return {"success": True, "token": issue_token(u["userId"]), "user": pub(u)}
@r.post("/auth/login")
def login(b: LoginIn):
    u = next((x for x in DB["users"].values() if x["email"] == b.email and x["pw"] == h(b.password)), None)
    if not u: raise ApiError("INVALID_LOGIN", "Wrong email or password", 401)
    return {"success": True, "token": issue_token(u["userId"]), "user": pub(u)}
@r.get("/users/me")
def profile(u=Depends(me)): return {"success": True, "user": pub(u)}
@r.get("/users/partners")
def partners(u=Depends(me)): return {"success": True, "partners": [pub(x) for x in DB["users"].values() if x["role"] in ("NGO", "RECYCLER") and x["verified"]]}
@r.get("/users")
def all_users(u=Depends(me)):
    need(u, "ADMIN"); return {"success": True, "users": [pub(x) for x in DB["users"].values() if x["role"] != "ORGANIZER"]}
@r.patch("/users/{uid}/verify")
def verify(uid: str, u=Depends(me)):
    need(u, "ADMIN"); t = get("users", uid, "User"); t["verified"] = not t["verified"]; return {"success": True, "user": pub(t)}

@r.post("/weddings")
def add_wedding(b: WeddingIn, u=Depends(me)):
    need(u, "ORGANIZER"); w = dict(b.model_dump(), weddingId=nid("wed"), organizerId=u["userId"], status="PLANNED"); DB["weddings"][w["weddingId"]] = w; return {"success": True, **w}
@r.get("/weddings")
def list_weddings(u=Depends(me)): return {"success": True, "items": [w for w in DB["weddings"].values() if w["organizerId"] == u["userId"]]}
@r.get("/weddings/{wid}")
def one_wedding(wid: str, u=Depends(me)):
    w = get("weddings", wid, "Wedding")
    if w["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your wedding", 403)
    return {"success": True, **w}
@r.patch("/weddings/{wid}")
def edit_wedding(wid: str, b: dict, u=Depends(me)):
    w = one_wedding(wid, u); w.update({k: v for k, v in b.items() if k in ("weddingName", "eventDate", "venue", "guestCount", "city", "status")}); return {"success": True, **DB["weddings"][wid]}

def make_listing(table, idp, kind, b, u):
    need(u, "ORGANIZER"); w = get("weddings", b.weddingId, "Wedding")
    if w["organizerId"] != u["userId"]: raise ApiError("FORBIDDEN", "Not your wedding", 403)
    if b.recoveryMode in ("SELL", "AFFORDABLE_SALE") and not (b.askingPrice or 0) > 0: raise ApiError("VALIDATION_ERROR", "Asking price is required for sales")
    l = dict(b.model_dump(), organizerId=u["userId"], status="AVAILABLE", createdAt=now()); l[idp] = nid(kind); l["id"] = l[idp]
    if kind == "food": l["safetyStatus"] = "PENDING"
    DB[table][l["id"]] = l; return {"success": True, idp: l["id"], "status": "AVAILABLE", "message": f"{kind.title()} listing created successfully"}
def browse(table, u, status, city):
    items = [l for l in DB[table].values() if (not status or l["status"] == status) and (not city or l["city"] == city)]
    if u["role"] == "ORGANIZER": items = [l for l in items if l["organizerId"] == u["userId"]]
    if table == "food" and u["role"] in ("NGO", "RECYCLER"): items = [l for l in items if l["safetyStatus"] == "ELIGIBLE"]
    return {"success": True, "items": items}
@r.post("/food")
def add_food(b: FoodIn, u=Depends(me)): return make_listing("food", "foodId", "food", b, u)
@r.get("/food")
def list_food(status: Optional[str] = None, city: Optional[str] = None, u=Depends(me)): return browse("food", u, status, city)
@r.get("/food/{i}")
def one_food(i: str, u=Depends(me)): return {"success": True, **get("food", i, "Food listing")}
@r.post("/food/{i}/safety-review")
def safety(i: str, b: SafetyIn, u=Depends(me)):
    need(u, "ADMIN"); l = get("food", i, "Food listing"); l["safetyStatus"] = b.status; l["reviewedBy"] = u["userId"]; return {"success": True, "safetyStatus": b.status}
@r.post("/flowers")
def add_flower(b: FlowerIn, u=Depends(me)): return make_listing("flowers", "flowerId", "flower", b, u)
@r.get("/flowers")
def list_flowers(status: Optional[str] = None, city: Optional[str] = None, u=Depends(me)): return browse("flowers", u, status, city)
@r.get("/flowers/{i}")
def one_flower(i: str, u=Depends(me)): return {"success": True, **get("flowers", i, "Flower listing")}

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
def match_food(i: str, u=Depends(me)): return match("food", i, u)
@r.post("/matching/flowers/{i}")
def match_flowers(i: str, u=Depends(me)): return match("flowers", i, u)

@r.post("/requests")
def add_request(b: ReqIn, u=Depends(me)):
    need(u, "NGO", "RECYCLER")
    if not u["verified"]: raise ApiError("NOT_VERIFIED", "Only verified partners can send requests", 403)
    if (u["role"] == "NGO") != (b.listingType == "FOOD"): raise ApiError("FORBIDDEN", "NGOs request food and recyclers request flowers", 403)
    l = get("food" if b.listingType == "FOOD" else "flowers", b.listingId, "Listing")
    if l["status"] != "AVAILABLE": raise ApiError("UNAVAILABLE", "Listing is no longer available", 409)
    if b.listingType == "FOOD" and l["safetyStatus"] != "ELIGIBLE": raise ApiError("NOT_ELIGIBLE", "Food has not passed the safety review", 409)
    if b.requestedQuantityKg > l["quantityKg"]: raise ApiError("VALIDATION_ERROR", f"Quantity cannot exceed {l['quantityKg']} kg")
    if any(x["listingId"] == b.listingId and x["recipientId"] == u["userId"] and x["status"] in ("PENDING", "ACCEPTED") for x in DB["requests"].values()):
        raise ApiError("DUPLICATE", "You already requested this listing", 409)
    q = dict(b.model_dump(), requestId=nid("req"), organizerId=l["organizerId"], recipientId=u["userId"], recipientName=u["name"], status="PENDING", confirmedBy=[], createdAt=now())
    DB["requests"][q["requestId"]] = q; l["status"] = "REQUESTED"; return {"success": True, "requestId": q["requestId"], "status": "PENDING"}
@r.get("/requests")
def list_requests(u=Depends(me)):
    k = {"ORGANIZER": "organizerId", "NGO": "recipientId", "RECYCLER": "recipientId"}.get(u["role"])
    return {"success": True, "items": [q for q in DB["requests"].values() if not k or q[k] == u["userId"]]}
def listing_of(q): return DB["food" if q["listingType"] == "FOOD" else "flowers"][q["listingId"]]
@r.patch("/requests/{i}")
def decide(i: str, b: ReqPatch, u=Depends(me)):
    need(u, "ORGANIZER"); q = get("requests", i, "Request")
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
def impact_all(): return {"success": True, **totals(DB["requests"].values())}

@r.post("/agent/parse-listing")
def parse(b: TextIn, u=Depends(me)):
    """Placeholder extractor. Replace with the Strands agent; drafts are never auto-published."""
    t, out = b.text.lower(), []
    kg = lambda w: next((float(a or c) for a, c in re.findall(rf"(\d+)\s*kg[^.,]*?(?:{w})|(?:{w})[^.,]*?(\d+)\s*kg", t) if a or c), 0)
    mode = "SELL" if re.search(r"sell|price", t) else "DONATE"
    for f in ("marigold", "rose"):
        if kg(f): out.append(dict(type="FLOWER", flowerType=f.title(), quantityKg=kg(f), recoveryMode=mode))
    if kg("food|rice|dal|curry|pulao|paneer|roti"): out.append(dict(type="FOOD", foodName="Surplus food", quantityKg=kg("food|rice|dal|curry|pulao|paneer|roti"), recoveryMode="DONATE" if mode == "DONATE" else "AFFORDABLE_SALE"))
    return {"success": True, "drafts": out, "note": "Review and edit before publishing"}

app = FastAPI(title="ReUtsav API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+", allow_methods=["*"], allow_headers=["*"])
app.include_router(r)
@app.get("/health")
def health(): return {"status": "healthy", "application": "ReUtsav"}
@app.exception_handler(ApiError)
async def api_err(_: Request, e: ApiError): return JSONResponse({"success": False, "error": {"code": e.code, "message": e.message}}, e.status)
@app.exception_handler(RequestValidationError)
async def val_err(_: Request, e: RequestValidationError):
    m = e.errors()[0]; return JSONResponse({"success": False, "error": {"code": "VALIDATION_ERROR", "message": f"{'.'.join(str(x) for x in m['loc'][1:])}: {m['msg']}"}}, 422)
handler = Mangum(app)
