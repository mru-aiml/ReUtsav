# ReUtsav — Phase 2 API Contract Report

**Base Path:** `/api/v1`  
**OpenAPI Version:** `2.0.0` (`GET /openapi.json` — 36 paths, 50 operations)  
**Error Envelope:** `{"success": false, "error": {"code": "...", "message": "...", "requestId": "..."}}`  
**AI Routes:** `/api/v1/agent/*` are **intentionally NOT mounted** in Phase 2.

---

## 1. Complete Endpoint Matrix

| Method | Path | Auth | Required Role | Key Request / Query | Success Status | Key Errors |
|---|---|---|---|---|---|---|
| GET | `/health` | Public | — | — | 200 | — |
| GET | `/health/ready` | Public | — | Probes active DB tables | 200 | 503 (`DATABASE_UNAVAILABLE`) |
| POST | `/api/v1/auth/register` | Public | — | `RegisterIn` (`name`, `email`, `password` ≥8, `role`/`roles`, `city`, optional org fields) | 201 | 409 (`DUPLICATE`), 422, 429 |
| POST | `/api/v1/auth/login` | Public | — | `LoginIn` (`email`, `password`) | 200 | 401 (`INVALID`), 429 |
| POST | `/api/v1/auth/logout` | Session | Any | Cookie auth requires `X-CSRF-Token` | 200 | 401, 403 |
| POST | `/api/v1/auth/logout-all` | Session | Any | Revokes all sessions for current user | 200 | 401, 403 |
| GET | `/api/v1/users/me` | Session | Any | — | 200 | 401 |
| PATCH | `/api/v1/users/me` | Session | Any | `ProfileUpdateIn` (`name`, `city`, `phone`) | 200 | 401, 403, 409 |
| GET | `/api/v1/users/partners` | Session | Any | `?role=&city=&limit=` (verified only via GSI) | 200 | 401 |
| GET | `/api/v1/users` | Session | `ADMIN` | `?limit=&nextToken=` | 200 | 401, 403 |
| PATCH | `/api/v1/users/{user_id}/verify` | Session | `ADMIN` | Optional `VerifyUserPatch` (`verificationStatus`, `reason`) | 200 | 401, 403, 404 |
| PATCH | `/api/v1/users/{user_id}/status` | Session | `ADMIN` | `AccountStatusPatch` (`ACTIVE`\|`SUSPENDED`\|`PENDING`, `reason`) | 200 | 401, 403, 404 |
| POST | `/api/v1/organizations` | Session | `NGO`, `RECYCLER`, `ADMIN` | `OrganizationIn` | 201 | 403, 409, 422 |
| GET | `/api/v1/organizations` | Session | Any | `?organizationType=&verificationStatus=&city=&limit=` | 200 | 401 |
| GET | `/api/v1/organizations/{org_id}` | Session | Any (verified) / Owner / `ADMIN` | — | 200 | 403, 404 |
| PATCH | `/api/v1/organizations/{org_id}` | Session | Owner / `ADMIN` | `OrganizationPatch` | 200 | 403, 404, 409 |
| PATCH | `/api/v1/organizations/{org_id}/verify` | Session | `ADMIN` | `OrganizationVerifyPatch` | 200 | 403, 404 |
| POST | `/api/v1/weddings` | Session | `ORGANIZER` | `WeddingIn` (supports `eventName`/`weddingName`, `venueName`/`venue`) | 201 | 403, 422 |
| GET | `/api/v1/weddings` | Session | `ORGANIZER`, `ADMIN` | `?limit=&nextToken=` | 200 | 400 (`INVALID_CURSOR`), 403 |
| GET | `/api/v1/weddings/{wedding_id}` | Session | Owner / `ADMIN` | — | 200 | 403, 404 |
| PATCH | `/api/v1/weddings/{wedding_id}` | Session | Owner / `ADMIN` | `WeddingPatch` | 200 | 403, 404, 409 |
| DELETE | `/api/v1/weddings/{wedding_id}` | Session | Owner / `ADMIN` | Soft-archives (`status=ARCHIVED`) | 200 | 403, 404 |
| POST | `/api/v1/food` | Session | `ORGANIZER` | `FoodIn` (starts `safetyStatus=PENDING_REVIEW`) | 201 | 403, 404, 422 |
| GET | `/api/v1/food` | Session | Any | `?status=&safetyStatus=&city=&category=&recoveryMode=&pickupBefore=&search=&sort=&limit=&nextToken=` | 200 | 400, 401 |
| GET | `/api/v1/food/{food_id}` | Session | Owner / `ADMIN` / Partner (only if `ELIGIBLE`) | — | 200 | 403, 404 |
| PATCH | `/api/v1/food/{food_id}` | Session | Owner / `ADMIN` | `FoodPatch` (safety-critical edit resets to `PENDING_REVIEW`) | 200 | 403, 409 |
| DELETE | `/api/v1/food/{food_id}` | Session | Owner / `ADMIN` | Withdraws (`CANCELLED`; blocked if reserved) | 200 | 403, 409 |
| POST | `/api/v1/food/{food_id}/safety-review` | Session | `ADMIN` | `FoodReviewIn` (`decision`/`status`, `reason`, `checklistRef`) | 200 | 403, 409 (`SAFETY_RULE_BLOCKED`) |
| POST | `/api/v1/flowers` | Session | `ORGANIZER` | `FlowerIn` (supports list or string `contamination` + booleans) | 201 | 403, 404, 422 |
| GET | `/api/v1/flowers` | Session | Any | `?status=&city=&flowerType=&condition=&recoveryMode=&pickupBefore=&search=&sort=&limit=&nextToken=` | 200 | 400, 401 |
| GET | `/api/v1/flowers/{flower_id}` | Session | Any | — | 200 | 404 |
| PATCH | `/api/v1/flowers/{flower_id}` | Session | Owner / `ADMIN` | `FlowerPatch` | 200 | 403, 409 |
| DELETE | `/api/v1/flowers/{flower_id}` | Session | Owner / `ADMIN` | Withdraws (`CANCELLED`; blocked if reserved) | 200 | 403, 409 |
| POST | `/api/v1/matching/food/{food_id}` | Session | Owner / `ADMIN` | Returns `matches`, `recommendations`, `incompatible`, `disclaimer` | 200 | 403, 409 (`NOT_ELIGIBLE`) |
| POST | `/api/v1/matching/flowers/{flower_id}` | Session | Owner / `ADMIN` | Returns `matches`, `recommendations`, `incompatible`, `disclaimer` | 200 | 403, 409 (`UNAVAILABLE`) |
| POST | `/api/v1/requests` | Session | Verified `NGO`/`RECYCLER` | `RequestIn` + optional `Idempotency-Key` header | 201 | 403, 409 (`DUPLICATE`/`UNAVAILABLE`), 422 |
| GET | `/api/v1/requests` | Session | Any | `?status=&limit=&nextToken=` | 200 | 400, 401 |
| GET | `/api/v1/requests/{request_id}` | Session | Participant / `ADMIN` | — | 200 | 403, 404 |
| PATCH | `/api/v1/requests/{request_id}` | Session | Participant / `ADMIN` | `RequestPatch` (validated state machine) | 200 | 403, 409 (`INVALID_TRANSITION`), 422 |
| POST | `/api/v1/requests/{request_id}/schedule-pickup` | Session | Participant / `ADMIN` | `SchedulePickupIn` | 200 | 403, 409, 422 |
| POST | `/api/v1/requests/{request_id}/confirm-pickup` | Session | `ORGANIZER` / `PARTNER` | `ConfirmPickupIn` | 200 | 403, 409 |
| POST | `/api/v1/requests/{request_id}/complete` | Session | `ORGANIZER` / `PARTNER` | `ConfirmPickupIn` (dual confirm required) | 200 | 403, 409 |
| GET | `/api/v1/impact/platform` | Public | — | `COMPLETED` records only; donations vs sales separated | 200 | — |
| GET | `/api/v1/impact/me` | Session | Any | Current user's verified impact | 200 | 401 |
| GET | `/api/v1/impact/organizer/{organizer_id}` | Session | Owner / `ADMIN` | — | 200 | 403 |
| GET | `/api/v1/impact/weddings/{wedding_id}` | Session | Owner / `ADMIN` | — | 200 | 403, 404 |
| GET | `/api/v1/notifications` | Session | Any | `?limit=&nextToken=` | 200 | 401 |
| POST | `/api/v1/notifications/mark-read` | Session | Any | `?sortKey=` | 200 | 401 |
| GET | `/api/v1/audit/entities/{entity_id}` | Session | `ADMIN` | `?limit=&nextToken=` | 200 | 403 |
| GET | `/api/v1/audit/types/{resource_type}` | Session | `ADMIN` | `?limit=&nextToken=` | 200 | 403 |

---

## 2. Minimal Frontend Contract Alignment Changes

No visual redesigns were made. Four minimal files were updated so the existing React client works seamlessly with Phase 2:
- `frontend/src/services/api.ts`: added `credentials: 'include'` and automatic `X-CSRF-Token` header forwarding for cookie-authenticated mutations.
- `frontend/src/context/AuthContext.tsx`: logout now calls `POST /api/v1/auth/logout` and clears token.
- `frontend/src/types.ts`: expanded `Listing.status`, `Listing.safety`, and `Req.status` unions to include canonical statuses (`PARTIALLY_RESERVED`, `RESERVED`, `CANCELLED`, `PENDING_REVIEW`, `NEEDS_INFORMATION`, `PICKUP_SCHEDULED`, `COLLECTED`, `DISPUTED`).
- `frontend/src/pages/Dashboard.tsx`, `DataContext.tsx`, `Loop.tsx`: handled `COLLECTED` confirmation button visibility, array-formatted `contamination`, and `PENDING_REVIEW`/`PARTIALLY_RESERVED` filtering.

**Note for Frontend Lead:**
- Registration password minimum is now **8 characters** on the backend (`RegisterIn`). Consider updating the frontend client validation message from 6 to 8 characters during UI polish.
- Landing page public stats (`Landing.tsx`) currently compute from authenticated `requests` context; wiring `GET /api/v1/impact/platform` allows showing live verified stats before login.
- **Verification:** `tsc --noEmit` passes with exit code 0.
