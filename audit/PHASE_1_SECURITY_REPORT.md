# ReUtsav — Phase 1 Security Foundation Report

**Date:** 2026-12-19  
**Phase:** 1 (Security Foundation)  
**Base:** Phase 0 commit `15902ba` (preserved; no history rewrites or destructive Git commands)  
**Secrets policy:** No API keys, tokens, passwords or secret values are reproduced in this report. Scan results are identifiers only.

> Passing unit tests demonstrate that the implemented controls behave as designed in the test harness. They **do not** establish production security. Phase 1 remains a demo-grade, in-memory implementation.

---

## 1. Summary

Phase 1 replaced unsalted SHA-256 passwords with Argon2id, added expiring/revocable server-side sessions with HttpOnly cookie authentication and CSRF protection, centralised authentication/authorization, strict CORS, rate limiting, consistent error envelopes, input bounds, safe frontend auth state handling, and environment/secret hygiene. All Phase 0 fixes and existing workflows remain intact.

---

## 2. Security changes implemented

### 2.1 Password security

- `argon2-cffi` added to `backend/requirements.txt` (`>=23.1,<24.0`); Argon2id hashes produced by `backend/app/security.py::hash_password`.
- `verify_password()` verifies Argon2id safely, reports whether a rehash is needed, and returns invalid rather than raising on malformed hashes.
- Legacy unsalted SHA-256 hashes are accepted **once** on successful login and transparently upgraded to Argon2id (`needs_upgrade` path). Failed legacy logins cannot trigger the upgrade.
- Unknown-email logins run a dummy Argon2 verification to reduce user-enumeration timing differences.
- Password fields are bounded (6–256 chars) and `pw` is stripped from every user response via `pub()`.
- No password is logged or included in a URL, error message, or frontend source. The demo password hint was removed from `frontend/src/pages/Auth.tsx`.

### 2.2 Session security

- Opaque `secrets.token_urlsafe(32)` tokens; raw user IDs are never credentials (Phase 0 behaviour retained).
- Server-side `session_store` with 24-hour absolute TTL (`REUTSAV_SESSION_TTL_MINUTES`) and 30-minute idle timeout (`REUTSAV_IDLE_TIMEOUT_MINUTES`). Expired/idle tokens are deleted on access and rejected.
- `POST /api/v1/auth/logout` explicitly revokes the token and clears cookies. Revoked or expired tokens cannot be reused.
- Browser authentication uses `HttpOnly` `ru_session` cookie plus readable `ru_csrf` cookie; both are `SameSite` (default `lax`) and can be marked `Secure` via `REUTSAV_COOKIE_SECURE`. `REUTSAV_COOKIE_DOMAIN` is optional.
- Double-submit CSRF: mutations with cookie credentials require `X-CSRF-Token` matching the session token; safe methods and the public login/register exchanges are exempt; logout is CSRF-protected.
- Bearer tokens remain supported for API clients and tests (Phase 0 compatibility). No token is placed in URLs or logs.

### 2.3 Authorization

- Central `me()` and `require_roles(*roles)` FastAPI dependencies; identity comes only from middleware-verified sessions.
- Ownership checks on weddings, listings and requests; visibility rules for listing detail endpoints; partner-type and verification checks on request creation; participant-only completion.
- Admin-only: user listing, partner verification, food safety review.
- `app/api.py::_actor` now trusts only middleware-derived actor context (duck-typed so the backend `ActorContext` works without importing backend code). The AI router remains **unmounted**; no AI integration or architecture changes were made.

### 2.4 API security

- Strict CORS allowlist from `REUTSAV_CORS_ORIGINS` (default localhost origins only); wildcard rejected at startup; credentials allowed; methods and headers restricted.
- In-memory rate limits: login 10/min, register 5/min, other mutations 60/min. Returns `429 RATE_LIMITED`.
- Pydantic bounds on IDs, strings, quantities, prices and text, including a typed `WeddingPatch` model.
- Consistent envelope: `{"success": false, "error": {"code": "...", "message": "..."}}` for API errors, validation errors, CSRF, rate limits and unexpected 500s. Internal exception details are not returned.
- Sensitive response fields: only `pw` is removed today; partner responses already avoid contact/precise-location fields.

### 2.5 Frontend security

- `sessionStorage` bearer-token storage removed. `api.ts` uses `credentials: 'include'`, reads the CSRF cookie, sends `X-CSRF-Token` on mutations, and raises a structured `ApiError`.
- `AuthContext` hydrates from `GET /users/me`, tracks `hydrated`, logs out through `POST /auth/logout`, and resets cached data on logout, account switch, and 401 responses.
- `DataContext` exposes `reset()` to clear all actor-scoped caches.
- `Layout` waits for hydration before redirecting to login.
- No password or API secret is stored in the frontend; Vite only exposes the public `VITE_API_BASE_URL`.

### 2.6 Environment and secrets

- `.env.example` extended with placeholder-only Phase 1 variables.
- `.env` confirmed ignored by Git via `git check-ignore -v .env`.
- `audit/SECRET_ROTATION.md` documents rotation and incident handling.
- Tracked text files scanned for key/private-key/assigned-secret patterns; **no findings**, and no values were printed. The pre-existing `security.md` specification was restored unchanged after an accidental overwrite.

---

## 3. Files modified

| File | Change |
|---|---|
| `backend/app/security.py` | **New** — Argon2id, sessions, CSRF, CORS/rate-limit config, rate limiter, `ActorContext`, middleware |
| `backend/app/main.py` | Auth routes, cookie/CSRF, central dependencies, authorization checks, validation, CORS, rate limits, error envelopes |
| `backend/tests/test_phase1_security.py` | **New** — 19 Phase 1 regression tests |
| `backend/tests/test_auth_security.py` | Phase 0 suite adapted for rate-limit reset and authenticated impact call |
| `backend/requirements.txt` | Added `argon2-cffi>=23.1,<24.0` |
| `app/api.py` | AI actor context inherited only from verified middleware state |
| `frontend/src/services/api.ts` | Cookie/CSRF client, structured errors, 401 notification |
| `frontend/src/context/AuthContext.tsx` | Hydration, logout endpoint, session-expiry handling |
| `frontend/src/context/DataContext.tsx` | `reset()` cache clearing; removed token writes |
| `frontend/src/components/Layout.tsx` | Hydration-aware protected route; logout via context |
| `frontend/src/pages/Auth.tsx` | Removed token storage and hardcoded demo password; corrected hint |
| `frontend/package.json`, `frontend/package-lock.json` | Added Vitest, Testing Library, jsdom test tooling |
| `frontend/vitest.config.ts`, `frontend/src/test/setup.ts` | **New** — frontend test configuration |
| `frontend/src/services/__tests__/api.test.ts`, `frontend/src/context/__tests__/authState.test.tsx` | **New** — 11 frontend security tests |
| `.env.example` | Placeholder-only Phase 1 variables |
| `audit/SECRET_ROTATION.md` | **New** — rotation procedure |
| `audit/PHASE_1_SECURITY_REPORT.md` | **New** — this report |

`security.md` was restored to its Phase 0 content; no other unrelated modules were rewritten.

---

## 4. Authentication architecture

### Before (Phase 0)

1. Browser stored an opaque token in `sessionStorage['ru_token']`.
2. Every request sent `Authorization: Bearer <token>` manually.
3. `me()` parsed the header itself and looked up `DB["sessions"]`; raw user IDs were already rejected.
4. Passwords were unsalted SHA-256; no idle timeout, no CSRF, no rate limits; permissive dev CORS.
5. Frontend cleared only local state on logout; no server-side revocation, no hydration guard.

### After (Phase 1)

1. Login/register set `HttpOnly` `ru_session` + readable `ru_csrf` cookies; the opaque token is also returned for API clients.
2. `SecurityContextMiddleware` resolves the token (cookie or bearer), enforces idle/absolute expiry, derives `request.state.current_user` and `request.state.actor_context`, and enforces CSRF for cookie mutations.
3. `me()`/`require_roles()` consume that trusted state; endpoints contain no ad-hoc identity parsing.
4. Logout revokes the token server-side and clears cookies; 401 responses clear frontend identity and caches.
5. Password verification uses Argon2id with safe legacy migration; CORS, rate limits and consistent errors are applied centrally.

---

## 5. Authorization matrix

| Endpoint / resource | Anonymous | ORGANIZER | NGO | RECYCLER | ADMIN |
|---|---|---|---|---|---|
| `/auth/login`, `/auth/register` | Allow | Allow | Allow | Allow | Allow |
| `/users/me`, `/users/partners`, `/impact/platform` | 401 | Allow | Allow | Allow | Allow |
| `/weddings` create / list / detail / edit | 401 | Own only | 403 | 403 | Detail only (admin) |
| `/food`, `/flowers` create | 401 | Allow | 403 | 403 | 403 |
| `/food`, `/flowers` browse | 401 | Own only | Eligible food only | Eligible food + available flowers | All |
| `/food/{id}` detail | 401 | Own | Only if ELIGIBLE | Only if ELIGIBLE | Allow |
| `/flowers/{id}` detail | 401 | Own | 403 | Allow | Allow |
| `/food/{id}/safety-review` | 401 | 403 | 403 | 403 | Allow |
| `/users` list, `/users/{uid}/verify` | 401 | 403 | 403 | 403 | Allow |
| `/matching/*` | 401 | Own listing only | 403 | 403 | 403 |
| `/requests` create | 401 | 403 | Verified, food only | Verified, flowers only | 403 |
| `/requests` list | 401 | Own as organizer | Own as recipient | Own as recipient | All |
| `/requests/{id}` decide | 401 | Own request only | 403 | 403 | 403 |
| `/requests/{id}/complete` | 401 | Participant only | Participant only | Participant only | 403 |
| `/agent/parse-listing` (placeholder) | 401 | Allow | 403 | 403 | Allow |
| AI tool actor context | 401 | From verified session | From verified session | From verified session | From verified session |

Client-supplied `userId`, `role`, `verified`, `organizerId`, `recipientId` and `actor` are never used for authorization.

---

## 6. Tests executed and results

| Command | Result |
|---|---|
| `python -m pytest -q` | **45 passed**, 1 deprecation warning (`mangum`, no current event loop) |
| `python -m pytest -q backend/tests/test_auth_security.py` | 6 passed (Phase 0 retained) |
| `python -m pytest -q backend/tests/test_phase1_security.py` | 19 passed (new) |
| `python -m pytest -q app/tests` | 20 passed (AI tests unchanged) |
| `npm test` (Vitest) | **11 passed** — 6 API/client, 5 auth-state |
| `npx tsc --noEmit` | Clean |
| `npx vite build --outDir <temp> --emptyOutDir` | Successful production build |
| Real `python -m uvicorn backend.app.main:app` | `GET /health` → 200 |
| `git check-ignore -v .env` | `.env` ignored |
| Tracked-file secret scan | No patterns found; values never printed |

Regression coverage includes: Argon2id hash/verify, valid/invalid credentials, legacy migration, no password in responses, login/logout, absolute and idle expiry, revoked/invalid tokens, cookie flags and CSRF, unauthenticated access, RBAC, admin-only access, cross-user wedding/listing/request access, request role/type checks, AI actor inheritance and forged-actor rejection, CORS allowlist/preflight, login and mutation rate limits, validation envelopes, backend session hydration, logout clearing, account-switch reset, and expired-session clearing.

---

## 7. Remaining vulnerabilities and limitations

1. **In-memory state.** Sessions and rate-limit counters live in process memory; they do not survive restarts or scale across workers. A persistent shared store is required before any pilot.
2. **No HTTPS enforcement locally.** `REUTSAV_COOKIE_SECURE` defaults to `false` for local development; production must set it to `true` and serve only over HTTPS.
3. **Rate limiting is per-process and not IP-keyed.** Buckets use method and path group; a distributed/per-client limiter is needed.
4. **Legacy SHA-256 acceptance.** The one-time migration path must be removed after all demo/production accounts have logged in at least once.
5. **CSRF is double-submit, not a synchronizer token.** Acceptable for this phase, but a server-side CSRF token or `SameSite=Strict` is preferable in production.
6. **No audit logging** of verification, safety decisions, admin actions or auth failures; see `security.md` for the required events.
7. **No account lockout/backoff** beyond per-minute rate limiting.
8. **AI router is unmounted.** Actor inheritance is implemented but not exercised in a deployed AI path; tool-level authorization must still be re-checked when Phase 3 arrives.
9. **Frontend dependency advisories.** `npm audit --omit=dev` reports 2 vulnerabilities (1 moderate, 1 high) in `react-router`/`react-router-dom` 6.x; the fix requires a breaking upgrade to v7 and was intentionally not attempted in this phase. Dev tooling reports additional advisories.
10. **Known warning:** `mangum/adapter.py` emits a `DeprecationWarning` about the current event loop.
11. **Not a production security certification.** All results come from unit/integration tests and local startup checks, not a penetration test or deployment review.

---

## 8. Deployment recommendations

- Set `REUTSAV_CORS_ORIGINS` to the exact production frontend origin(s); never `*`.
- Enable `REUTSAV_COOKIE_SECURE=true`, `REUTSAV_COOKIE_SAMESITE=strict` (if compatible with the frontend flow), and serve over HTTPS only.
- Move session state and rate-limit counters to a shared persistent store (Redis/DynamoDB) before multiple workers or multiple instances.
- Configure per-client rate limiting and lockout/backoff for authentication failures.
- Add structured security logging (401/403 spikes, admin actions, verification/safety decisions) without logging credentials, tokens or raw prompts.
- Rotate the demo credentials and any Groq key before a pilot; follow `audit/SECRET_ROTATION.md`.
- Remove the legacy SHA-256 migration path once all accounts are upgraded.
- Plan the `react-router-dom` v7 upgrade as a separately tested change.
- Keep the AI router unmounted until Phase 3; when mounted, verify `request.state.actor_context` is populated by the backend middleware and that tool services enforce participant/admin access.

---

## 9. Phase gate

Phase 1 is complete and verified at demo quality. **Awaiting approval before Phase 2.** No database migration, persistence layer, full AI integration, or unrelated rewrite was performed.
