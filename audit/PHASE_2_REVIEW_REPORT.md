# ReUtsav — Phase 2 Independent Review Report

**Date:** 2026-12-20
**Auditor role:** Senior Backend Engineer / DB Architect / API Architect / QA (independent review)
**Repository state audited:** branch `main`, HEAD `664c420` ("Merge pull request #1 from mru-aiml/backend-phase-2")
**Method:** Read-only audit. Static inspection of all backend source, SAM template, scripts, tests, and frontend contract files; live execution of the existing test suites, TypeScript compiler, frontend test runner, and a non-mutating runtime probe (temp-dir storage only). **No application file was modified, deleted, or refactored.** This report, and the four companion reports, are new files only.

Companion reports:
- `audit/PHASE_2_DATABASE_REVIEW.md`
- `audit/PHASE_2_API_REVIEW.md`
- `audit/PHASE_2_SECURITY_REGRESSION.md`
- `audit/PHASE_2_REMAINING_ISSUES.md`

---

## 1. Verdict

**Phase 2 is NOT complete and NOT currently runnable as delivered.**

The Phase 2 codebase itself (database layer, services, routers, security primitives, matching engine, request lifecycle) is genuinely well-engineered and, in the author's original commit `759c60a`, was clean. However, the merge commit `4d60231` ("Merge main into backend-phase-2", later merged as PR #1 in `664c420`) resolved conflicts by **concatenating** the Phase 2 files with the older Phase 1 prototype files instead of choosing one version. The result at HEAD is a corrupted hybrid in three critical files:

| File | Clean Phase 2 version (`759c60a`) | HEAD (corrupted) | Corruption |
|---|---:|---:|---|
| `backend/app/main.py` | 131 lines | 420 lines | New `create_app()` factory + entire old Phase 1 in-memory prototype concatenated |
| `frontend/src/services/api.ts` | 26 lines | 76 lines | Two `api()` implementations concatenated; duplicate `const upper`; unmatched `try/catch` |
| `frontend/src/context/AuthContext.tsx` | 12 lines | 50 lines | Two `AuthProvider` implementations concatenated; duplicate declarations; missing imports |

No git conflict markers (`<<<<<<<`) remain — this was a **silent** bad merge.

### 1.1 Consequences (all empirically verified, not inferred)

1. **The backend cannot start in any documented run mode.**
   - From `backend/` (README: `uvicorn app.main:app`): import fails at `backend/app/main.py:165` — `from backend.app.security import ...` — because `backend` is not an importable package from inside `backend/`. Verified: `ModuleNotFoundError: No module named 'backend'`.
   - From the repo root: import fails at `backend/app/main.py:29` — `from app.api.deps import build_services` — because `app` resolves to the legacy root `app/` package (its `app/api.py` module is not a package). Verified: `ModuleNotFoundError: No module named 'app.api.deps'; 'app.api' is not a package`.
   - AWS SAM (`backend/template.yaml:46`, `Handler: app.main.handler`, `CodeUri: .`): the Lambda bundle contains no `backend/` package, so the same line-165 import fails at Lambda init. **Deployment is broken at two levels** (see also the missing IAM action in §4).

2. **The module-level `app` / `handler` that a server would serve is the OLD Phase 1 prototype, not Phase 2.** `backend/app/main.py:162` creates the new app (`app = create_app()`), but line 461 rebinds `app = FastAPI(title="ReUtsav API", version="1.0.0")` (the in-memory prototype) and line 495 wraps it: `handler = Mangum(app)`. Runtime probe confirmed: module `app` = **version 1.0.0, 32 routes** (in-memory `DB` dict, seeded demo users, placeholder `/api/v1/agent/parse-listing` route mounted, 6-char minimum password) while `create_app()` produces **version 2.0.0** with 0 agent routes. If this were deployed, Phase 2 would be silently replaced by the Phase 1 prototype — contradicting the Phase 2 report claims ("persistent backend", "agent routes not mounted").

3. **Every domain error becomes HTTP 500.** The legacy half defines `class ApiError(Exception)` at `backend/app/main.py:182`, which **shadows** the imported `app.core.errors.ApiError` (line 32) in the module globals. `create_app()`'s `@app.exception_handler(ApiError)` (line 109) therefore registers the handler under the wrong class for every call made after module import. Runtime probe confirmed the registered key is `<class 'app.main.ApiError'>`. Result: all `UnauthorizedError`/`ForbiddenError`/`NotFoundError`/`ConflictError`/`ValidationApiError`/`RateLimitError`/`DatabaseUnavailableError` subclasses fall through to the generic `Exception` handler and return **500 INTERNAL_ERROR** instead of 401/403/404/409/422/429/503. Verified: unauthenticated `GET /api/v1/users/me` → 500; cross-user wedding GET → 500; missing wedding → 500. (Requests are still rejected — fail-closed, no auth bypass — but the entire error contract and the frontend's error handling are broken, and full stack traces are logged server-side on every 401.)
   - Native FastAPI errors still work: request-body validation (422 `RequestValidationError`), unmatched routes (404), and success paths.

4. **The test suite cannot run as documented; the claimed "15/15 passed" is not reproducible.**
   - `python -m pytest backend/tests -q` from the repo root (the command in the test-file docstrings): **4/4 test files error during collection, 0 tests run.** Verified live.
   - `backend/.pytest_cache/v/cache/lastfailed` (written 18:21, after the last `main.py` edit at 18:17:50) and the root `.pytest_cache` lastfailed (18:29) both record **all four backend test files as failed with zero collected node IDs**. The teammate's own final test runs failed.
   - The only configuration in which any Phase 2 test executes (single file from repo root, global Python, `backend/` injected via the test's own `sys.path.insert`) yields **4 passed / 3 failed** — the 3 failures are all error-path assertions broken by consequence 3.
   - `backend/tests/test_phase1_security.py` has an **unsatisfiable import graph** in any configuration: it needs `app` to resolve to `backend/app` (for `backend.app.main`'s imports) and to the root `app/` (for `from app.api import router`) simultaneously. The Phase 1 regression suite (19 tests) is dead code at HEAD.

5. **The frontend does not compile.** `npx tsc --noEmit` exits 2 with syntax errors in `src/services/api.ts` (lines 71, 84). Direct per-file check shows `src/context/AuthContext.tsx` carries 13 additional semantic errors (redeclarations of `user`/`setUser`/`refresh`/`logout`, missing `getToken`/`setToken` imports, type mismatches). `npx vitest run` → 2 test files failed, 0 tests executed. The API-contract report's claim "`tsc --noEmit` passes with exit code 0" is false at HEAD.

6. **No installed environment can run the full suite.**
   | Environment | Has | Missing |
   |---|---|---|
   | Global Python 3.13.7 | pytest 8.3.4, fastapi 0.116.1, starlette 0.47.3, mangum, argon2-cffi 23.1.0, pydantic-settings 2.7.1, httpx | **boto3, moto** |
   | Repo `.venv` | pytest 8.4.2, fastapi 0.168.3, boto3, httpx, strands-agents | **mangum, argon2-cffi, pydantic-settings, moto** |
   | `backend/.venv` | fastapi, mangum, pydantic, starlette 1.11.1 | **pytest, httpx, boto3, moto, argon2-cffi, pydantic-settings** |
   `backend/requirements-dev.txt` (which lists moto/boto3/pytest/httpx) is not installed in any of them. `backend/.venv` cannot even import the app (no `argon2`, no `pydantic_settings`).

---

## 2. What is genuinely implemented (verified by code inspection; parts by execution)

The underlying Phase 2 modules — which were clean at `759c60a` and are untouched by the corruption — are real and substantial:

- **Persistent database layer**: 11-table DynamoDB schema (`backend/app/database/schema.py`) matching `backend/template.yaml` and the teammate's database report; boto3 repositories with zero scans on user-facing paths (`repositories/dynamodb.py`); `TransactWriteItems` for email-uniqueness registration and atomic quantity reservation with `version` + `quantityAvailable >= requested` conditions; optimistic locking (`version`) on every mutable entity; TTL on Sessions/RateLimits/UniqueKeys; an atomic write-and-replace JSON store for dev/test (`local_store.py`, `repositories/local_json.py`) with the same transactional semantics; strict production guardrails in `core/config.py` (local_json forbidden in production, weak cursor secret rejected, `COOKIE_SECURE` required, demo seed forbidden).
- **Persistence across restart**: verified by execution — `test_persistence_across_application_restart` (two app instances over one store file) **passes** in the one runnable configuration.
- **Full API surface**: 36 paths / 50 operations under `/api/v1` (verified by inspection; matches the contract report's count) covering auth (+logout-all), users, organizations, weddings, FoodLoop (with human safety review + withdrawal), FlowerLoop (contamination tracking + withdrawal), deterministic matching, recovery-request lifecycle (schedule/confirm/complete), impact, notifications, admin audit browsing. All endpoints in `api.md` are implemented; extras (organizations, DELETE withdrawals, schedule-pickup, notifications, audit) are additive.
- **Food safety workflow**: listings always created `PENDING_REVIEW`; `SERVED`/`EXPOSED` or missing storage details blocked from `ELIGIBLE` (`409 SAFETY_RULE_BLOCKED`); safety-critical edits reset eligibility; partner feeds restricted to `ELIGIBLE` (`backend/app/services/food_service.py`).
- **Matching engine**: queries real `Organizations` records via GSI only (`matching_service.py:76,169`); hard filters (verification, city/service-area, pickup deadline, category/flower type, condition, contamination compatibility, min/max capacity, recovery mode) run before the deterministic weighted scoring from `agent.md`; returns `matches` + structured `incompatible` reasons + disclaimer. No fabricated partners. The flower contamination-routing test (`test_flowerloop_contamination_matching_never_routes_incompatible`) **passes** — contaminated flowers are never routed to a recycler that cannot process them.
- **Request lifecycle**: explicit transition matrix with actor sides (`models/enums.py:52-81`); atomic reserve-at-create / release-on-reject-cancel / dual-confirmation completion; active-request lock per (listing, recipient); optional idempotency keys; version-conflict protection on every transition.
- **Impact**: counts `COMPLETED` requests only; donations vs. sales separated; money in minor units (`impact_service.py`).
- **Audit + notifications**: audit events for auth, verification, safety review, listing and request lifecycle events, admin-only browse endpoints; best-effort persistent notifications kept out of core transactions.
- **Security primitives** (detailed in the security regression report): Argon2id hashing with legacy SHA-256 one-time migration, opaque DB-backed sessions with hashed tokens, expiry/revocation/logout-all, HttpOnly cookie + double-submit CSRF, centralized RBAC/ownership, CORS allowlist with wildcard rejection, DB-backed fixed-window rate limiting, HMAC-signed opaque cursors, redacting structured logging, security headers.

---

## 3. Test results (actual, this audit)

| Command (working dir) | Result |
|---|---|
| `python -m pytest backend/tests -q` (repo root, global Python — the documented command) | **4 collection errors, 0 tests run** (main.py import failure ×3 files; `No module named 'boto3'` ×1) |
| `backend/.venv` `python -m pytest -q tests` (backend dir, README-implied) | `No module named pytest` |
| `python -m pytest backend/tests/test_workflows_and_security.py -q` (repo root, global Python — only config that imports) | **4 passed, 3 failed** in ~8–12s |
| `npx tsc --noEmit` (frontend) | **Exit 2** — 2 syntax errors in `src/services/api.ts` |
| Direct TS check of `src/context/AuthContext.tsx` | 13 semantic errors (redeclarations, missing imports) |
| `npx vitest run` (frontend) | **2 test files failed, 0 tests run** |
| Runtime probe (`create_app` + TestClient, temp store) | register 201 ✓; health/ready/openapi 200 ✓; **all domain error paths → 500** ✗; module `app` = legacy v1.0.0 (32 routes) ✗ |

Passing (runnable config): `test_ai_router_not_mounted_in_phase_2`, `test_cors_allowlist_strict`, `test_persistence_across_application_restart`, `test_flowerloop_contamination_matching_never_routes_incompatible`.
Failing (runnable config): `test_phase_1_security_argon2_opaque_tokens_csrf_and_legacy_migration`, `test_expired_session_and_logout_all_and_rate_limiting`, `test_foodloop_safety_matching_lifecycle_impact_audit_notifications` — all fail on error-status assertions (expect 401/403/409/422, receive 500) due to the `ApiError` shadowing bug.

**Mocked vs. real database:** `test_dynamodb_integration.py` (8 tests) genuinely exercises the real boto3/DynamoDB code path via `moto` `mock_aws` (no mocks of the repository layer) — but it **cannot run in any installed environment** (no boto3/moto anywhere) and would additionally fail on its 409/422 assertions because of the shadowing bug. `test_workflows_and_security.py` uses the real `local_json` persistent store (temp files) — genuine persistence, not mocks. `test_auth_security.py` (6 tests) and `test_phase1_security.py` (19 tests) target the **legacy in-memory prototype app**, not Phase 2; neither can currently be imported.

Test inventory: 40 backend tests total (6 + 19 + 7 + 8). As documented: **0 run**. Best accidental configuration: **4 run-passing, 3 failing, 33 unrunnable**. The teammate report's "15/15 passed" (7 workflow + 8 DynamoDB) is not reproducible at HEAD; the 8 DynamoDB tests could not have passed with the current `main.py` even if moto were installed.

---

## 4. Deployment readiness (SAM)

`backend/template.yaml` is otherwise solid (11 tables matching `schema.py`, TTL specs, SSE, private S3 with public-access block, 14-day log retention, least-privilege-looking IAM). Two blockers:

1. `Handler: app.main.handler` imports the corrupted module → Lambda init failure (missing `backend` package in bundle); even if fixed, `handler = Mangum(app)` at `main.py:495` wraps the **legacy in-memory app**.
2. The IAM policy (`template.yaml:58-95`) grants `dynamodb:GetItem/PutItem/UpdateItem/DeleteItem/Query/BatchGetItem/ConditionCheckItem/DescribeTable` but **omits `dynamodb:TransactWriteItems`**, which the registration and reservation flows require. On real AWS, register/request-creation would fail with `AccessDeniedException`. (Cannot be verified without an AWS environment; identified by policy-vs-code comparison.)

---

## 5. Phase 2 completion estimate

| Area | Estimate | Basis |
|---|---:|---|
| Database schema & repositories (code) | 85% | Complete, coherent, matches docs; DynamoDB path never executed anywhere; IAM gap |
| Persistence & restart safety | 80% | local_json restart test passes; DynamoDB persistence unverified |
| API surface & contract alignment | 85% | All api.md endpoints + sensible extras; idempotency replay partial |
| API **runtime** correctness | 15% | Cannot start as documented; all domain errors → 500; served app is the legacy prototype |
| Matching engine | 85% | DB-backed, filters+scoring verified by code; contamination test passes; food-lifecycle test blocked by the 500 bug |
| Security controls (code) | 80% | Strong primitives; minor regressions (idle timeout, dummy-hash, flower role filter) — see security report |
| Security controls (runtime) | 60% | Fail-closed (no bypass) but wrong status codes; legacy-app deployment risk would regress Phase 1 |
| Testing & verifiability | 10% | 0/40 runnable as documented; 4/40 pass accidentally; claims not reproducible |
| Frontend integration | 25% | Alignment code present and correct in intent; build broken by merge |
| Deployment (AWS) | 10% | Template good; handler + IAM broken; zero AWS verification |

**Overall Phase 2 completion: ≈ 50–55%.**
The engineering content is largely there and of good quality; the *delivered artifact* is broken by the merge and is unverifiable end-to-end. Repairing the three corrupted files (essentially: restore `backend/app/main.py` to its clean `759c60a` form, delete the legacy half; restore the two frontend files) plus fixing the environments would likely lift this to ~85% quickly, because the underlying modules are sound.

---

## 6. Critical path to a verifiable Phase 2 (recommended order)

1. **Fix `backend/app/main.py`** — remove lines 163–495 (the entire legacy half) so the file ends with `app = create_app()` / `handler = Mangum(app)` exactly as in `759c60a`. This single fix resolves: startup, served-app identity, agent-route exclusion, and the `ApiError` shadowing/500 bug.
2. **Fix the frontend files** — restore `frontend/src/services/api.ts` and `frontend/src/context/AuthContext.tsx` to single coherent versions (the Phase 1-style cookie/CSRF version from `0d2d1f5` is the more complete one; reconcile with Phase 2 needs). Verify `tsc --noEmit` and `vitest run`.
3. **Create one working environment** — install `backend/requirements-dev.txt` into `backend/.venv` (adds pytest, httpx, moto, boto3, argon2-cffi, pydantic-settings); pin fastapi/starlette versions consistently.
4. **Add test-runner configuration** — a `backend/pytest.ini` (or `pyproject.toml`) with `pythonpath`/rootdir handling, or a `conftest.py`, so `pytest` works from a documented directory; resolve the `app/` vs `backend/app/` package collision (e.g., run only from `backend/`, or rename).
5. **Retire or repair the legacy test files** — `test_phase1_security.py`'s imports are unsatisfiable; `test_auth_security.py` tests the legacy app. Port their coverage to the Phase 2 `create_app` or delete them deliberately.
6. **Re-run the full suite** and require green before claiming completion; then fix the SAM IAM policy (`dynamodb:TransactWriteItems`) and validate a real deploy.
7. Address the P1/P2 items in `audit/PHASE_2_REMAINING_ISSUES.md`.

---

## 7. Phase 3 gate

**Do not start Phase 3 (AI integration).** The Phase 2 deliverable does not run, does not pass its own tests, and the frontend does not build. Phase 3 would integrate against a backend that cannot be started and an error contract that returns 500 for every domain failure. Explicit approval should be withheld until items 1–6 above are complete and a green full-suite run is attached.
