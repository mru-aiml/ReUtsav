# ReUtsav Security Audit

**Date:** 2026-12-19  
**Scope:** Read-only audit of `backend/app/main.py`, `app/api.py`, `app/core/*`, `frontend/src/*`, `.env`, `README.md`, `api.md`, runtime behavior, browser E2E, and isolated/live AI harnesses.  
**Handling:** No secret values are reproduced. No application files were modified.

## Executive Summary

**Security completion estimate: 30%.**

The current application is a demo-grade prototype with a critical authentication bypass, weak password storage, shared demo credentials, no authorization checks on sensitive listing details, no persistent storage hardening, and unmounted AI infrastructure. Browser and API evidence shows core workflows can be driven by supplying raw user IDs or simple predictable IDs. The AI safety behavior is promising in isolation, but deployment output handling can produce a 503 and the module is not integrated with the application.

| Area | Status | Severity |
|---|---|---|
| Authentication | Bypassed using raw user ID | **Critical** |
| Authorization | Listing detail endpoints expose all records to any authenticated user | **High** |
| Password storage | Unsalted SHA-256; shared demo passwords | **High** |
| Session management | Client-side bearer token with no expiry, rotation, or server session | **High** |
| Secrets | `.env` is gitignored, but populated with live credentials; no secret validation/rotation guidance | **Medium** |
| Input validation | Basic Pydantic validation; insufficient authorization-bound validation | **Medium** |
| Rate limiting | AI route has in-memory rate limiting; core API has none | **Medium** |
| CORS | Defaults allow all origins | **Medium** |
| Persistence | In-memory `DB`; no transactional/audit guarantees | **High** |
| Browser/storage hygiene | Tokens and role are stored in `localStorage` | **Medium** |
| AI integration | Not mounted; no actor context or service adapters | **High** |
| Deployment security | No deployment URL or production configuration verified | **Unverified** |

## Critical Findings

### SEC-C01 — Authentication accepts raw user IDs as bearer tokens

- **Severity:** Critical
- **Evidence:** `backend/app/main.py` `get_current_user()` splits `Authorization: Bearer <token>`, checks whether `token` is a key in `DB["users"]`, and returns that user.
- **Verified behavior:** `GET /api/v1/users/me` with `Authorization: Bearer org_1` returned `200` and `priya@example.com` without login.
- **Impact:** Any caller who guesses or learns an ID can impersonate any organizer, NGO, admin, or courier. All role-scoped actions are bypassable.
- **Fix:** Replace raw-ID bearer checks with signed, expiring tokens (JWT or opaque server-side session). Verify signature/expiry and bind token to user. Never treat a user ID as a credential.
- **Owner:** Security Lead + Backend Lead
- **Status:** Open

### SEC-C02 — AI module is not mounted but contains live credentials and safety logic outside the enforced request path

- **Severity:** Critical (integration/security gap)
- **Evidence:** `app/api.py` defines `/api/v1/agent/parse-listing` and `/api/v1/agent/chat`; `backend/app/main.py` never includes this router. No `request.state.actor_context` producer and no `app.state.reutsav_ai_services` adapters exist.
- **Verified behavior:** Frontend browser network log showed no `/api/v1/agent/*` calls. Assistant uses local `parse()` and `services/matching.ts`.
- **Impact:** Security controls in `app/core/guardrails.py` and `app/core/auth.py` are never enforced in production traffic. The application cannot claim AI safety or AI-assisted matching.
- **Fix:** Mount router once, add auth middleware that sets `actor_context`, initialize service adapters at startup, remove duplicate route, and wire frontend to live endpoints.
- **Owner:** AI Lead + Backend Lead
- **Status:** Open

## High Findings

### SEC-H01 — Unsalted SHA-256 password storage and shared demo passwords

- **Evidence:** `backend/app/main.py` hashes passwords with `hashlib.sha256`; seeded users all use `demo1234`.
- **Impact:** Rainbow-table/credential-stuffing exposure; no per-user salt or work factor; demo accounts are trivially guessable.
- **Fix:** Use Argon2id or bcrypt with per-user salt. Force password reset on first login for non-demo environments. Remove shared demo passwords from production images.
- **Owner:** Security Lead
- **Status:** Open

### SEC-H02 — Tokens and role are stored in browser `localStorage`

- **Evidence:** `frontend/src/store/authStore.ts` persists token/user/role in `localStorage`.
- **Impact:** XSS can steal bearer tokens and role state. Role changes are not centrally revocable.
- **Fix:** Prefer `HttpOnly`, `Secure`, `SameSite` cookies for sessions. If bearer tokens remain, minimize stored claims and add short expiry/rotation. Add CSP.
- **Owner:** Frontend Lead + Security Lead
- **Status:** Open

### SEC-H03 — Listing detail endpoints expose unreviewed and cross-owner records

- **Evidence:** `GET /api/v1/food/{id}` and `GET /api/v1/flowers/{id}` return full records to any authenticated user. Browser/harness confirmed detail records are accessible independent of role.
- **Impact:** NGOs or organizers can view unreviewed food listings before admin approval and inspect other organizations' contact/location details.
- **Fix:** Enforce role and ownership rules: owners see own records, admins see all, approved users see only approved listings. Redact contact fields based on role.
- **Owner:** Backend Lead
- **Status:** Open

### SEC-H04 — In-memory `DB` has no durability, audit trail, or concurrency control

- **Evidence:** `backend/app/main.py` uses module-level `DB` dictionaries and lists.
- **Impact:** Data loss on restart, no transactional integrity, no immutable audit log, race conditions under concurrent mutations.
- **Fix:** Introduce a real database with migrations, transactions, row-level authorization, and audit tables for status/impact changes.
- **Owner:** Backend Lead
- **Status:** Open

### SEC-H05 — Missing documented endpoints create untested security surface

- **Evidence:** `api.md` documents logout, profile patch, listing patch, request detail, confirm-pickup, and impact endpoints that are absent from `backend/app/main.py`.
- **Impact:** Consumers may call nonexistent endpoints; clients may fall back to unsafe behavior. Authorization semantics for those operations are undefined.
- **Fix:** Implement or remove from spec. Define and test auth/authorization for each endpoint.
- **Owner:** Backend Lead
- **Status:** Open

## Medium Findings

### SEC-M01 — CORS defaults allow all origins

- **Evidence:** No restrictive `allow_origins` configuration observed in `backend/app/main.py`.
- **Impact:** Any website can call the API from a browser; combined with localStorage tokens, CSRF/XSS risk increases.
- **Fix:** Configure explicit allowed origins per environment and restrict methods/headers.
- **Owner:** Backend Lead
- **Status:** Open

### SEC-M02 — No rate limiting or abuse controls on core API

- **Evidence:** Only `app/api.py` has `_rate_limit` for AI chat; core routes have no throttling.
- **Impact:** Enumeration of user IDs, spam request creation, and impact manipulation are possible.
- **Fix:** Add per-IP/per-user rate limits, account lockout, and audit logging on auth and mutation endpoints.
- **Owner:** Backend Lead + Security Lead
- **Status:** Open

### SEC-M03 — Live credentials present in ignored `.env` without rotation/validation policy

- **Evidence:** `.env` contains populated `GROQ_API_KEY` and `GROQ_MODEL_ID`; values were not disclosed.
- **Impact:** If the file is shared, synced, or included in an artifact, credentials leak. No documented rotation procedure.
- **Fix:** Keep `.env` ignored, add `.env.example`, document rotation, use secret manager in deployed environments, and scan CI for accidental secret commits.
- **Owner:** DevOps Lead + AI Lead
- **Status:** Open

### SEC-M04 — AI live output can break request handling on non-UTF-8 stdout

- **Evidence:** Live AI harness hit `UnicodeEncodeError` under cp1252 when Strands default callback printed reasoning; returned 503 until `PYTHONIOENCODING=utf-8`.
- **Impact:** Environment-dependent denial of service and accidental reasoning/log leakage to stdout.
- **Fix:** Configure Strands callbacks to avoid printing reasoning to stdout; set deterministic UTF-8 I/O; sanitize logs.
- **Owner:** AI Lead
- **Status:** Open

### SEC-M05 — Login UX advertises weaker password rule than backend enforces

- **Evidence:** Login hint says “any password of 6+ characters”; backend requires exact seeded passwords.
- **Impact:** User confusion and support burden; not a direct authentication bypass because raw IDs remain the real bypass.
- **Fix:** Align UX with actual credential policy after implementing real password hashing/session flow.
- **Owner:** Frontend Lead
- **Status:** Open

## Verified Positive Controls

- `.env` is present but gitignored; no secret values were committed in audited files.
- AI guardrails in isolation refused food-safety certification and prompt-injection attempts.
- AI grounding tests refused or correctly qualified fabricated partner/status claims.
- AI chat rate limiting exists in `app/api.py` (in-memory, per user).
- No live deployment URL was provided, so no production secrets or endpoints were probed.
- Backend test suite (`pytest`) passed 20 tests in the audited environment.

## Security Test Evidence

| Test | Result | Notes |
|---|---|---|
| Raw bearer `org_1` to `GET /users/me` | **Bypass confirmed** | Returned organizer identity without login |
| Login with demo credentials | Works | Exact seeded password required |
| Vite production build | Pass | `229.18 kB` JS / `71.29 kB` gzip |
| TypeScript check | Pass | `npx tsc --noEmit` |
| Python tests | Pass | `20 passed in 1.93s` |
| AI parser/tool/route harness | Pass | Isolated harness only |
| Live Groq safety probes | Pass with UTF-8 I/O | Refused certification/injection/ungrounded claims |
| Browser E2E full food journey | Pass | Used stubbed backend launcher due to missing `mangum` |
| Browser network log for assistant | No `/agent/*` call | Confirms mock frontend assistant |

## Recommended Security Priority

1. Replace raw-ID auth with signed/session tokens (SEC-C01).
2. Mount AI router with real auth context and adapters (SEC-C02).
3. Hash passwords with Argon2id/bcrypt and eliminate shared demo credentials (SEC-H01).
4. Add authorization to listing detail and mutation endpoints (SEC-H03).
5. Replace in-memory `DB` with a database plus audit logging (SEC-H04).
6. Move sessions to `HttpOnly` cookies and add CSP (SEC-H02, SEC-M01).
7. Add rate limiting and lockout on auth/mutations (SEC-M02).
8. Fix Strands stdout/encoding behavior before enabling live AI (SEC-M04).
