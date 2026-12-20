# ReUtsav — Phase 2 Security Regression Review

**Date:** 2026-12-20 · **HEAD:** `664c420` · Read-only audit (no application files modified)
**Baseline:** `audit/PHASE_1_SECURITY_REPORT.md` (Phase 1 controls) + `security.md` (specification)
**Companion:** `audit/PHASE_2_REVIEW_REPORT.md`, `audit/PHASE_2_REMAINING_ISSUES.md`

Question answered: **do the Phase 1 security protections remain intact in the Phase 2 codebase, and does anything regress at runtime?**

---

## 1. Control-by-control regression table

| Phase 1 control (`security.md` / PHASE_1 report) | Phase 2 implementation | Status |
|---|---|---|
| Argon2id password hashing | `backend/app/core/security.py:12` — `PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)`; hashes stored in `passwordHash`/`passwordAlgo`; `public_user()` strips hash fields from every response | ✅ **Intact (strengthened)** — now DB-backed and response-stripped centrally |
| Legacy SHA-256 one-time migration | `verify_password` accepts a 64-hex legacy hash once, `auth_service.login:157-180` re-hashes to Argon2id on success, drops `pw`, audits `PASSWORD_HASH_MIGRATED` | ✅ Intact |
| Opaque tokens; raw user IDs never credentials | `secrets.token_urlsafe(32)`; only SHA-256 `tokenHash` persisted (`Sessions` table); `resolve_session` rejects <20-char tokens; probe-verified: raw-ID Bearer → rejected (as 500 at runtime, but **rejected**) | ✅ Intact (strengthened — server-side store, not in-memory) |
| Session expiry | Absolute TTL (`SESSION_TTL_HOURS`, default 24) persisted with DynamoDB TTL attribute; `resolve_session:232-234` enforces | ✅ Intact |
| **Idle timeout (30 min)** | Phase 1 enforced `IDLE_TTL` via `lastSeen`. Phase 2 tracks `lastActivityAt` (touch >60s) but **never enforces idle expiry** | ⚠️ **Regression (minor)** — sessions now live for the absolute TTL only |
| **Dummy verify on unknown email (timing)** | Phase 1 ran `verify_dummy_password` for unknown emails. Phase 2 `auth_service.login:136-138` raises immediately without hashing | ⚠️ **Regression (minor)** — user-enumeration timing side channel returns |
| Revocation (logout / logout-all / suspension) | `sessions.revoke`/`revoke_all_for_user`; `logout`, `logout-all`; admin `SUSPENDED` revokes all sessions immediately (`user_service.set_account_status:180-181`); `resolve_session` rejects revoked + non-ACTIVE accounts | ✅ Intact (strengthened) |
| HttpOnly session cookie | `api/v1/auth.py:19-38` — `ru_session` HttpOnly; `ru_csrf` readable (double-submit by design); `Secure`/`SameSite` from config; production guard requires `COOKIE_SECURE=true` | ✅ Intact |
| CSRF protection | `deps.get_auth_context:124-126` — cookie-authenticated POST/PUT/PATCH/DELETE require `X-CSRF-Token` matching the session's hashed CSRF token (`verify_token_hash`, constant-time) | ✅ Intact — ⚠️ at runtime the 403 surfaces as 500 (still blocked; fail-closed) |
| Role-based authorization | `core/permissions.py` + service-level `require_roles` on every privileged operation (verify, status, safety review, audit browse, matching, requests) | ✅ Intact (strengthened — checks moved into services) |
| Resource ownership checks | `require_owner_or_admin` on weddings/listings/orgs/impact; request participant-side resolution; wedding ownership enforced before listing creation | ✅ Intact |
| CORS allowlist | `Settings.allowed_origins` rejects `*` at validation; `main.py:59-66` explicit methods/headers, credentials on; probe/test-verified: allowed origin echoed, `evil.example` gets no ACAO header | ✅ Intact (`test_cors_allowlist_strict` **passes**) |
| Rate limiting | Phase 1: in-memory sliding windows. Phase 2: DB-backed fixed-window counters (`RateLimits` + TTL) for login (IP×3 + account), register (IP), and per-user API calls; `429 RATE_LIMITED` design | ✅ Intact (strengthened) — ⚠️ at runtime 429 surfaces as 500 (requests still blocked); ⚠️ `get_client_ip` trusts first `X-Forwarded-For` entry (`deps.py:80-84`) — spoofable if not behind a trusted proxy |
| Secret management | `.env` gitignored & untracked (verified: `git ls-files` has no `.env`); `.env.example`/`backend/.env.example` placeholder-only; `CursorSigningSecret` NoEcho SAM parameter; production guard rejects dev default/short secrets; logging redaction (`core/logging.py`) covers password/token/cookie/secret keys | ✅ Intact — see §3 for the live Groq key note |
| Error envelope / no stack traces to clients | Standardized envelope + `requestId`; generic 500 message; redacted JSON logs | ✅ Intact by design — ❌ at runtime **every** domain error logs a full stack trace server-side and returns 500 (shadowing bug). No client leakage, but log noise/cost and broken status semantics |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` (`main.py:74-76`) | ✅ Intact (no HSTS — add at the edge for production) |
| Food eligibility human-controlled | `PENDING_REVIEW` on creation; ADMIN-only review; SERVED/EXPOSED + missing-storage blocks; safety-critical edits reset eligibility | ✅ Intact (strengthened vs Phase 1) |
| Verified-partner gating for requests | `require_verified_partner` (user **and** org status) + role↔listing-type cross-check | ✅ Intact (strengthened — org-level verification added) |
| Audit of privileged actions | Auth events, verification, safety review, listing create/update/withdraw, request lifecycle, admin actions; admin-only browse; metadata redacted | ✅ Intact (new capability) |

## 2. The one true regression risk: what actually gets served

The Phase 2 hardening lives in `create_app()`. The module-level `app`/`handler` at HEAD is the **Phase 1-era prototype** (`backend/app/main.py:461,495`), which:
- uses the **in-memory** `session_store`/`DB` (sessions lost on restart; no DB-backed revocation),
- accepts **6-character** passwords (`RegisterIn` at line 244) vs the Phase 2 minimum of 8,
- mounts the placeholder `/api/v1/agent/parse-listing` route,
- uses the legacy `SecurityContextMiddleware` with in-memory rate limits.

If anyone deploys `app.main:app` or `app.main.handler` (what `template.yaml:46` specifies) after fixing only the import errors, **they would ship the weaker legacy stack, not Phase 2**. This is the most important regression finding of this review: the hardened code is present but *orphaned* by the merge. (The Lambda bundle would in fact fail to import at all — see executive report §1.1.1 — so today's failure mode is "broken" rather than "weak"; both must be fixed.)

## 3. Secrets observed during the audit

- Root `.env` (untracked, gitignored — **not committed**, verified via `git ls-files`) contains a **live-format Groq API key** (`GROQ_API_KEY=gsk_…`, value withheld from this report) plus model/base-URL config. `audit/SECRET_ROTATION.md` documents the rotation procedure. Actions: confirm the key was never shared/committed (history scan clean for `.env`), and **rotate it if there is any doubt about exposure**, since it sits in plaintext in the working tree and was visible in shell history during this audit environment's setup. No AWS credentials, DB secrets, or signing secrets were found in the repo or tracked files.
- `CURSOR_SIGNING_SECRET` default is a dev placeholder; production guard rejects it (verified by unrunnable-but-present test + code inspection).
- No passwords/tokens are logged: session storage keeps `tokenHash`/`csrfTokenHash`/`ipHash` only; logging redaction is recursive.

## 4. Fail-closed analysis of the 500-sweep bug

Because the shadowed `ApiError` handler returns 500 for *all* domain errors, it is worth stating explicitly for the security record:
- Unauthenticated requests: **rejected** (500 instead of 401). No data returned.
- CSRF failures: **rejected** (500 instead of 403).
- Role/ownership failures: **rejected** (500 instead of 403).
- Rate-limit breaches: **rejected** (500 instead of 429).
- Therefore **no authorization bypass exists at runtime**; the bug degrades the error contract, client UX, and log hygiene — not access control. Authorization decisions are made in services/dependencies *before* any data mutation or sensitive read, and the exception aborts the request either way.
- One nuance: `X-Request-ID` is echoed and `requestId` appears in the 500 envelope, aiding correlation; stack traces stay server-side.

## 5. New-code security review (Phase 2 additions)

- **Injection:** DynamoDB expressions are parameterized with mapped names/values; no user input reaches expression strings. Local store is JSON-keyed. SQLi/NOSI surface: none found.
- **Cursor tampering:** HMAC-SHA256-signed opaque cursors, constant-time compare, 400 on failure — solid.
- **DoS surface:** bounded page limits (≤50/≤100), bounded listing quantities (≤10000), bounded strings, rate limits on auth + per-user API; `query_completed_all` and admin merge views are the only unbounded-ish loops (bounded in practice).
- **PII:** `public_user` strips hash fields; org contact fields stripped unless owner/admin (`_public_org`); partner directory exposes org-level data only. `phone` hidden from non-self public views.
- **Session hygiene:** tokens hashed at rest; IP hashed with the signing secret; user-agent truncated to 200 chars; TTL-bounded storage.
- **Admin safety:** self-suspension blocked; verification changes audited and notified; suspension revokes sessions.

## 6. Test-coverage regressions relevant to security

- `test_phase1_security.py` (19 regression tests: CSRF cookie flags, expiry, revocation, RBAC, CORS, rate limits, legacy migration) is **unimportable at HEAD** (unsatisfiable import graph) — the Phase 1 regression suite effectively stopped running.
- `test_auth_security.py` (6 tests) targets the legacy in-memory app, not Phase 2.
- The Phase 2 security-relevant tests that exist (`test_workflows_and_security.py::test_phase_1_security_argon2_opaque_tokens_csrf_and_legacy_migration`, `::test_expired_session_and_logout_all_and_rate_limiting`) currently **fail** (500-sweep), and `test_dynamodb_integration.py` (session-hash storage, guardrails) **cannot run** (no boto3/moto).
- Net: at HEAD, **no automated test verifies any security control end-to-end.**

## 7. Verdict

- Phase 2 code preserves and generally **strengthens** every Phase 1 control (DB-backed sessions, org-level verification, centralized authz, hardened CSRF, production config guardrails).
- Two **minor functional regressions**: idle-timeout enforcement dropped; unknown-email dummy-hash timing equalization dropped.
- One **critical delivery regression**: the served app is the weaker legacy prototype, and the Phase 1 regression suite is dead — so "Phase 1 protections remain intact" is true **for the Phase 2 modules**, but **not demonstrably true for the artifact as delivered**.
- No authorization bypass, no secret commitment, no injection surface found.
- Security area estimate: **~70%** (code high; runtime verifiability and regression-test coverage low).
