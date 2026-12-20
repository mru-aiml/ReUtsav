# ReUtsav — Phase 2 Merge Repair Report

**Date:** 2026-12-20  
**Repository state audited:** branch `main`, HEAD `664c420`  
**Clean Phase 2 baseline:** `759c60a` (`Add backend foundation: database layer, security, tests`)  
**Phase 1 cookie/CSRF frontend baseline:** `9491380` (`Complete Phase 1 security foundation`)  
**Status:** Repair applied in the working tree; **not committed**. Phase 3 remains blocked pending explicit approval.

---

## 1. Root cause

The original independent audit (`audit/PHASE_2_REVIEW_REPORT.md`) established that merge commit `4d60231` resolved conflicts by **concatenating** Phase 2 files with the older Phase 1 in-memory prototype instead of selecting one version. No conflict markers remained, so the corruption was silent.

The three critical files were affected:

| File | HEAD (`664c420`) condition | Effect |
|---|---|---|
| `backend/app/main.py` | 420 lines: clean `759c60a` factory followed by the entire legacy prototype | Import failures in documented run modes; module-level `app`/`handler` became legacy v1.0.0; `/api/v1/agent/parse-listing` mounted; legacy `ApiError` shadowed `app.core.errors.ApiError` so domain errors returned 500 |
| `frontend/src/services/api.ts` | Two `api()` implementations concatenated; duplicate `upper`; mismatched `try/catch`; sessionStorage token path | TypeScript compilation failed; browser auth path mixed token and cookie models |
| `frontend/src/context/AuthContext.tsx` | Two `AuthProvider` implementations concatenated; duplicate state/imports | TypeScript semantic failures; no single canonical hydration/logout/session-expiry flow |

The underlying Phase 2 implementation (database layer, services, routers, schema, matching, request lifecycle, audit, notifications) was **not** the problem and was deliberately left untouched.

---

## 2. Mandatory inspection performed before modification

No application file was changed until the following were completed:

- `git status` — confirmed clean application tree at HEAD apart from the five pre-existing untracked audit reports and one pre-existing stray `.bat` filename.
- `git branch --show-current` — `main`.
- `git log --oneline --decorate -20` — confirmed `664c420`, `4d60231`, `759c60a`, `9491380`, `0d2d1f5`, `15902ba`.
- `git cat-file -t 759c60a` — `commit`.
- `git show --stat --oneline 759c60a` and `git diff --stat 759c60a HEAD` — reviewed exact scope of the clean Phase 2 baseline and later merge.
- `git show 759c60a:backend/app/main.py`, `git show 9491380:frontend/src/services/api.ts`, `git show 9491380:frontend/src/context/AuthContext.tsx`, plus current file reads — compared baseline and corrupted versions line by line.
- Read all five existing audit reports:
  - `audit/PHASE_2_REVIEW_REPORT.md`
  - `audit/PHASE_2_REMAINING_ISSUES.md`
  - `audit/PHASE_2_SECURITY_REGRESSION.md`
  - `audit/PHASE_2_API_REVIEW.md`
  - `audit/PHASE_2_DATABASE_REVIEW.md`
- Inspected Phase 0 (`15902ba`) and Phase 1 (`9491380` / `0d2d1f5`) security implementations, the current `backend/app/core/security.py`, `app/api/deps.py`, routers, tests, `backend/template.yaml`, requirements files, and `frontend/package.json`.
- Searched for DynamoDB access patterns (`transact_write_items`, `transact_get`, `put_item`, `get_item`, `update_item`, `delete_item`, `query`, `BatchGetItem`) before changing IAM.

---

## 3. Files repaired

### 3.1 `backend/app/main.py`

**Action:** restored exactly from `759c60a`.

Verification:

```text
git diff 759c60a -- backend/app/main.py
```

Result: **empty diff**.

After repair, this file contains one canonical Phase 2 FastAPI application:

- `create_app(settings=None, *, boto_resource=None, boto_client=None) -> FastAPI`
- correct imports from the documented `backend/` working directory (`from app.api.deps ...`, `from app.api.v1 ...`, `from app.core.errors ...`)
- one `app = create_app()` module instance and `handler = Mangum(app)`
- all Phase 2 routers mounted under `/api/v1`: `auth`, `users`, `organizations`, `weddings`, `food`, `flowers`, `matching`, `requests`, `impact`, `notifications`, `audit`
- `/health` and `/health/ready`
- strict CORS allowlist with credentials, no wildcard origin
- request ID/security headers middleware
- centralized handlers for `ApiError`, `RequestValidationError`, `DatabaseUnavailableError`, and unhandled exceptions
- no Phase 3 `/api/v1/agent/*` router

The legacy in-memory `DB`, `demo1234`, root `/agent/parse-listing`, and the shadowing local `class ApiError` were removed as part of the restore.

### 3.2 `frontend/src/services/api.ts`

**Action:** restored from Phase 1 commit `9491380`, not from the Phase 2 commit.

Reason: the Phase 2 version of this file still used a `sessionStorage` bearer-token path. The Phase 1 version already implements the secure browser contract required by the current backend and by the existing frontend tests:

- single canonical `api<T>()`
- `credentials: 'include'`
- no `sessionStorage` token read or write
- readable double-submit CSRF cookie `ru_csrf` echoed as `X-CSRF-Token` on `POST`/`PUT`/`PATCH`/`DELETE`
- structured `ApiError(message, code, status)`
- `getCsrfToken()` and `onUnauthorized()` subscription API
- 401 handling that excludes `/auth/login` and `/auth/register`, so failed credential entry does not falsely expire the current session
- network errors surfaced as `NETWORK_ERROR` instead of being swallowed

Verification:

```text
git diff 9491380 -- frontend/src/services/api.ts frontend/src/context/AuthContext.tsx
```

Result: **empty diff** immediately after restore.

### 3.3 `frontend/src/context/AuthContext.tsx`

**Action:** restored from Phase 1 commit `9491380`.

After repair, this file contains one canonical `AuthProvider` with:

- cookie-backed hydration via `GET /users/me`
- explicit `hydrated` state so `Layout` can wait for the session check
- `onUnauthorized(() => { reset(); setUser(null); setHydrated(true) })`
- `login` calls `DataContext.reset()` before installing the new identity (account-switch protection)
- `logout` calls `/auth/logout` and clears identity and actor-scoped cached data locally even if the server rejects the request
- effect cleanup to avoid stale state updates after unmount

No token is read from sessionStorage.

### 3.4 `backend/template.yaml`

**Action:** added exactly one IAM action:

```yaml
- dynamodb:ConditionCheckItem
- dynamodb:TransactWriteItems
- dynamodb:DescribeTable
```

Excluded deliberately:

- `dynamodb:TransactGetItems` — code inspection found no `transact_get` call.
- wildcard actions or resources — none added; the existing least-privilege table/GSI scoping was left intact.

Access-pattern check confirmed the policy covers the calls actually made: `GetItem`, `PutItem`, `UpdateItem`, `DeleteItem`, `Query`, `BatchGetItem`, `ConditionCheckItem`, `DescribeTable`, and now `TransactWriteItems`.

### 3.5 `backend/requirements.txt`

**Action:** deduplicated conflicting/unpinned entries.

Removed:

```text
fastapi
uvicorn[standard]
mangum
pydantic
argon2-cffi>=23.1,<24.0
```

Kept the single coherent set:

```text
fastapi>=0.115.0,<1.0.0
uvicorn[standard]>=0.30.0,<1.0.0
mangum>=0.17.0,<1.0.0
pydantic>=2.7.0,<3.0.0
pydantic-settings>=2.3.0,<3.0.0
argon2-cffi>=23.1.0,<26.0.0
boto3>=1.35.0,<2.0.0
```

`backend/requirements-dev.txt` was left unchanged and installed into `backend/.venv`, providing `pytest 8.4.2`, `httpx 0.29.0`, `boto3 1.45.5`, `moto 5.2.7`, `argon2-cffi 25.1.0`, and `pydantic-settings 2.16.4`.

### 3.6 `pytest.ini` (new) and `backend/README.md`

Added root `pytest.ini`:

```ini
[pytest]
testpaths = backend/tests
pythonpath = backend
```

This makes the documented root command resolve `app` to `backend/app` instead of the legacy root `app/` package.

Updated `backend/README.md` test instructions to document both supported forms:

```bash
# repository root (recommended)
python -m pytest -q

# backend/
python -m pytest -q tests
```

Legacy tests were **not** deleted, skipped, or rewritten. Their failures are reported separately in `audit/PHASE_2_VERIFICATION_REPORT.md`.

---

## 4. Before / after architecture

| Concern | Before repair (HEAD `664c420`) | After repair |
|---|---|---|
| Backend entry point | Two apps concatenated; legacy prototype rebound `app` and `handler` | Single `create_app()`; module `app` and factory both v2.0.0 |
| Served app | In-memory v1.0.0 with `/agent/parse-listing` | Persistent Phase 2 v2.0.0 with no `/agent` routes |
| Error envelope | Local legacy `ApiError` shadowed domain error class → 500 | Centralized `app.core.errors.ApiError` handlers → correct 401/403/404/409/422/429/503 |
| Imports | `backend.app.security` / root `app` collision | `app.*` resolves from `backend/` in documented run modes |
| Health | Broken by import failure | `/health` and `/health/ready` 200; readiness returns 503 when DB unavailable |
| Frontend API | Two implementations, sessionStorage token, TS syntax errors | One cookie/CSRF client; no sessionStorage token; TS passes |
| Frontend auth state | Two providers, duplicate declarations | One provider with hydration, reset, logout, and 401 handling |
| IAM | Missing `TransactWriteItems` | Added; no wildcards; no unnecessary `TransactGetItems` |
| Test config | Root command collected 0 tests due to import/package confusion | Root `pytest.ini` fixes `app` path; legacy prototype tests still fail for architectural reasons |

---

## 5. Security controls preserved

The repair restored, rather than replaced, the Phase 1/Phase 2 control set:

- Argon2id password hashing and one-time legacy SHA-256 migration on successful login.
- Opaque, expiring, revocable, DB-backed sessions with hashed session tokens.
- HttpOnly `ru_session` cookie plus readable `ru_csrf` double-submit cookie and `X-CSRF-Token` header.
- Bearer-token support retained for API clients/tests, without putting tokens into browser storage.
- Centralized RBAC/ownership checks and audit logging.
- Strict CORS allowlist, wildcard rejection with credentials, and security response headers.
- DB-backed fixed-window rate limiting.
- HMAC-signed opaque pagination cursors.
- Redacting structured logging; no credential values logged.
- Production guardrails: `local_json` forbidden in production, weak cursor secret rejected, `COOKIE_SECURE` required, demo seed forbidden.

---

## 6. Constraints honored

- No commit, reset, force-push, or history rewrite was performed.
- No test file was deleted, renamed, disabled, or silently skipped.
- No `.env` file was overwritten; no secret value was read or modified.
- No Phase 3 code was started; `/api/v1/agent/*` remains intentionally unmounted.
- Database/repository code was not rewritten.
- Phase 2 functionality was not removed; only the duplicated legacy implementation was removed from the three corrupted files.
- The pre-existing stray untracked `.bat` filename and the five original audit reports were preserved.
- `.local_data/` created by test runs was removed after verification.
- `frontend/dist/` generated by `npm run build` is gitignored.

---

## 7. Worktree state at delivery

Modified:

```text
backend/README.md
backend/app/main.py
backend/requirements.txt
backend/template.yaml
frontend/src/context/AuthContext.tsx
frontend/src/services/api.ts
```

Untracked / newly delivered:

```text
pytest.ini
audit/PHASE_2_MERGE_REPAIR_REPORT.md
audit/PHASE_2_VERIFICATION_REPORT.md
audit/PHASE_2_API_REVIEW.md
audit/PHASE_2_DATABASE_REVIEW.md
audit/PHASE_2_REMAINING_ISSUES.md
audit/PHASE_2_REVIEW_REPORT.md
audit/PHASE_2_SECURITY_REGRESSION.md
"tatusd\357\200\272DownloadsReUtsav.venvScriptsactivate.bat"   # pre-existing stray file, preserved
```

All changes remain uncommitted. See `audit/PHASE_2_VERIFICATION_REPORT.md` for exact commands and actual results.
