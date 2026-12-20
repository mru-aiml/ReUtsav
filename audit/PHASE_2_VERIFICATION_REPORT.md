# ReUtsav — Phase 2 Verification Report

**Date:** 2026-12-20  
**Repository state:** branch `main`, HEAD `664c420`, repairs applied but **uncommitted**  
**Companion:** `audit/PHASE_2_MERGE_REPAIR_REPORT.md`  
**Scope:** Backend, security, DynamoDB, Uvicorn, frontend, HTTP contract/runtime probes, and integration readiness after the merge repair. Phase 3 was not started.

---

## 1. Summary verdict

The corrupted merge has been repaired: the delivered application now starts in the documented run mode, serves the Phase 2 API rather than the legacy in-memory prototype, returns correct structured errors, keeps Phase 3 routes unmounted, and compiles/tests/builds on the frontend.

The required repair work is complete in the working tree. Full sign-off is still blocked by two pre-existing/environmental items that were **not** hidden or worked around:

1. Two legacy Phase 0/Phase 1 test modules still fail at collection because they import the deliberately removed in-memory prototype (`DB`, `demo1234`, `backend.app.security`) and the root `app.api` AI router. They were left untouched as required.
2. The DynamoDB concurrent-reservation test is unstable under `moto`; real DynamoDB Local/AWS verification is still required. Also, `sam` is not installed and no AWS environment is available, so template validation/deploy smoke tests could not be executed.

---

## 2. Environment used

```text
Python (system):        3.13.7
Python (backend venv):  3.13.7
Node/npm:               available at C:\Program Files\nodejs
Backend venv:           backend/.venv
```

`backend/requirements-dev.txt` was installed into `backend/.venv`. Relevant resolved versions:

```text
pytest            8.4.2
httpx             0.29.0
boto3             1.45.5
moto              5.2.7
argon2-cffi       25.1.0
pydantic-settings 2.16.4
```

`frontend/package.json` has no `typecheck` script, so TypeScript validation used `npx tsc --noEmit` directly.

---

## 3. Restoration/diff checks

| Command | Result |
|---|---|
| `git diff 759c60a -- backend/app/main.py` | **Empty** — exact clean Phase 2 restore |
| `git diff 9491380 -- frontend/src/services/api.ts frontend/src/context/AuthContext.tsx` | **Empty immediately after restore** — exact Phase 1 cookie/CSRF restore |
| `git status --short` after repair/test cleanup | Only intended modified files, new `pytest.ini`, two new reports, five pre-existing audit reports, and the pre-existing stray `.bat` filename; no `.local_data/` left behind |
| `git check-ignore -v frontend/dist` | Ignored by `.gitignore:21` — build output did not pollute the worktree |

No commits were created; no reset, force-push, or file deletion was performed.

---

## 4. Backend verification

### 4.1 Phase 2 and DynamoDB suites (root working directory)

```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_workflows_and_security.py backend/tests/test_dynamodb_integration.py -q
```

Final result:

```text
15 passed, 2 warnings in 51.00s
```

Covered by these two files:

- full workflow suite: auth, RBAC, CSRF, rate limiting, legacy hash migration, persistence across restart, FoodLoop safety, FlowerLoop contamination, deterministic matching, request lifecycle, impact, audit, notifications, AI-router exclusion
- DynamoDB integration suite: real `boto3` calls against `moto`, schema/GSI setup, transactions, condition expressions, version conflicts, pagination, readiness, production guardrails

Warnings observed (non-blocking):

```text
StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
DeprecationWarning: There is no current event loop (mangum.adapter)
```

### 4.2 Full root suite

```powershell
backend\.venv\Scripts\python.exe -m pytest -q
```

Result:

```text
2 errors, 0 tests
```

Both errors are collection-time `ImportError`s from legacy prototype tests:

```text
backend/tests/test_auth_security.py:12:
    from backend.app.main import DB, app
E   ImportError: cannot import name 'DB' from 'backend.app.main'

backend/tests/test_phase1_security.py:14:
    from backend.app.main import DB, app
E   ImportError: cannot import name 'DB' from 'backend.app.main'
```

`test_phase1_security.py` additionally imports `backend.app.security` and root `app.api`, which belong to the removed prototype architecture. These tests were **not** deleted, rewritten, skipped, or counted as passing.

### 4.3 Legacy modules run individually

```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_auth_security.py -q
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_phase1_security.py -q
```

Both produced the same collection error shown above. This is expected after restoring the persistent Phase 2 architecture, which intentionally removed the in-memory `DB`, `demo1234` seed, and legacy security module location.

---

## 5. Runtime and API contract probes

A non-mutating probe used a temp-directory JSON store and `TestClient`, and did not touch repository `.env` or application data.

### 5.1 Application identity and routes

Observed:

```text
module_version:        2.0.0
factory_version:       2.0.0
handler_type:          Mangum
module_openapi_paths:  36
factory_openapi_paths: 36
factory_operations:    50
agent routes:          none
```

The module-level `app` created by `create_app()` and the factory both report v2.0.0. No `/agent` path appears in either OpenAPI document, confirming Phase 3 remains unmounted.

**Route-count anomaly:** direct `len(app.routes)` returned `7` under FastAPI `0.168.3`, showing only docs, health, and an internal route. OpenAPI generation and live HTTP requests nevertheless expose all 36 `/api/v1` paths / 50 operations. Verification therefore used OpenAPI and HTTP behavior as authoritative; the `7` value was not interpreted as missing routers.

### 5.2 Health and error envelope

| Probe | Actual result |
|---|---|
| `GET /health` | `200` — `{"status":"healthy","application":"ReUtsav","version":"2.0.0","environment":"testing","storageBackend":"local_json"}` |
| `GET /health/ready` | `200` — ready with database status |
| `GET /api/v1/users/me` (unauthenticated) | `401`, `error.code = UNAUTHORIZED` |
| `POST /api/v1/auth/register` with `{}` | `422`, `error.code = VALIDATION_ERROR` |
| `POST /api/v1/auth/register` with valid payload | `201` |
| `GET /api/v1/weddings/does-not-exist` with valid Bearer token | `404`, `error.code = NOT_FOUND` |
| `OPTIONS /api/v1/auth/login` from `https://evil.example` | No `access-control-allow-origin` header |

This confirms that the `ApiError` shadowing bug is gone: domain errors now use the Phase 2 structured envelope and correct status codes.

---

## 6. Real Uvicorn startup

Started from `backend/` as documented:

```powershell
$env:APP_ENV='testing'
$env:STORAGE_BACKEND='local_json'
$env:LOCAL_STORAGE_PATH='C:\Users\Nilesh\AppData\Local\Temp\opencode\reutsav_uvicorn_store.json'
$env:COOKIE_SECURE='false'
$env:RATE_LIMIT_ENABLED='false'
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Server log confirmed:

```text
INFO:     Started server process [6584]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8765
```

Live probes:

```text
GET /health                 -> 200 {"status":"healthy",... "version":"2.0.0", ...}
GET /api/v1/users/me        -> 401 {"success":false,"error":{"code":"UNAUTHORIZED",...}}
```

The server process was stopped after probing; the final shell exit code `1` came from that forced stop, not from startup failure.

---

## 7. DynamoDB / moto reliability limitation

During repeated verification, `test_dynamodb_end_to_end_concurrent_reservation_no_overbooking` was **flaky under moto**:

- With `moto 5.2.7`, one run returned request statuses `[201, 409, 201, 409]`.
- With `moto 5.1.22`, one run returned `[409, 201, 201, 201]`.
- From the `backend/` directory, the isolated test passed (`1 passed`).
- `moto` was restored to `5.2.7`, after which the final combined Phase 2 run passed all 15 tests.

No repository test or production repository code was changed to mask this. The application uses `TransactWriteItems` with `version` and `quantityAvailable >= requested` conditions; the mock backend's thread/transaction behavior is not reliable enough for a clean concurrency sign-off. **Real DynamoDB Local or AWS verification is still required before declaring the no-overbooking guarantee production-verified.**

---

## 8. Frontend verification

### 8.1 TypeScript

```powershell
npx tsc --noEmit
```

Result: **exit 0**, no diagnostics.

Before repair this command exited 2 with syntax errors in `api.ts` and 13 semantic errors in `AuthContext.tsx`.

### 8.2 Frontend tests

```powershell
npx vitest run
```

Result:

```text
Test Files  2 passed (2)
Tests       11 passed (11)
Duration    18.82s
```

Files:

```text
src/services/__tests__/api.test.ts       6 tests
src/context/__tests__/authState.test.tsx 5 tests
```

Verified behaviors include:

- no auth token written to `sessionStorage`
- CSRF cookie read and echoed on mutating requests
- `credentials: 'include'` on requests
- structured `ApiError` for network and non-2xx responses
- session expiry triggers unauthorized handlers
- `/users/me` hydration and `hydrated` flag
- logout revokes the session and clears identity plus cached data
- account-switch/login resets actor-scoped data

### 8.3 Production build

```powershell
npm run build
```

Result:

```text
✓ 1587 modules transformed
dist/index.html                   0.60 kB
dist/assets/index-X9RgJW0l.css    18.82 kB
dist/assets/index-DUGCTbPM.js    230.44 kB
✓ built in 20.69s
```

---

## 9. Integration checks

| Check | Result |
|---|---|
| Backend import as `app.main` from `backend/` | Passed in real Uvicorn startup |
| `create_app()` import from repository root with `pytest.ini` `pythonpath = backend` | Passed; Phase 2 suites collect and run |
| `handler` type | `Mangum` |
| OpenAPI contract | 36 paths / 50 operations; no `/agent` |
| HTTP error contract | 401 / 422 / 404 observed correctly |
| CORS strictness | Disallowed origin received no ACAO header |
| Health liveness/readiness | Both 200 in temp-store probe |
| Frontend client/auth contract | 11/11 tests passed |
| Frontend production build | Passed |
| Live backend + real browser E2E | Not executed; frontend tests stub `fetch`, backend probes cover the HTTP side |

---

## 10. Deployment verification limitations

```powershell
where.exe sam
```

Result:

```text
INFO: Could not find files for the given pattern(s).
```

Therefore:

- `sam validate` was not run.
- No SAM build/deploy smoke test was run.
- No AWS account, credentials, or live DynamoDB endpoint was available.

Static verification was completed instead: `backend/template.yaml` uses `Handler: app.main.handler`, which now imports the clean Phase 2 app, and the IAM policy now includes `dynamodb:TransactWriteItems` required by registration and quantity reservation. No wildcard IAM actions were added.

---

## 11. Remaining issues and required follow-up before sign-off

| Priority | Item | Why it remains |
|---|---|---|
| P1 | Legacy `test_auth_security.py` / `test_phase1_security.py` collection errors | They target the intentionally removed in-memory prototype; constraint forbade deleting or rewriting them. They must be migrated to the Phase 2 `create_app()` + `Settings` + temp-store pattern or retired by explicit owner decision. |
| P1 | Concurrent reservation verification under moto is flaky | Final combined run passed, but repeated failures were observed. Re-run against DynamoDB Local or AWS before certifying no-overbooking. |
| P1 | SAM/AWS smoke test not performed | `sam` CLI and AWS environment unavailable. Validate template and deploy to a dev stack when available. |
| P2 | FastAPI `len(app.routes) == 7` anomaly | OpenAPI/HTTP behavior is correct; investigate only if route-introspection tooling is needed. |
| P2 | httpx/Mangum deprecation warnings | Non-blocking; can be addressed during dependency hygiene work. |

Phase 3 remains **not approved and not started**.

---

## 12. Final verification statement

The merge repair itself is verified: Phase 2 is runnable, the persistent backend is served, Phase 1 security controls remain intact, the frontend compiles/tests/builds, and the API error/CORS/health contracts behave as documented. The outstanding items above are verification/completion gaps that must be resolved by the owner before full Phase 2 sign-off; none were hidden by deleting tests, skipping tests, changing asserts, or modifying secrets.
