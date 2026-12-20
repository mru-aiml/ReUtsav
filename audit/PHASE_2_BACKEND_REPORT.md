# ReUtsav — Phase 2 Backend Report

**Date:** 2026-12-20  
**Scope:** Persistent Backend & Database Foundation (excluding Phase 3 AI integration)

---

## 1. Repository State Discrepancy (Important)

The Phase 2 brief stated that Phase 0 (Stabilization) and Phase 1 (Security Foundation) were already implemented and referenced five files under `audit/`:
- `audit/AUDIT_REPORT.md`
- `audit/BACKEND_AUDIT.md`
- `audit/API_ENDPOINT_MATRIX.md`
- `audit/PHASE_0_FIX_REPORT.md`
- `audit/PHASE_1_SECURITY_REPORT.md`

**Actual repository state inspected on branch `main` (HEAD `e51fb32`):**
- None of the `audit/` files existed in the repository.
- `backend/app/main.py` was still a single 209-line prototype using:
  - an in-memory Python `DB` dict,
  - unsalted SHA-256 password hashing,
  - raw `userId` passed directly as `Authorization: Bearer <userId>`,
  - no HttpOnly session cookies, no CSRF protection, no session expiry/revocation,
  - no rate limiting, no audit logs, no notification storage,
  - wide-open localhost CORS regex (`allow_methods=["*"]`, `allow_headers=["*"]`),
  - a placeholder `/api/v1/agent/parse-listing` route mounted in `main.py`.

Rather than proceeding without security protections, **Phase 1 security controls were implemented cleanly as part of Phase 2** alongside the full persistent backend foundation.

---

## 2. Architecture Decisions

- **Database:** Preserved **Amazon DynamoDB** as specified in `database.md` and `architecture.md`. No SQLite, PostgreSQL, or MongoDB was introduced.
- **Modular Structure:** Replaced monolithic `backend/app/main.py` with:
  - `app/core/` — config (with strict production guardrails), standardized errors, redacted JSON logging, Argon2id/CSRF/token security, RBAC/ownership permissions, HMAC-signed opaque cursor pagination.
  - `app/models/enums.py` — canonical enums, contamination/mode normalizers, explicit recovery request state-transition matrix.
  - `app/database/` — canonical DynamoDB table/GSI/TTL schema (`schema.py`), explicit storage factory (`connection.py`), `repositories/dynamodb.py` (production `boto3`), `repositories/local_json.py` + `local_store.py` (dev/test persistent atomic JSON store — strictly rejected when `APP_ENV=production`).
  - `app/schemas/` — strict Pydantic v2 validation models aligned with both `api.md` and existing frontend payloads.
  - `app/services/` — `auth_service`, `user_service`, `wedding_service`, `food_service`, `flower_service`, `matching_service`, `request_service`, `impact_service`, `audit`, `notifications`, `rate_limit`.
  - `app/api/deps.py` & `app/api/v1/` — 11 domain routers mounted under `/api/v1`.
- **AI Router Boundary:** `/api/v1/agent/*` is **NOT mounted** in Phase 2 (verified by automated test and OpenAPI inspection).
- **AWS Packaging:** `handler = Mangum(app)` preserved; full AWS SAM template written in `backend/template.yaml`.

---

## 3. Security Controls Implemented (Phase 1 Preserved/Hardened)

| Control | Implementation |
|---|---|
| Password hashing | Argon2id (`argon2-cffi`, `time_cost=2, memory_cost=65536, parallelism=2`) |
| Legacy migration | Unsalted SHA-256 hashes verified once via `hmac.compare_digest` and transparently re-hashed to Argon2id on successful login |
| Session tokens | CSPRNG opaque tokens (`secrets.token_urlsafe(32)`); only SHA-256 `tokenHash` stored in `Sessions` table; raw `userId` rejected with `401` |
| Cookies & CSRF | HttpOnly session cookie (`ru_session`) + readable CSRF cookie (`ru_csrf`); cookie-authenticated mutations require valid `X-CSRF-Token` header (`403` otherwise) |
| Expiration & revocation | `POST /auth/logout` revokes active session; `POST /auth/logout-all` revokes all user sessions; expired/revoked sessions return `401`; DynamoDB TTL auto-cleans expired records |
| Authorization | Centralized `app/core/permissions.py` + service-level RBAC and ownership checks (`403` on cross-user, cross-org, non-admin calls) |
| Account suspension | Admin `PATCH /users/{id}/status` revokes all active sessions immediately when set to `SUSPENDED` |
| CORS | Explicit allowlist from `CORS_ALLOWED_ORIGINS` (wildcard `*` rejected at config validation time) |
| Rate limiting | DB-backed fixed-window counters in `RateLimits` table with TTL (`429` on breach) |
| Logging & errors | Structured JSON logger with recursive secret/PII redaction; standardized error envelope with `requestId`; no stack traces leaked |
| Production guardrails | `Settings` validator forbids `STORAGE_BACKEND=local_json`, weak `CURSOR_SIGNING_SECRET`, `COOKIE_SECURE=false`, or `ALLOW_DEMO_SEED=true` when `APP_ENV=production` |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` |

---

## 4. Business Logic Implemented

- **FoodLoop:** Listings always start `PENDING_REVIEW` (never auto-certified). Unreviewed food is hidden from partners and blocked from matching/requests. `SERVED`/`EXPOSED` or incomplete food cannot be marked `ELIGIBLE` (`409 SAFETY_RULE_BLOCKED`). Safety-critical edits reset `ELIGIBLE` listings back to `PENDING_REVIEW`. Donation (`DONATE`) and affordable recovery (`AFFORDABLE_RECOVERY`) workflows are separated.
- **FlowerLoop:** Captures `condition` and explicit contamination (`PLASTIC`, `WIRE`, `FOAM`, `THREAD`, `OTHER`, `UNKNOWN`, `NONE` plus boolean flags `hasPlastic`/`hasWire`/`hasFoam`). Withdraw blocked while quantity is reserved.
- **Deterministic Matching Engine:** Queries real DB-backed `Organizations` only; hard filters run before scoring (verification, city/service area, pickup feasibility, category/flower type, condition, contamination compatibility, capacity min/max, recovery mode). Returns both `matches`/`recommendations` (with scores and reason codes) and structured `incompatible` lists. Contaminated flowers are **never** routed to recyclers that cannot handle those contaminants.
- **Recovery Request State Machine:** Explicit transition matrix covering `PENDING`, `ACCEPTED`, `REJECTED`, `PICKUP_SCHEDULED`, `COLLECTED`, `COMPLETED`, `CANCELLED`, `DISPUTED`. Atomic quantity reservation/release + duplicate active-request lock + idempotency key support. Requires dual handover confirmation (`ORGANIZER` + `PARTNER`) before reaching `COMPLETED` (unless admin resolves a `DISPUTED` request).
- **Verified Impact:** Counts **`COMPLETED`** requests only. Donations and commercial sales/revenue are separated.
- **Notifications & Audit:** Persistent in-app notifications emitted post-commit (separate from core DB transaction so external adapters can plug in later without risking rollback). Audit events recorded for auth, verification, safety review, listings, and request transitions.

---

## 5. Verification Summary

| Check | Status | Result |
|---|---|---|
| Backend unit + workflow + security tests | **VERIFIED (Local)** | 7/7 passed |
| DynamoDB integration tests (`moto` `mock_aws`, real `boto3`) | **VERIFIED (Local)** | 8/8 passed (total **15/15 passed in 3.10s**) |
| Live `uvicorn` startup + `/health`, `/health/ready`, `/openapi.json` | **VERIFIED (Local)** | All HTTP 200 |
| OpenAPI inspection (`agent` routes excluded) | **VERIFIED (Local)** | 36 paths, 50 operations, 0 `/agent` routes |
| `scripts/init_dynamodb.py` idempotency (`moto`) | **VERIFIED (Local)** | 11 created on run 1, 0 on run 2 |
| `scripts/seed_dev.py` idempotency | **VERIFIED (Local)** | 4 seeded on run 1, 4 skipped on run 2 |
| Frontend `tsc --noEmit` | **VERIFIED (Local)** | Exit 0 (no type errors) |
| Live AWS DynamoDB / Lambda / API Gateway / S3 deployment | **UNVERIFIED** | `aws` CLI, `docker`, and AWS credentials are not available in this environment |

---

## 6. Deployment Requirements & Known Limitations

- **AWS deployment prerequisites:** Install AWS CLI & SAM CLI, configure credentials for target region (`ap-south-1` recommended), deploy `backend/template.yaml` with a strong `CursorSigningSecret` (≥ 24 chars) and explicit HTTPS `CorsAllowedOrigins`.
- **S3 image uploads:** Private S3 bucket is provisioned in `template.yaml` with public access blocked, but presigned upload/download API routes are deferred until AWS credentials/bucket are active.
- **Admin listing/user queries:** `UsersTable` has no role partition key, so `GET /api/v1/users` (admin-only, paginated) uses a bounded `scan(Limit=...)`. All normal user-facing paths use `GetItem` or `Query` on PK/GSI with zero scans.
- **AI Lead handoff (Phase 3):** Mount `app/api/v1/agent.py` only after explicit approval. Have Strands tools call `services.matching`, `services.food`, `services.flowers`, and `services.requests` using the authenticated `user` context — never raw DB tables.
