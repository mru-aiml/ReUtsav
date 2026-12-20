# ReUtsav — Phase 2 Remaining Issues & Remediation Plan

**Date:** 2026-12-20 · **HEAD:** `664c420` · Read-only audit (no application files modified)
**Companion:** `audit/PHASE_2_REVIEW_REPORT.md` (evidence), `audit/PHASE_2_DATABASE_REVIEW.md`, `audit/PHASE_2_API_REVIEW.md`, `audit/PHASE_2_SECURITY_REGRESSION.md`

Priority legend: **P0** = blocks any Phase 2 sign-off / Phase 3 start · **P1** = should fix before demo/deploy · **P2** = hygiene/tech-debt.

---

## P0 — Blockers (fix in this order)

### P0-1 · Repair `backend/app/main.py` (corrupted merge)
- **Evidence:** file is 420 lines at HEAD vs 131 clean lines at `759c60a`; lines 163–495 are the concatenated Phase 1 prototype. Causes: (a) unimportable in every documented run mode (`main.py:165` `from backend.app.security import …`; `main.py:29` shadowed by root `app/`), (b) module `app`/`handler` = legacy in-memory v1.0.0 app with `/agent/parse-listing` mounted (`main.py:461,495`), (c) legacy `class ApiError` at `main.py:182` shadows `app.core.errors.ApiError` → every `create_app()` registers error handlers under the wrong class → **all domain errors return 500** (probe-verified: handler key `app.main.ApiError`; 401/403/404 paths → 500).
- **Fix:** restore the file to its `759c60a` content (ends with `app = create_app()` + `handler = Mangum(app)`); delete the legacy half entirely. `git show 759c60a:backend/app/main.py` is the reference.
- **Verify:** `cd backend; uvicorn app.main:app` starts; `/health` reports version 2.0.0 + `storageBackend`; OpenAPI has 36 paths and **no** `/agent` route; unauthenticated `GET /api/v1/users/me` returns **401** JSON (not 500); cross-user access returns 403.

### P0-2 · Repair `frontend/src/services/api.ts` and `frontend/src/context/AuthContext.tsx` (corrupted merge)
- **Evidence:** `npx tsc --noEmit` → exit 2 (syntax errors `api.ts:71,84`); AuthContext has 13 semantic errors (duplicate `user/setUser/refresh/logout`, missing `getToken/setToken` imports); `npx vitest run` → 2 files failed, 0 tests.
- **Fix:** restore single coherent versions. Recommended: keep the Phase 1 cookie/CSRF client (structured `ApiError`, `onUnauthorized`, `getCsrfToken`, `credentials:'include'`) as the base, since it matches the Phase 2 backend's cookie+CSRF design; drop the sessionStorage-token duplication.
- **Verify:** `npx tsc --noEmit` exit 0; `npx vitest run` green; login→dashboard E2E against the repaired backend.

### P0-3 · Establish one working test environment
- **Evidence:** `backend/.venv` lacks pytest/httpx/boto3/moto/argon2-cffi/pydantic-settings (cannot run app *or* tests); root `.venv` lacks mangum/argon2-cffi/pydantic-settings/moto; global Python lacks boto3/moto. `backend/requirements-dev.txt` installed nowhere.
- **Fix:** `backend/.venv`: `pip install -r requirements-dev.txt`; pin fastapi/starlette consistently across environments; document the exact command matrix in `backend/README.md`.
- **Verify:** `pytest -q` from `backend/` collects all test files without import errors.

### P0-4 · Add pytest configuration / resolve the `app` vs `backend/app` package collision
- **Evidence:** no `pytest.ini`/`pyproject.toml`/`conftest.py` anywhere; `python -m pytest backend/tests` from root fails (`app.api.deps` resolves to legacy root `app/api.py`; `sys.modules['app']` cross-contamination between test files); test docstrings say "run from the repository root" but that mode is broken.
- **Fix:** add `backend/pytest.ini` with `testpaths = tests` and run pytest **from `backend/`** (where `app` = `backend/app` unambiguously), or add a root `conftest.py` that manipulates `sys.path` deterministically. Prefer the former; the root `app/` (Phase 3 AI code) should not shadow backend imports.
- **Verify:** documented command runs the full suite from a clean shell.

### P0-5 · Retire or repair the legacy test files
- **Evidence:** `backend/tests/test_phase1_security.py:26` (`from app.api import router`) is unsatisfiable together with its `backend.app.main` imports in **any** configuration — 19 Phase 1 regression tests are dead. `test_auth_security.py` (6 tests) exercises the legacy in-memory app that should be deleted by P0-1.
- **Fix:** port the still-relevant assertions (CSRF cookie flags, expiry/revocation, RBAC, CORS, rate limits, legacy-hash migration) onto the Phase 2 `create_app` fixture (mostly already duplicated in `test_workflows_and_security.py`); delete `test_auth_security.py` and the dead import in `test_phase1_security.py`, or delete the file after confirming coverage parity.
- **Verify:** every remaining test file imports and runs; coverage of Phase 1 controls is preserved (see security report §6).

### P0-6 · Re-run the full suite and require green before sign-off
- **Evidence:** documented run = 4 collection errors; best accidental config = 4 pass / 3 fail; teammate's "15/15" unreproducible; pytest caches at HEAD record all-failed runs (18:21/18:29, after the 18:17 `main.py` edit).
- **Verify:** full-suite output attached to the Phase 2 sign-off; the 3 currently failing workflow tests must pass (they assert 401/403/409/422 — they will pass once P0-1 restores the correct `ApiError` handler).

### P0-7 · Fix SAM deployment blockers
- **Evidence:** (a) `backend/template.yaml:46` `Handler: app.main.handler` imports the corrupted module (Lambda init failure; `backend` package absent from `CodeUri: .` bundle); (b) IAM policy `template.yaml:58-95` omits **`dynamodb:TransactWriteItems`**, required by registration (`_DynamoTx.register_user_with_email_lock`) and reservations (`create_request_and_reserve_listing`) — real-AWS `AccessDeniedException`.
- **Fix:** after P0-1, handler resolves to the Phase 2 app; add `dynamodb:TransactWriteItems` (and only if used, `dynamodb:TransactGetItems` — not currently used) to the policy; keep least privilege otherwise.
- **Verify:** `sam validate` + `sam deploy` to a dev stack; smoke-test register→login→wedding→listing→review→request→complete against real DynamoDB; confirm no `AccessDenied` in CloudWatch.

---

## P1 — Should fix before demo/deploy

### P1-1 · Idempotency replay returns 409 instead of the original response
`backend/app/database/repositories/dynamodb.py:811-812`, `repositories/local_json.py:505-506`, surfaced as `409 DUPLICATE` in `request_service.create`. `api.md` §11 expects idempotent create. Fix: on idempotency-key conflict, load the referenced request (`UniqueKeys.refId`) and return it with the original 201 payload (or 409 with a distinguishable code like `IDEMPOTENCY_REPLAY` if replay is intentionally disallowed — then document it). Also consider keying completion actions.

### P1-2 · Withdrawn/cancelled (and fully reserved) food stays in partner browse feeds
`backend/app/services/food_service.py:155-159` queries `safetyStatus=ELIGIBLE` without a `listingStatus` filter; withdrawal keeps `safetyStatus=ELIGIBLE`. Fix: default partner/public feed query to filter `listingStatus in (AVAILABLE, PARTIALLY_RESERVED)` in-memory post-query, or maintain a composite feed sort key. Apply the same review to `flower_service.list` defaults (its merged view already includes non-AVAILABLE statuses by design — confirm intent).

### P1-3 · Matching `distanceKm` integrity
`auth_service.py:81` / `user_service.py:226` default `distanceKm=5.0`; `matching_service.py:144,265` prints it as fact ("…(5.0 km) away"). Conflicts with the "never invent distance" policy for Phase 3 explanations. Fix: rename to `distanceEstimateKm` + add `distanceSource: "self_reported"|"default"`, or omit from reason strings when defaulted.

### P1-4 · Restore Phase 1 session idle-timeout and login timing equalization
Dropped in Phase 2: no idle enforcement in `auth_service.resolve_session` (only absolute expiry); no dummy Argon2 verify for unknown emails (`auth_service.py:136-138`). Fix: enforce `lastActivityAt` idle window (config-driven, default 30 min) and run a dummy verification on the unknown-user branch.

### P1-5 · Audit-write failure semantics
`services/audit.py:47` lets audit failures 500 an already-committed operation (inconsistent with best-effort notifications). Decide: keep audit strict (then document + surface a distinct error code) or make it best-effort with a loud log/metric. Same decision for `update_request_with_listing` post-reads.

### P1-6 · Rate-limit proxy trust
`api/deps.py:80-84` takes the first `X-Forwarded-For` entry. Behind API Gateway HTTP API this is acceptable; if the app is ever run directly (or behind another proxy), spoofed XFF rotates buckets. Fix: trust XFF only when a `TRUST_PROXY_HEADERS` flag is set; otherwise use `request.client.host`.

### P1-7 · Matching org query caps & unverified-org leakage
`matching_service.py:76,169`: `list_by_type(..., limit=100)` unpaged (silent truncation; PENDING orgs can crowd the window since `PENDING#` sorts before `VERIFIED#`). Better: query with `verification_status="VERIFIED"` + city filter (the GSI supports it) and paginate; keep `incompatible` to actionable (verified) partners only, or drop names for unverified ones.

### P1-8 · Seed the local dev store or fix the README flow
`backend/.local_data/reutsav_store.json` is an empty skeleton; README tells users to run `seed_dev.py` first (which would also currently fail under the broken environment). After P0-3/P0-4, run the seed and verify the four documented demo accounts can log in.

---

## P2 — Hygiene / tech debt

| # | Issue | Location | Fix |
|---|---|---|---|
| P2-1 | `requirements.txt` duplicate & conflicting pins (`argon2-cffi <26` vs `<24`; fastapi/uvicorn/mangum/pydantic listed twice) | `backend/requirements.txt:1-12` | Deduplicate; single consistent constraint set |
| P2-2 | Admin default list views lose pagination (`nextToken=None` after GSI merge) | `food_service.py:146-154`, `flower_service.list`, `request_service.list:208-214` | Emit a merged cursor or document the truncation |
| P2-3 | `_is_conditional_failure` maps any `TransactionCanceledException` to conflict errors | `dynamodb.py:41-43` | Inspect `CancellationReasons`; only map `ConditionalCheckFailed` |
| P2-4 | Live Groq API key in plaintext root `.env` (untracked/gitignored — not committed) | `.env` | Rotate if exposure is in doubt; keep out of shell history; consider a dev-only placeholder until Phase 3 |
| P2-5 | Stray untracked junk: `tatusd\357\200\272Downloads...bat`, `.pip-temp/` | repo root | Delete |
| P2-6 | Root `README.md` still documents the in-memory Phase 1 backend ("data resets when the server restarts", `demo1234` accounts) | `README.md` | Update after P0 fixes to describe the persistent Phase 2 backend + seeding |
| P2-7 | `database.md` not updated for `Organizations`/`Sessions`/`RateLimits`/`Notifications`/`UniqueKeys` tables and audit attribute naming (`actorId` vs `actorUserId`, `metadata` vs before/afterSummary) | `database.md`, `services/audit.py` | Sync docs with implemented schema (or vice versa) before Phase 3 |
| P2-8 | Legacy enums `AFFORDABLE_SALE`/`PENDING`/`REQUESTED` widen the contract | `models/enums.py`, `flower_service.list:134` | Freeze canonical enums; keep aliases only with normalization + docs |
| P2-9 | Flower browse lacks the Phase 1 NGO restriction | `flower_service.py:100-170` | Confirm product intent (PRD is silent); document or restore |
| P2-10 | No HSTS header | `main.py:74-76` | Add at API Gateway/CloudFront for production |
| P2-11 | Two parallel stacks coexist (root `app/` AI code + `backend/app/security.py` legacy module) | repo layout | After P0-1, `backend/app/security.py` becomes dead — delete it and its tests' references in one deliberate cleanup PR |

---

## Verification checklist for Phase 2 sign-off (all must be true)

- [ ] `backend/app/main.py` is the clean 131-line Phase 2 file; `uvicorn app.main:app` starts from `backend/`
- [ ] Served app: version 2.0.0, 36 paths, **no** `/agent` routes, persistent storage backend reported on `/health`
- [ ] Error contract: 401/403/404/409/422/429/503 returned as designed (probe + tests)
- [ ] Frontend: `tsc --noEmit` exit 0; `vitest run` green; E2E food + flower journeys against the live backend
- [ ] Full pytest suite green from the documented command, including the 8 moto DynamoDB tests (installing moto/boto3) — these genuinely exercise `TransactWriteItems`, conditional writes, TTL attributes, signed cursors, and the 4-thread no-overbooking race
- [ ] Persistence: restart the server, confirm users/listings/requests survive (local_json) and are visible again (sessions included)
- [ ] SAM: `sam validate` clean; IAM includes `dynamodb:TransactWriteItems`; dev deploy smoke-tested end-to-end (or explicitly deferred with a written risk acceptance)
- [ ] Legacy files removed deliberately (legacy `main.py` half, `backend/app/security.py`, dead test files) with coverage parity confirmed
- [ ] P1 items triaged (fixed or explicitly deferred with rationale)

## Phase 3 gate

**Not approved.** Phase 3 (AI integration) must wait until every P0 item is closed, the full suite is green, and a fresh verification report supersedes this one. The AI layer would otherwise integrate against a backend that cannot start, returns 500 for every domain error, and serves the wrong application object.
