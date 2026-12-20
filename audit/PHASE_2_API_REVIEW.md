# ReUtsav — Phase 2 API Review

**Date:** 2026-12-20 · **HEAD:** `664c420` · Read-only audit (no application files modified)
**Companion:** `audit/PHASE_2_REVIEW_REPORT.md`, `audit/PHASE_2_DATABASE_REVIEW.md`, `audit/PHASE_2_REMAINING_ISSUES.md`

Scope: verify every FoodLoop/FlowerLoop and supporting endpoint against `api.md`, the teammate's `audit/PHASE_2_API_CONTRACT_REPORT.md`, and actual runtime behavior.

> **Runtime caveat applied throughout:** at HEAD the backend cannot start as documented, and any `create_app()` instance returns **500 for every domain error** (the `ApiError` shadowing bug at `backend/app/main.py:182` — see executive report §1.1.3). Success paths and native FastAPI errors (422 body validation, 404 unmatched) work. Endpoint findings below therefore combine static verification (authoritative for routing/contracts) with the runtime observations actually captured.

---

## 1. Endpoint matrix (verified against router source)

Routers mounted by `create_app()` (`backend/app/main.py:80-83`): auth, users, organizations, weddings, food, flowers, matching, requests, impact, notifications, audit. **No `/agent` router** — confirmed by inspection and by runtime probe (`create_app()` app: 0 agent routes; the legacy module-level `app` does mount `/api/v1/agent/parse-listing`, which is the corruption issue, not a design choice).

| Method & path | File | Auth | Roles / access rules (verified in service code) |
|---|---|---|---|
| POST `/api/v1/auth/register` | `api/v1/auth.py:46` | Public + register rate limit | Creates user (+org for partners, `PENDING` verification), Argon2id hash, session, cookies |
| POST `/api/v1/auth/login` | `api/v1/auth.py:65` | Public + login rate limit (IP ×3, account) | Opaque session; legacy SHA-256 migration; suspended accounts rejected |
| POST `/api/v1/auth/logout` | `api/v1/auth.py:84` | Session (+CSRF if cookie) | Revokes session, clears cookies |
| POST `/api/v1/auth/logout-all` | `api/v1/auth.py:96` | Session (+CSRF) | Revokes all user sessions |
| GET/PATCH `/api/v1/users/me` | `api/v1/users.py:22,27` | Session | Self only; versioned profile update |
| GET `/api/v1/users/partners` | `api/v1/users.py:38` | Session | Verified orgs only via GSI; contact fields admin-only |
| GET `/api/v1/users` | `api/v1/users.py:50` | Session | **ADMIN**; bounded scan (documented limitation) |
| PATCH `/api/v1/users/{id}/verify` | `api/v1/users.py:66` | Session | **ADMIN**; syncs org verification; audited; notifies |
| PATCH `/api/v1/users/{id}/status` | `api/v1/users.py:84` | Session | **ADMIN**; SUSPENDED revokes all sessions; self-suspend blocked |
| POST/GET `/api/v1/organizations`, GET/PATCH `/{id}`, PATCH `/{id}/verify` | `api/v1/organizations.py` | Session | Create: NGO/RECYCLER/ADMIN, type must match role, one org per owner; read: verified-only unless owner/admin; verify: ADMIN |
| POST/GET `/api/v1/weddings`, GET/PATCH/DELETE `/{id}` | `api/v1/weddings.py` | Session | Create: ORGANIZER; read/update: owner/ADMIN; DELETE = soft archive |
| POST `/api/v1/food` | `api/v1/food.py:21` | Session | ORGANIZER, own wedding; always `safetyStatus=PENDING_REVIEW` |
| GET `/api/v1/food` | `api/v1/food.py:40` | Session | Organizer→own; ADMIN→all (safetyStatus/city GSI); partners→**ELIGIBLE only** |
| GET `/api/v1/food/{id}` | `api/v1/food.py:76` | Session | Owner/ADMIN always; partners only when ELIGIBLE (else 403) |
| PATCH `/api/v1/food/{id}` | `api/v1/food.py:86` | Session | Owner/ADMIN; blocked when reserved/completed/cancelled; safety-critical edits reset to PENDING_REVIEW |
| DELETE `/api/v1/food/{id}` | `api/v1/food.py:98` | Session | Owner/ADMIN; withdraw → CANCELLED; blocked while reserved |
| POST `/api/v1/food/{id}/safety-review` | `api/v1/food.py:109` | Session | **ADMIN**; SERVED/EXPOSED or missing storage → 409 `SAFETY_RULE_BLOCKED`; audited + notified |
| POST/GET `/api/v1/flowers`, GET/PATCH/DELETE `/{id}` | `api/v1/flowers.py` | Session | Create: ORGANIZER own wedding; contamination normalized + boolean flags; update/withdraw owner/ADMIN with same reserved/completed guards. **No role restriction on flower browse/detail** (see §4.4) |
| POST `/api/v1/matching/food/{id}`, `/flowers/{id}` | `api/v1/matching.py` | Session | Owner/ADMIN only (service-enforced); 409 when not eligible/available |
| POST `/api/v1/requests` | `api/v1/requests.py:21` | Session | Verified NGO (food) / RECYCLER (flower) only; role↔type cross-check; atomic reservation; optional `Idempotency-Key` header or body key |
| GET `/api/v1/requests`, GET `/{id}` | `api/v1/requests.py:38,55` | Session | Organizer/recipient partitions; ADMIN via status GSI; participant-only detail |
| PATCH `/api/v1/requests/{id}` | `api/v1/requests.py:65` | Session | Explicit transition matrix + actor sides (`models/enums.py:52`); ACCEPTED requires pickupTime (422) |
| POST `/api/v1/requests/{id}/schedule-pickup` | `api/v1/requests.py:77` | Session | Participant/ADMIN; requires pickupTime |
| POST `/api/v1/requests/{id}/confirm-pickup` and `/complete` | `api/v1/requests.py:89,106` | Session | ORGANIZER/PARTNER only (ADMIN rejected for physical handover); dual confirmation → COMPLETED; ADMIN resolves DISPUTED |
| GET `/api/v1/impact/platform` | `api/v1/impact.py:11` | **Public** | Aggregates only; COMPLETED-only; donations vs sales |
| GET `/api/v1/impact/me`, `/organizer/{id}`, `/weddings/{id}` | `api/v1/impact.py:16,24,33` | Session | Self / owner / owner-or-admin |
| GET `/api/v1/notifications`, POST `/mark-read` | `api/v1/notifications.py` | Session | Self only |
| GET `/api/v1/audit/entities/{id}`, `/types/{type}` | `api/v1/audit.py` | Session | **ADMIN** |
| GET `/health`, `/health/ready` | `main.py:85,95` | Public | ready probes all 11 tables → 503 |

Count check: **36 paths / 50 operations** — matches the contract report's claim (verified by inspection of route decorators; the runtime probe served `/openapi.json` with 200 but the count was not re-extracted because the served app is the corrupted legacy one).

## 2. Contract alignment with `api.md`

**Implemented and aligned:**
- Error envelope `{success:false,error:{code,message,requestId}}` (`main.py:109-157`) ✅ design; ❌ runtime (everything becomes `INTERNAL_ERROR`/500 except native errors).
- Auth: register/login/logout, `users/me` GET/PATCH, `users/partners` ✅. Server-derived identity everywhere; no browser-supplied `organizerId`/`recipientId`/role trusted (verified: request creation derives recipient from session; listings derive organizer from session).
- Weddings CRUD ✅ (alias tolerance `eventName`/`weddingName`, `venueName`/`venue` matches frontend payloads).
- FoodLoop: POST/GET/GET{id}/PATCH/safety-review ✅ exactly as specified, including "new listing is created with `safetyStatus=PENDING_REVIEW`, regardless of any AI output".
- FlowerLoop: POST/GET/GET{id}/PATCH ✅; contamination accepts list-or-string + booleans.
- Matching: POST `/matching/food/{id}`, `/matching/flowers/{id}` ✅ returns `matches` + `recommendations` + `reasons`/`reasonCodes` + `disclaimer` (superset of the api.md example; frontend `DataContext.fetchMatches` consumes `recommendations` ✅).
- Requests: POST/GET/GET{id}/PATCH/confirm-pickup/complete ✅ (+`schedule-pickup` extra). `recipientId` derived from session ✅. Over-quantity rejection ✅ (422 domain validation + atomic DB condition).
- Impact: `/impact/me`, `/impact/platform`, `/impact/weddings/{id}` ✅ (+`/impact/organizer/{id}` extra). COMPLETED-only ✅; donation/sale totals separate ✅.
- Pagination/filtering (§10 of api.md): bounded `limit` (1–50), opaque signed `nextToken`, `city`, `status`, `category`/`flowerType`, `pickupBefore`, plus `search`/`sort` extras on listings ✅. No unrestricted scans exposed ✅ (admin user list is the documented bounded-scan exception).
- Agent endpoints (§8): intentionally absent — correct for Phase 2 (Phase 3 gate).

**Deviations / gaps:**
1. **Idempotency is partial.** `api.md` §11: "Use idempotency keys for request creation and completion actions." Creation supports a key (header or body) but a **replay returns 409 `DUPLICATE` instead of the original response** (`dynamodb.py:811-812`, `local_json.py:505-506`) — that is duplicate *prevention*, not idempotent replay. Completion has no idempotency key at all (the dual-confirm flow is version-guarded and same-side repeats are harmless no-ops, which is acceptable but should be documented).
2. **S3 image upload endpoints are absent.** `imageKeys` are accepted on listings but there is no presigned upload/download route. `architecture.md` and phases.md (Day 2) expect presigned URLs; the teammate's report admits deferral. Not in `api.md`'s table, so not a contract violation — but it is a missing platform capability for Phase 2's "listing images" story.
3. `GET /impact/platform` is public. `api.md` allows "admin/approved public summary" — acceptable, but it does disclose the verified-partner count; fine for the hackathon, revisit for production.
4. Legacy enum aliases (`AFFORDABLE_SALE`, `PENDING`, `REQUESTED`) are accepted/normalized — useful for frontend compatibility, but the canonical set should be frozen and documented (phases.md Day-1 rule).

## 3. Listing lifecycle behaviors (FoodLoop / FlowerLoop)

Verified in service code:
- **Creation**: ownership of wedding enforced; food never auto-certified; quantity/storage validation; price required for `AFFORDABLE_*`/`SELL` (422 at schema layer, 409 at patch layer).
- **Update**: blocked when `quantityReserved > 0` or terminal status; safety-critical field edits (`preparedAt`, storage/handling/servingState/category) reset an ELIGIBLE listing to `PENDING_REVIEW` and clear review fields (non-admin) — a genuinely good food-safety property; version-conflict → 409.
- **Withdrawal (DELETE)**: blocked while reserved; sets `CANCELLED` + audit. ⚠️ See §4.1 — withdrawn food remains visible in partner feeds.
- **Flower contamination**: list/string/boolean normalization; `NONE` dropped when other tags exist; `UNKNOWN` blocks matching until clarified.

## 4. Issues found (beyond the merge corruption)

### 4.1 Withdrawn/cancelled listings stay visible in partner feeds (Medium)
`food_service.list` partner branch queries the `safetyStatus-createdAt-index` for `ELIGIBLE` only (`food_service.py:155-159`). Withdrawal changes `listingStatus` to `CANCELLED` but leaves `safetyStatus=ELIGIBLE`, and the default partner feed applies no `listingStatus` filter unless the caller passes `status=`. Result: **cancelled (and fully-reserved) food listings continue to appear in the NGO/recycler browse feed** until a client explicitly filters. Requests against them are still rejected at creation (409 UNAVAILABLE), so this is a UX/contract issue, not an integrity hole. Fix: default partner/public feeds to `listingStatus in (AVAILABLE, PARTIALLY_RESERVED)` or store a feed-friendly composite sort key.

### 4.2 Matching `distanceKm` is a self-reported/defaulted field presented as fact (Medium, integrity)
Organizations get `distanceKm: 5.0` by default at registration (`auth_service.py:81`, `user_service.py:226`). Matching scores location fit from it and prints "serves Pune (5.0 km)" in reason strings (`matching_service.py:144,265`). `agent.md`/system-prompt policy says never invent distance. The value is DB-backed, but the *default* is fabricated precision. Fix: mark distance as estimated/self-reported in the payload (e.g., `distanceEstimateKm` + `distanceSource`), or omit when defaulted.

### 4.3 Unverified partners leak into `incompatible` lists (Low)
Matching returns every organization of the type — including `PENDING`/`REJECTED` ones — in `incompatible` with names, to the listing owner (`matching_service.py:87-122`). The actor is the owner/admin, so this is business-informational rather than a breach, but it discloses partner existence and verification state to organizers. Consider filtering non-VERIFIED orgs out of the response entirely (they are not actionable candidates anyway).

### 4.4 Flower browse has no role restriction (Low, deviation)
The Phase 1 prototype blocked NGOs from flower listings; the Phase 2 `FlowerService.list/get` applies no role filter (any authenticated user can browse flowers). `PRD.md` journeys are NGO→food, recycler→flowers, and don't explicitly forbid NGO flower browsing; request creation still enforces RECYCLER→FLOWER and matching is owner-only. Document the intent or restore the filter.

### 4.5 Admin default list views lose pagination (Low)
`food_service.list:146-154`, `flower_service.list:132-140`, `request_service.list:208-214`: merged GSI pages with `nextToken=None` — silently truncated beyond the merge limit.

### 4.6 `get_client_ip` trusts the first `X-Forwarded-For` entry (Low)
`api/deps.py:80-84`. Behind API Gateway this is normally fine, but if the service is ever exposed directly, spoofed XFF headers rotate rate-limit buckets. Trust only gateway-set headers or use the connection IP when unproxyed.

### 4.7 CSRF/rate-limit coverage notes (Informational)
- CSRF is enforced only for cookie-authenticated mutations (`deps.py:124-126`) — correct double-submit design; Bearer clients are exempt by design.
- At runtime today, the 403 CSRF rejection and 429 rate-limit rejection both surface as 500 (shadowing bug). Requests are still **blocked** (fail-closed), but clients cannot distinguish them and every blocked request logs a full stack trace.

## 5. Authentication & authorization summary

- Identity strictly from verified sessions (Bearer or HttpOnly cookie); raw user IDs rejected (`resolve_session` minimum token length + hash lookup).
- Role gates verified per endpoint above; ownership checks centralized in `core/permissions.py` and enforced inside services (not just routers) — good defense in depth.
- Admin-only: user list, verify, account status, safety review, audit browse. Verified in code; runtime 403s are currently misreported as 500 (blocking still occurs).
- Participant-only request access with side resolution (ORGANIZER/PARTNER/ADMIN); ADMIN cannot fake physical handover confirmation.

## 6. Error handling

- Design: standardized envelope + request IDs + security headers + no stack traces to clients (`main.py:109-157`, `core/logging.py` redaction). Native 422/404 work at runtime.
- Runtime: **broken for all domain errors** (500 sweep) — the single highest-impact defect of the phase; fix is the merge repair.
- `DatabaseUnavailableError` → 503 design verified; readiness endpoint returns 503 with `DATABASE_UNAVAILABLE` (test exists, unrunnable).

## 7. Frontend contract alignment (claimed in `PHASE_2_API_CONTRACT_REPORT.md`)

Statically verified at code level: `DataContext.tsx` calls the real endpoints (`/users/me`, `/food`, `/flowers`, `/requests`, `/weddings`, `/users/partners`, `/matching/...` consuming `recommendations`, `/requests/{id}/complete`, `/food/{id}/safety-review` with `{status}`), `types.ts` carries the extended status unions, `api.ts` sends `credentials:'include'` + `X-CSRF-Token`, `AuthContext` logout calls `/auth/logout`. **However the frontend does not compile at HEAD** (see executive report §1.1.5), so none of this is exercisable; the "tsc passes" claim is false.

## 8. Verdict

- Endpoint surface and contracts: **complete and well-aligned** (~85–90%).
- Runtime correctness: **broken** until the merge repair lands (error contract 100% degraded; served app identity wrong).
- Missing vs platform docs: S3 upload flow (deferred, acknowledged), idempotent replay semantics (partial).
- API area estimate: **~60% overall** (design/code high, runtime low).
