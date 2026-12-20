# DEMO_LOGIN_FAILURE_REPORT — Deployed Demo Login Rejection

Date: 2026-12-21
Scope: https://reutsav.vercel.app — the three demo login buttons (Organizer / NGO / Recycler) all returned `Invalid email or password`.

## 1. Investigation: complete startup seeding flow

Startup path (`backend/app/main.py`):

1. `create_app()` builds `DatabaseContainer` + `ServiceContainer`.
2. It calls `maybe_seed_demo_data(db, services, cfg)` (`backend/app/demo_seed.py`).
3. `maybe_seed_demo_data` gate-checks `demo_seed_enabled(settings)` — requires exactly
   `APP_ENV=development` AND `STORAGE_BACKEND=local_json` AND `ALLOW_DEMO_SEED=true`.
4. If enabled, it checks `demo_seed_marker_present(db)` — a persistent audit event with
   entity id `DEMO_SEED` (action `DEMO_DATA_SEEDED`, written at the end of a successful seed).
5. **If the marker exists, startup returned immediately** — no account checks, no password work.
6. Otherwise `seed_demo_data()` reads `DEMO_SEED_PASSWORD` from the environment, hashes it
   with Argon2id (`app/core/security.hash_password`), creates the three demo accounts via
   `ensure_demo_accounts`, then the demo wedding, food/flower listings, requests, and finally
   the marker audit event. Any exception is caught and logged as a warning; startup continues.

## 2. Seed marker behavior — root cause

The marker check at the top of `maybe_seed_demo_data` short-circuited **every** later
startup. Combined with two design properties of the original code:

- `ensure_demo_accounts` explicitly **never modifies existing accounts** ("Existing accounts
  are never modified"), so even a full re-seed could not repair a stale password hash.
- When `DEMO_SEED_PASSWORD` was unset at the first seed, a **one-time random password** was
  generated (`secrets.token_urlsafe(12)`) and only logged to the server log.

Failure sequence on Render:

1. The first startup seeded the store — most likely **before** `DEMO_SEED_PASSWORD` was set
   (or with a different value), so the demo accounts received a random/old password hash.
2. The `DEMO_DATA_SEEDED` marker was persisted in the local-JSON store.
3. Every subsequent deploy/restart hit the marker and skipped everything.
4. The stored `passwordHash` never matched `DEMO_SEED_PASSWORD=ReUtsavDemo#2026`, so
   `AuthService.login` → `verify_password` returned false → `401 Invalid email or password`.
5. The fail-safe `except` in `maybe_seed_demo_data` logged (at most a warning) and startup
   continued, so the broken state was silent — no visible error in deploy logs beyond one line.

With no Render Shell, the only repair path is application-level: startup itself must fix the
hashes while preserving everything else.

## 3. Verified-consistent pieces (not the cause)

- **Emails match exactly.** Frontend `frontend/src/pages/Auth.tsx` buttons use
  `priya@example.com`, `help@annapurna.org`, `hello@phool.in` — identical to
  `DEMO_ACCOUNTS` in `backend/app/demo_seed.py`. `LoginIn` and the local-JSON repository
  both normalize email to lowercase.
- **Frontend password constant matches Render config.** `DEMO_PASSWORD = 'ReUtsavDemo#2026'`
  equals the configured `DEMO_SEED_PASSWORD`.
- **Hashing is consistent.** Seeding and `AuthService` both use `app.core.security`
  (Argon2id, `hash_password` / `verify_password` with transparent legacy-SHA256 migration).
  No mismatch between seed-time hashing and login-time verification.
- **Production/DynamoDB guardrails intact.** `Settings.enforce_production_guardrails` rejects
  `ALLOW_DEMO_SEED=true` in production; `demo_seed_enabled` requires `local_json`.

## 4. The repair (implemented)

All changes are inside the existing `development + local_json + ALLOW_DEMO_SEED` guardrail.
No new endpoint, no admin account, marker preserved, no database reset.

`backend/app/demo_seed.py`:

- New `demo_seed_password()` helper (reads/strips `DEMO_SEED_PASSWORD`; value never logged).
- New `reconcile_demo_account_passwords(db, password, logger, services)`:
  - Considers **only** the three synthetic `DEMO_ACCOUNTS` specs.
  - Modifies a record **only** when stored `userId` equals the demo spec's id AND the email
    equals the demo spec email. A foreign record squatting a demo email is skipped with a
    warning, never modified.
  - Uses the same `core.security.verify_password` as login: if the stored hash already
    verifies against the configured password, nothing is written (no version bump, no churn).
  - Otherwise rewrites `passwordHash`/`passwordAlgo` via the normal versioned
    `db.users.update` (optimistic concurrency preserved) and records a
    `DEMO_PASSWORD_RECONCILED` audit event listing only emails.
  - Empty `DEMO_SEED_PASSWORD` is a strict no-op (nothing to reconcile toward).
- `seed_demo_data` now reconciles after account creation, repairing accounts left by earlier
  partial runs; the summary includes the reconciliation result.
- `maybe_seed_demo_data` (startup hook) now:
  - logs whether auto-seeding is enabled/disabled;
  - on the marker-present path, still runs **password-only reconciliation** (the fix for the
    deployed instance) and logs the per-account outcome;
  - warns when `DEMO_SEED_PASSWORD` is unset so demo logins cannot be repaired;
  - keeps the fail-safe: any error is logged and startup continues.

Safety properties:

- Normal registered users are untouched (reconciliation is keyed to the three fixed demo
  user ids/emails; verified by test).
- User-created weddings, listings, requests, sessions, and audit history are preserved.
- Authentication, authorization, CSRF, and cookie handling are unchanged.

## 5. Diagnostics added (no secrets logged)

Startup logs now report: whether automatic seeding is enabled; whether the full seed ran,
was skipped by the marker, or reconciliation-only ran; for each demo account whether it
exists, whether its password was already correct, or was reconciled; and any seeding
errors. Passwords, hashes, tokens, and cookies are never logged (the pre-existing
generated-password warning is unchanged and was already server-log-only).

## 6. Tests

New file `backend/tests/test_demo_password_reconcile.py` (6 tests):

1. Fresh initialization creates all three demo accounts.
2. Second startup is idempotent (no duplicates, single marker, password stable).
3. Existing demo accounts with an old password are reconciled on restart; old password
   stops working; marker preserved; one `DEMO_PASSWORD_RECONCILED` audit event.
4. A normal registered user's password is unchanged after demo-password rotation.
5. Login succeeds with the configured demo password for all three demo roles.
6. Production / DynamoDB / testing / flag-off configurations never run demo initialization
   (sentinel DB proves no database access).

Plus a 7th test proving reconciliation skips foreign records and is a no-op without a
configured password. Existing `backend/tests/test_demo_seed.py` (7 tests) still passes
unchanged.

Test results:

- `backend/tests` (excluding two stale files, see below): **43 passed**.
- Frontend `npm run test`: **11 passed**; `npm run build` (tsc + vite): **succeeds**.
- Pre-existing, unrelated to this fix: `backend/tests/test_auth_security.py` and
  `backend/tests/test_phase1_security.py` fail at collection because they import the
  removed Phase 1 in-memory `DB` dict (`from backend.app.main import DB, app`). They were
  already broken before this change (Phase 2 replaced that architecture) and are excluded
  from the run above. Repairing them is out of scope for this fix.

## 7. Deployment steps

1. Commit/push the changes on your branch (this session does not commit or deploy).
2. Confirm Render env vars remain: `APP_ENV=development`, `STORAGE_BACKEND=local_json`,
   `ALLOW_DEMO_SEED=true`, `DEMO_SEED_PASSWORD=ReUtsavDemo#2026`.
3. Trigger a deploy (or manual deploy). On the first startup after deploy, the new code
   detects the marker, skips the full seed, and reconciles the three demo account hashes to
   `DEMO_SEED_PASSWORD`.
4. Verify in Render logs: lines like "Demo seed marker present; skipping full seed.
   Reconciling demo account passwords only." and per-account "reconciled to
   DEMO_SEED_PASSWORD" / "password already matches" messages.
5. Verify on https://reutsav.vercel.app: click each demo button and log in — all three
   accounts must succeed.
6. Note: the fix requires a restart of the deployed app to run. If the store volume were
   ever wiped, the normal first-run seed creates the accounts with the same password.

## 8. Files changed

- `backend/app/demo_seed.py` — password reconciliation + startup diagnostics (fix).
- `backend/tests/test_demo_password_reconcile.py` — new test file (7 tests).
- `audit/DEMO_LOGIN_FAILURE_REPORT.md` — this report.
