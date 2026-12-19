# ReUtsav — Phase 0 Stabilization Fix Report

**Date:** 2026-12-19  
**Scope:** Phase 0 only — backend startup, immediate raw-ID auth fix, README conflict resolution, gitignore, lockfile review, and verification that existing work is intact.  
**Constraint:** No Phase 1/2/3 work was implemented. No application features were removed. No secrets were exposed. No destructive Git commands were used.

## Summary

Phase 0 is complete. The backend now starts with real `uvicorn` without a stub, and raw user IDs are no longer accepted as bearer credentials. Existing AI tests, frontend type-check, and production build still pass.

## Issues Fixed

| ID | Issue | Resolution |
|---|---|---|
| `BE-C01` | Backend startup failed with `ModuleNotFoundError: No module named 'mangum'` | Installed the already-declared dependency (`mangum 0.22.0`) into the environment. `backend/requirements.txt` already lists `mangum`, so no requirements change was needed. Real `uvicorn` startup now succeeds with no stub. |
| `SEC-C01` (immediate containment) | `Authorization: Bearer org_1` authenticated as the organizer without login | Replaced raw user-ID lookup with opaque, expiring server-side session tokens. Raw user IDs are now rejected with `401`. Full signed-token/session-cookie hardening remains Phase 1. |
| `REPO-01` | `README.md` contained committed merge-conflict markers | Merged both conflict sides into one clean README, preserving all existing setup, tested/not-tested, not-built-yet, and AI quick-start documentation. Added a short status note that the AI router is not mounted by default. Zero conflict markers remain. |
| `REPO-02` | `frontend/node_modules/` was untracked and not ignored | Added `frontend/node_modules/` to `.gitignore`. It no longer appears in `git status`. |
| `REPO-02` review | `frontend/package-lock.json` showed as modified | Reviewed: `git diff --exit-code` returns `0`, Git blob hash is identical on both sides, and the only difference is CRLF vs LF from `core.autocrlf=true`. There are **no legitimate dependency content changes** to preserve. File was left untouched. |

## Files Modified

| File | Change |
|---|---|
| `backend/app/main.py` | Added `secrets`, `timedelta`, `SESSION_TTL`, `DB["sessions"]`, `issue_token()`, and rewrote `me()` to resolve opaque session tokens. `login()` and `register()` now return issued tokens instead of raw user IDs. Updated module docstring. |
| `backend/tests/test_auth_security.py` | **New.** Six security/regression tests for the token fix and core food workflow. |
| `README.md` | Resolved merge conflict by merging both documentation sections. |
| `.gitignore` | Added `frontend/node_modules/`. |
| `audit/PHASE_0_FIX_REPORT.md` | **New.** This report. |

**Not modified:** `backend/requirements.txt` (already declares `mangum`), `frontend/package-lock.json` (line-ending-only difference), any frontend source file, any AI module file, any secret file, Git history.

**Environment change (not a repo file):** `python -m pip install mangum` installed `mangum==0.22.0`.

## Security Changes

- `me()` now requires a well-formed `Bearer <token>` header. It no longer reads `DB["users"]` using the header value.
- Tokens are generated with `secrets.token_urlsafe(32)` and stored in `DB["sessions"]` as `{userId, expiresAt}`.
- Sessions expire after 24 hours (`SESSION_TTL = timedelta(hours=24)`); expired entries are deleted on access.
- `login()` and `register()` call `issue_token(user["userId"])`; token is never the raw user ID.
- Verified bypass is closed: `Bearer org_1` returns `401 UNAUTHORIZED` in both tests and a live server.
- Existing role checks, listing rules, and completion rules are unchanged and still work with the new tokens.

**Deliberately out of scope (Phase 1+):** password hashing upgrade, signed/JWT-style tokens, `HttpOnly` cookies, CORS hardening, rate limiting, secret rotation, listing-detail authorization.

## Tests Executed and Actual Results

| Verification | Command / Method | Result |
|---|---|---|
| Full Python test suite | `python -m pytest -q` (repo root) | **26 passed, 1 warning in 5.02s** — 20 existing AI tests + 6 new Phase 0 auth/regression tests |
| Pytest warning detail | Same run | `mangum/adapter.py:65: DeprecationWarning: There is no current event loop` — pre-existing module-level `Mangum(app)` construction, not a Phase 0 regression |
| Live backend startup | `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765` | **Started successfully, no stub.** Log: `Application startup complete`, `Uvicorn running on http://127.0.0.1:8765` |
| Live health check | `GET /health` | `{"status":"healthy","application":"ReUtsav"}` |
| Live login token shape | `POST /api/v1/auth/login` | `token != "org_1"`; token length `43`; `GET /users/me` returned `priya@example.com` |
| Live raw-ID bypass probe | `GET /api/v1/users/me` with `Authorization: Bearer org_1` | **Blocked, HTTP 401** |
| Frontend type-check | `npx tsc --noEmit` (`frontend/`) | **Pass**, no output |
| Frontend production build | `npx vite build --outDir C:\Users\Nilesh\AppData\Local\Temp\opencode\reutsav-audit-phase0-build --emptyOutDir` | **Pass** — 1587 modules; `index.html 0.60 kB`; CSS `18.82 kB / 4.22 kB gzip`; JS `229.18 kB / 71.29 kB gzip`; built in `26.71s` |
| README conflict check | `Select-String` for `<<<<<<<`, `=======`, `>>>>>>>` in `README.md` | **0 matches** |
| Lockfile review | `git diff --exit-code -- frontend/package-lock.json` | **exit 0** — no content diff; only CRLF working-tree representation |
| Git status | `git status --short` | `M .gitignore`, `M README.md`, `M backend/app/main.py`, `M frontend/package-lock.json` (line endings only), `?? audit/`, `?? backend/tests/`; `frontend/node_modules/` no longer listed |

The new backend tests cover: raw user ID rejection, opaque token issuance from login, opaque token issuance from registration, missing/malformed/expired token rejection, full food workflow with session tokens, and presence of the session helper.

## Remaining Blockers

From the existing audit, still open and intentionally untouched in Phase 0:

1. **Phase 1 security:** unsalted SHA-256 passwords and shared `demo1234` credentials; token still held in browser `sessionStorage`; no `HttpOnly`/`Secure` cookie; CORS/abuse controls still need hardening.
2. **Phase 2 data:** in-memory `DB` still resets on restart; no migrations, transactions, or audit trail.
3. **Phase 3 AI:** AI router still unmounted; no actor context or service adapters; frontend assistant and matching still local mocks; Strands stdout/encoding issue still open.
4. **API contract:** documented-only endpoints and matching response drift remain.
5. **Deployment:** no deployment URL; production smoke test unverified.
6. **Hygiene:** `frontend/package-lock.json` still shows `M` in Git status due to CRLF normalization on this machine; this is not a dependency change.
7. **Dependency pinning:** `mangum` is unpinned in `backend/requirements.txt`; installed version this run was `0.22.0`. Pinning can be considered in a later stabilization pass.

## Recommended Next Phase

Proceed to **Phase 1 — Security Foundation**, but note that the raw-ID bypass containment is already done:

1. Upgrade password storage to Argon2id/bcrypt and remove shared demo passwords from any non-demo environment — **Security Lead**.
2. Finish session hardening: short expiry/rotation, `HttpOnly`/`Secure`/`SameSite` cookies or signed tokens, and CORS allowlist — **Security Lead + Frontend Lead + Backend Lead**.
3. Add central auth dependency tests and role/ownership checks on detail and mutation endpoints — **Backend Lead**.
4. Add rate limiting/lockout on auth and mutation endpoints — **Backend Lead + Security Lead**.
5. Add `.env.example`, secret rotation guidance, and CI secret scanning — **DevOps Lead + AI Lead**.

Do not start Phase 3 (AI integration) until Phase 1 auth context and Phase 2 service adapters are in place.
