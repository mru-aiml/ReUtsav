# Backend Audit — ReUtsav FastAPI Application

**Target:** `backend/app/main.py` (single module, 209 lines), `backend/requirements.txt`, `backend/README.md`.
**Important test caveat:** the module imports `mangum`, which is **not installed** in either available interpreter. Startup fails as checked out. All endpoint verification below used a **read-only in-process stub** (`sys.modules["mangum"] = SimpleNamespace(Mangum=lambda app: app)`) so the actual FastAPI routes and business logic could be exercised. No repository file was changed.

---

## 1. Application startup

| Check | Result |
|---|---|
| `python -c "import backend.app.main"` | **Fail** — `ModuleNotFoundError: No module named 'mangum'` |
| `.venv\Scripts\python.exe` import with `backend/` on path | **Fail** — same error |
| Import with in-memory stub | Pass — 25 routes registered |
| `GET /health` | 200 `{"status":"healthy","application":"ReUtsav"}` |
| `GET /openapi.json`, `/docs`, `/redoc` | 200 |
| Live uvicorn for browser E2E | Only possible with the stub launcher |

`backend/requirements.txt` lists `mangum`, so a fresh `pip install -r backend/requirements.txt` would fix local startup — but the root `requirements.txt` omits it, and no environment/lockfile pins a working combination.

---

## 2. Architecture observed

- One module contains: in-memory `DB` dict, Pydantic request models, `Depends(me)` auth, role helpers, all routes, business rules, exception handlers, CORS, and Mangum handler.
- No service layer, repository layer, schemas package, routers package, or configuration module — unlike the structure proposed in `architecture.md`.
- Errors use a consistent envelope via `ApiError` handler and a `RequestValidationError` handler returning code `VALIDATION_ERROR` with status 422. Some business errors use status 400 rather than the documented 422.
- `DB` shape: `users`, `weddings`, `food`, `flowers`, `requests`; four seeded users with password `demo1234`.

---

## 3. Endpoint implementation and verification

Full method/path/schema detail is in `API_ENDPOINT_MATRIX.md`. Summary of executed results (54/56 harness assertions passed; the two "failures" were harness expectation errors, not application defects — see notes):

### Authentication and users
| Endpoint | Result |
|---|---|
| `POST /auth/register` | 200; duplicate email 409; invalid email 422 |
| `POST /auth/login` | 200 for all four demo accounts; wrong password 401 |
| `GET /users/me` | 200 with token; 401 without |
| `GET /users/partners` | 200; verified NGO/recycler only |
| `GET /users` | 403 organizer; 200 admin |
| `PATCH /users/{uid}/verify` | Admin toggles verification (browser-verified) |
| `POST /auth/logout` | **Missing** |
| `PATCH /users/me` | **Missing** (documented in `api.md`) |

### Weddings
| Endpoint | Result |
|---|---|
| `POST /weddings` | 200; 403 for NGO; ownership assigned from token |
| `GET /weddings` | Scoped to owner (verified) |
| `GET /weddings/{wid}` | Ownership check present |
| `PATCH /weddings/{wid}` | Present; accepts arbitrary `dict` body (unvalidated) |

### FoodLoop
| Endpoint | Result |
|---|---|
| `POST /food` | 200; quantity 0 → 422; sale without price → 400; foreign wedding → 403 |
| `GET /food` | Organizer sees own; NGO sees only `ELIGIBLE`; unverified food hidden (verified) |
| `GET /food/{id}` | 200 for **any** authenticated user — access-control gap (verified with NGO token on unreviewed listing) |
| `POST /food/{id}/safety-review` | 403 organizer; 200 admin; sets `ELIGIBLE` |
| `PATCH /food/{id}` | **Missing** (documented) |

### FlowerLoop
| Endpoint | Result |
|---|---|
| `POST /flowers` | 200; sale without price rejected by shared logic |
| `GET /flowers` | Role/city/status filtering works; recycler sees listing |
| `GET /flowers/{id}` | Same missing access-control issue as food |
| `PATCH /flowers/{id}` | **Missing** (documented) |

### Matching
| Endpoint | Result |
|---|---|
| `POST /matching/food/{id}` | 409 before safety review; 200 after, returns verified NGO with score 90 |
| `POST /matching/flowers/{id}` | 200, returns verified recycler with score 92 |
| Ownership | Non-owner gets 403 |
| Response shape | `{listingId, recommendations:[{partnerId, partnerName, distanceKm, compatibilityScore, status, reason}]}` — **differs from `api.md`** (`matches`, `score`, `reasons`, `disclaimer`) |
| Hard filters | Verified partners only; food requires human `ELIGIBLE`; flower compatibility via `accepts` list |

Note: `score()` uses a constant `t = 90` for "time fit" and does **not** check pickup deadline or remaining quantity. The spec requires those hard filters.

### Requests
| Endpoint | Result |
|---|---|
| `POST /requests` | NGO→food 200; recycler→flower 200; role mismatch 403; unverified partner 403; unreviewed food 409; over-quantity 400 (separately verified: `{"code":"VALIDATION_ERROR","message":"Quantity cannot exceed 2.0 kg"}`); duplicate 409 |
| `GET /requests` | Scoped by role (organizer/recipient); admin sees all |
| `PATCH /requests/{id}` | 403 for non-owner; 400 when accepting without pickup; 200 with pickup; second transition 409 |
| `POST /requests/{id}/complete` | 403 outsider; first side keeps status `ACCEPTED`; second side sets `COMPLETED` (browser-verified) |
| `GET /requests/{id}` | **Missing** (documented) |
| `POST /requests/{id}/confirm-pickup` | **Missing** (documented; `/complete` covers confirmation) |

**Harness note:** two initial "FAIL" lines were caused by my harness expecting 400 for an over-quantity request on an already-`REQUESTED` listing (backend correctly returned 409 first) and expecting status `PENDING` after a single completion (correct response was `ACCEPTED`). Both behaviours were re-tested correctly and pass.

### Impact
| Endpoint | Result |
|---|---|
| `GET /impact/organizer/{oid}` | Owner/admin only; 403 otherwise; foodKg reflects completed request |
| `GET /impact/platform` | 200 **without authentication** (aggregate only, no PII) |
| `GET /impact/me`, `/impact/weddings/{id}` | **Missing** (documented) |

### AI placeholder
| Endpoint | Result |
|---|---|
| `POST /agent/parse-listing` | 200 with regex drafts; **schema is `{text}` only**, no `listingType`; collides with the AI router's route of the same path |

---

## 4. CORS, errors, logging

- CORS uses `allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+"`, `allow_methods=["*"]`, `allow_headers=["*"]`.
  - Preflight from `http://localhost:5173` → 200 with correct `Access-Control-Allow-Origin` (verified).
  - Preflight from `https://evil.example` → no allow-origin header (verified).
  - No production origin is configured; any localhost port is trusted.
- Exception envelopes are consistent for `ApiError` and validation errors.
- No structured logging, request IDs, correlation IDs, or metrics. No audit events for verification, safety decisions, or completion.
- No global 500 handler; unexpected exceptions would surface FastAPI's default response.

---

## 5. Data integrity and concurrency

- Duplicate email scan and duplicate request scan are in-memory `any()` checks — not atomic. Two concurrent requests could both pass.
- Request creation sets the listing to `REQUESTED` immediately; there is no partial reservation and no release-on-timeout.
- Completion appends `ORGANIZER`/`PARTNER` to `confirmedBy`; a duplicate confirmation from the same side is silently ignored (idempotent-ish) but no audit record is written.
- `PATCH /weddings/{wid}` accepts a raw dict and whitelists fields — acceptable but unvalidated types.
- All data disappears on process restart (confirmed: each harness run began with only seed users).

---

## 6. Contract drift (`api.md` vs implementation)

| Concern | `api.md` | Implementation |
|---|---|---|
| Registration | `roles: ["ORGANIZER"]` | `role: "ORGANIZER"` |
| Wedding fields | `eventName`, `venueName`, `area` | `weddingName`, `venue` |
| Food quantity | `quantityAvailable`, `quantityUnit` | `quantityKg` |
| Food category | `RICE`, etc. | `VEG` / `NON_VEG` |
| Food handling | `storageDetails`, `handlingDetails` | `storageCondition` |
| Safety status | `PENDING_REVIEW` | `PENDING` |
| Review body | `decision`, `reason` | `status` |
| Money | integer paise | float rupees |
| Matching response | `matches`, `score`, `reasons`, `disclaimer` | `recommendations`, `compatibilityScore`, `reason` |
| Request quantity | `requestedQuantity` | `requestedQuantityKg` |
| Completion | `confirm-pickup` + `complete` | `complete` only |
| Impact | `/impact/me`, `/impact/weddings/{id}` | `/impact/organizer/{oid}`, `/impact/platform` |
| Pagination | `limit`, `nextToken` | none |
| Errors | `success:false, error:{...}` | matching/impact endpoints omit `success` |
| AI parse | `listingType` + `text` | `text` only |

Frontend code follows the **implementation**, not the spec, for the working flows; the AI module follows neither exactly.

---

## 7. Verdict

**Backend completion: 55%.** The demo workflows are real and pass direct testing, and food-safety gating plus role separation are genuinely enforced. However startup is broken without an extra install step, authentication is unsafe, several documented endpoints are absent, there is no persistence, no pagination, no idempotency, no audit trail, and no AI integration.
