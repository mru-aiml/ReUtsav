# Demo Data Initialization Report — ReUtsav

Date: 2026-12-20
Task: automatic demo data initialization for the deployed hackathon demo (Render, `local_json` storage, no Render Shell).

Companion documents: `FINAL_README_AND_DEPLOYMENT_REPORT.md`, `DEPLOYMENT_ENVIRONMENT_VARIABLES.md`, `DEPLOYMENT_BLOCKERS.md`.

---

## 1. Summary

The backend now initializes a small fictional demo dataset automatically at startup, but only when **all** of these hold:

```
APP_ENV == development  AND  STORAGE_BACKEND == local_json  AND  ALLOW_DEMO_SEED == true
```

The seed is **idempotent** (marker-guarded + per-record existence checks), **additive only** (user-created records are never modified), **admin-free** (no ADMIN account, no published default password), and **fail-safe** (any seeding error is logged and startup continues). No public seed endpoint exists; no auth/CSRF/CORS/ownership/verification behavior was changed; production and DynamoDB paths are untouched.

## 2. Files modified

| File | Change |
|---|---|
| `backend/app/demo_seed.py` | **New.** The complete demo-seed module: gate (`demo_seed_enabled`), marker check (`demo_seed_marker_present`), shared account/org builders + `ensure_demo_accounts` (reused by the CLI script), content seeding (`_ensure_demo_wedding`, `_ensure_demo_food_listings`, `_ensure_demo_flower_listings`, `_ensure_demo_requests`), orchestrator `seed_demo_data`, and the startup entry point `maybe_seed_demo_data`. |
| `backend/app/main.py` | Two minimal additions inside `create_app`: the import of `maybe_seed_demo_data`, and one guarded call immediately after `build_services(...)`. No other behavior changed. |
| `backend/scripts/seed_dev.py` | Refactored to import the shared account/organization builders and `ensure_demo_accounts` from `app.demo_seed` so the CLI and startup seeding cannot drift. **Behavior preserved exactly**: same 4 accounts (including the dev-only `admin@reutsav.in`), same fixed IDs/emails, same `DEMO_SEED_PASSWORD` resolution (default `DemoPass#1234` for this explicit dev tool only), same `[seeded]`/`[exists]` output, same production/flag guardrail. |
| `backend/.env.example` | Documented the startup auto-seed behavior and added the optional `DEMO_SEED_PASSWORD` variable (empty by default; startup auto-seed generates a one-time random password when unset). |
| `backend/tests/test_demo_seed.py` | **New.** 6 tests covering the gate, full seeding, restart idempotency, user-data survival, disabled-flag no-op, and fail-safe startup. |
| `audit/DEMO_DATA_INITIALIZATION_REPORT.md` | **New.** This report. |

**Not modified:** any frontend file (so no frontend tests were required per task instructions), all API routes, authentication/authorization/CSRF/cookie/CORS logic, `template.yaml`, `pytest.ini`, or any other document.

## 3. Design decisions

### 3.1 Gate and lifecycle
- `demo_seed_enabled(settings)` requires the exact triple `development` + `local_json` + `ALLOW_DEMO_SEED=true`. Any other combination (including `testing`, `production`, `dynamodb`, or the flag off) is a no-op. Existing tests construct `Settings` with `app_env="testing"` and the flag defaulting to `False`, so the seed can never fire inside the existing suite.
- The hook runs inside `create_app` before the first request can be served — the same code path uvicorn uses on Render (`uvicorn app.main:app`).
- `maybe_seed_demo_data` wraps everything in try/except and only logs a warning on failure: **a seeding problem can never block application startup**.

### 3.2 Idempotency (three layers)
1. **Marker audit event**: on success, an audit event `action=DEMO_DATA_SEEDED, resourceType=DEMO_SEED, entityId=DEMO_SEED` is appended via the existing `AuditService` (audit events have no TTL, so the marker persists with the store). Every later startup checks `db.audit.list_by_entity("DEMO_SEED")` and short-circuits.
2. **Per-record existence checks**: demo accounts are looked up by email before creation; the wedding, food listings, and flower listings are discovered by exact name under the demo organizer before creation; requests are checked per listing via `query_by_listing`. Repository `put_new`/email-lock duplicate errors are caught as a second guard.
3. **Dedicated demo accounts**: all demo content lives exclusively under `usr_demo_org_1` / `usr_demo_ngo_1` / `usr_demo_rec_1` (+ `org_demo_ngo_1` / `org_demo_rec_1`). A partial run resumed after a crash skips everything that already exists; records the seeder did **not** create in the current run are never transitioned or updated (with one narrow exception, §3.4).

### 3.3 Credentials (no hardcoded admin, no published default)
- The startup auto-seed creates **no ADMIN account**. The CLI dev script remains the only way to get a local admin (unchanged behavior).
- Password resolution for auto-seeded accounts: `DEMO_SEED_PASSWORD` when set; otherwise a one-time `secrets.token_urlsafe(12)` password is generated per seed run and **logged once at WARNING level to the server log** (Render Dashboard → Logs — visible only to the deployment owner). It is never stored in plaintext (Argon2id hash only, via the existing `hash_password`), never committed, never sent to the browser, and not logged when accounts already exist.
- `ensure_demo_accounts` takes the pre-computed hash, so the CLI script's own password semantics (including its documented dev default) are untouched.

### 3.4 Content and the single update exception
Everything is created **through the existing services** (`WeddingService`, `FoodService`, `FlowerService`, `RequestService`, `AuditService`), so validation, audit trails, notifications, quantity reservations, active-request locks, optimistic versions, and impact aggregation are all produced by the same code paths the API uses. Seeded content:

- **Wedding**: "Sharma Family Wedding (Demo)" (event date = seed time + 4 days).
- **FoodLoop**: "Party Rice Buffet (Demo)" 25 kg (RICE, DONATE, `UNTOUCHED_COVERED`, refrigerated) — safety-review state completed to `ELIGIBLE` so the NGO recovery flow works without an admin reviewer on a fresh instance; "Festival Sweets Platter (Demo)" 12 kg — left `PENDING_REVIEW` to exercise the human-review workflow.
- **FlowerLoop**: "Marigold Garlands (Demo)" 10 kg (GOOD/NONE, DONATE) and "Rose Petals (Demo)" 6 kg (MIXED/THREAD, SELL ₹150) — both compatible with the demo recycler's accepted conditions/contaminations, so live matching works.
- **Verified partner orgs**: Annapurna Foundation (NGO) and Phool Upcycle Co. (recycler), `VERIFIED`, marked `DEMO RECORD` in `operationalNotes`/`verificationNotes`.
- **Recovery records**: NGO requests 6 kg of the eligible food listing → organizer accepts (pickup time) → organizer confirms → NGO confirms → **COMPLETED** (real impact: 6 kg food recovered, 1 completion, 1 donation). Recycler requests 4 kg of marigolds and is left **PENDING** so the organizer can practice accept/confirm live. Quantity bookkeeping is consistent (eligible listing ends at 19 kg available / 0 reserved / AVAILABLE; marigold at 6 kg available / 4 kg reserved / PARTIALLY_RESERVED).
- **Demo marking**: "(Demo)" in wedding/listing names, `DEMO RECORD — synthetic demo data; never a real commitment.` in organization notes, contamination notes, listing storage details, and request notes — everywhere the schemas support free text.
- **Timestamps are relative to seed time** (deadlines = seed + 72/96 h), so a freshly re-seeded instance always has live pickup windows.

**The single UPDATE the seeder performs** is completing the safety-review state (`safetyStatus=ELIGIBLE`, `reviewedAt`, `reviewReason` marked as demo) of a demo food listing that it created in the current run or discovered with a matching demo name still in `PENDING_REVIEW` (resume from a partial run). `reviewedBy` stays `None` — no reviewer identity is fabricated. User records are never updated.

### 3.5 What was deliberately NOT done
- No seed endpoint, no admin account at startup, no default password in code/UI/docs for the auto-seed path.
- No changes to auth, authorization, CSRF, cookies, CORS, ownership checks, or verification checks.
- No DynamoDB/AWS code path or resource creation; the gate excludes `dynamodb` and production explicitly (production also can't carry `ALLOW_DEMO_SEED=true` — existing config guardrail).
- No new storage mechanism; only the existing repositories/services are used.

## 4. Verification (all actually executed, 2026-12-20, Python 3.13.7, `backend/.venv`)

### 4.1 Test suites

| Run | Command | Result |
|---|---|---|
| New tests only | `python -m pytest backend/tests/test_demo_seed.py -q` | **6 passed** |
| Full backend suite | `python -m pytest -q --ignore=backend/tests/test_auth_security.py --ignore=backend/tests/test_phase1_security.py` | **36 passed, 0 failed** (30 pre-existing + 6 new) |
| Full suite, no ignores | `python -m pytest -q` | Still fails at collection **only** in the two pre-existing legacy modules (`test_auth_security.py`, `test_phase1_security.py` — removed Phase 0/1 APIs; unrelated to this task, previously reported in `DEPLOYMENT_BLOCKERS.md` §B.1) |

New test coverage (`backend/tests/test_demo_seed.py`):
1. Gate requires the exact `development` + `local_json` + flag configuration; production cannot carry the flag (existing guardrail).
2. First startup seeds the full dataset: 3 demo users (Argon2id hashes, no plaintext), 2 verified demo orgs, **no ADMIN user**, demo wedding, 2 food listings (1 ELIGIBLE / 1 PENDING_REVIEW), 2 flower listings, 1 COMPLETED + 1 PENDING request, consistent quantity bookkeeping, impact (`foodKg=6`, `completedCount=1`, `donations=1`, `partners=2`), exactly one marker event, and no plaintext password anywhere in the store file.
3. Second startup against the same store: every table count unchanged, marker written once, demo listing state preserved.
4. User-created records survive a restart: a real organizer registered via the API keeps their account; their wedding and listing are intact and unmixed with demo content (users 4 = 3 demo + 1 real; demo weddings 1; user weddings 1).
5. Flag disabled → startup performs no seeding (store stays empty).
6. Seeding failure (monkeypatched exception) → application still starts and `/health` returns 200.

Note: pytest's `tmp_path` had to be redirected to D: (`--basetemp`) because this machine's C: drive is full (known environment issue, `DEPLOYMENT_BLOCKERS.md` §B.2).

Transparency note on flaky runs: during verification, a few full-suite runs showed a *different* unrelated test failing each time (and one pytest setup error). Investigation showed the cause was environmental, not code: two hung `python.exe` processes from an interrupted run held file handles that wedged the shared `--basetemp` directory and the PowerShell session on this disk-full machine. After killing the stray processes and using fresh basetemp directories per run, the suite passed consistently: 36/36 on two separate clean full runs, 15/15 for `test_phase3_ai.py` in isolation, and 13/13 for `test_demo_seed.py` + `test_workflows_and_security.py` combined (directly ruling out cross-test interference from the new tests). The pre-existing moto concurrency-test flakiness documented in `PHASE_4_REMAINING_ISSUES.md` §A.1 was not observed in any clean run.

### 4.2 Live startup simulation (Render-equivalent)

Run 1 — fresh store (`LOCAL_STORAGE_PATH` on D:), env: `APP_ENV=development`, `STORAGE_BACKEND=local_json`, `ALLOW_DEMO_SEED=true`, deployment cookie/CORS settings, **no** `DEMO_SEED_PASSWORD`:
- `uvicorn app.main:app` started cleanly; `GET /health` → 200 `{"status":"healthy",...,"environment":"development","storageBackend":"local_json"}`.
- Log contained the one-time WARNING: demo accounts created with a generated password (server-log only).
- Store after startup: 3 users, 2 organizations, 1 demo wedding, 2 food, 2 flowers, 2 requests.
- Via the live API: registered `real.org@example.com` (201) and created "My Real Wedding" (Bearer token) — both persisted.

Run 2 — restart against the same store, same env:
- `GET /health/ready` → 200; record counts **identical** (users 4, organizations 2, weddings 2, food 2, flowers 2, requests 2) — no duplicates.
- No seeding/password log output (marker short-circuit); exactly one `DEMO_SEED` marker event in the store.
- "My Real Wedding" and the real user's account intact.

### 4.3 CLI seed script (behavior preservation)

Against a fresh temp store with `ALLOW_DEMO_SEED=true`: prints `[seeded]` for priya/NGO/recycler/**admin** (unchanged). Second run: `[exists]` × 4. With `ALLOW_DEMO_SEED` unset: refuses with the original `RuntimeError`. (The startup auto-seed itself never creates the admin account.)

### 4.4 Frontend

No frontend files were changed, so no frontend tests/build were re-run (per task instructions). The previous deployment verification (build, `tsc`, 11/11 vitest) remains valid.

### 4.5 Git

`git diff --check` clean; working tree contains only this task's intended changes (new `backend/app/demo_seed.py`, `backend/tests/test_demo_seed.py`, this report; modified `backend/app/main.py`, `backend/scripts/seed_dev.py`, `backend/.env.example`). Nothing was committed, branched, pushed, or deployed.

## 5. Exact behavior on Render

With the current service env (`APP_ENV=development`, `STORAGE_BACKEND=local_json`, `ALLOW_DEMO_SEED=true`, `LOCAL_STORAGE_PATH=/tmp/reutsav_store.json`):

1. **First deploy/start on a fresh instance** (`/tmp` is empty): the backend seeds the full dataset above during startup, before serving. The log prints the one-time generated password for the three demo accounts — read it from **Render Dashboard → Logs**. Demo logins: `priya@example.com` (organizer), `help@annapurna.org` (NGO), `hello@phool.in` (recycler). To choose the password instead, set `DEMO_SEED_PASSWORD` in the Render env and redeploy.
2. **Restart with the same disk** (paid plans / persistent disk): the marker short-circuits seeding; nothing is duplicated or altered.
3. **Redeploy / instance recycle on the free tier** (fresh `/tmp`): the store starts empty and the identical dataset is seeded again automatically — the demo always boots with usable content. Any user-created data from the previous instance is gone (inherent to ephemeral `/tmp`, unchanged by this feature).
4. **Login works cross-site** with the existing `COOKIE_SECURE=true` / `COOKIE_SAMESITE=none` configuration; no auth behavior changed.
5. **If seeding ever fails**: the service still starts and serves; the reason appears as a WARNING in the logs.
6. **No admin account exists on the deployed demo** (deliberate). Consequences are listed in §6.

## 6. Limitations

- **No admin on the deployed demo**: admin-only flows (food safety review, partner verification, user management) cannot be exercised on Render because the auto-seed deliberately creates no admin and the free plan has no shell. Mitigations: the demo food listing needed for the NGO flow is pre-marked `ELIGIBLE` (with an explicit demo note, no fabricated reviewer), a second listing stays `PENDING_REVIEW` to demonstrate the workflow, and both partner orgs are pre-verified so matching/requests work end-to-end.
- **Generated password visibility**: the one-time password appears in Render logs. Anyone with dashboard access can read it; it is demo-only data. Redeploying (fresh `/tmp`) or setting `DEMO_SEED_PASSWORD` replaces it.
- **Ephemeral storage**: user-created demo data still does not survive restarts/redeploys on the free tier — unchanged from before this feature; the dataset itself is now re-seeded automatically, which removes the manual step.
- **Deadline drift**: listing pickup deadlines are relative to seed time (+72/96 h). After several days without a redeploy, matching will report passed deadlines (listings remain browsable and requestable). A redeploy resets the clock.
- **Crash-window semantics**: if a seed run is interrupted mid-way (sub-second window), the next startup resumes by skipping existing records; a request that was created but not driven to completion is left in its current state rather than force-transitioned (the seeder never touches records it did not create in the current run).
- **Demo accounts are shared credentials** on a public demo — acceptable for a hackathon, unsuitable for production (as with everything else in this temporary demo).

## 7. Readiness

The automatic demo initialization is **complete and verified**. On Render the backend now boots with a usable, internally consistent demo dataset without any shell access, while preserving every Phase 1–4 behavior, all security protections, and the existing CLI seeding tool.
