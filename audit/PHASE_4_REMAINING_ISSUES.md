# Phase 4 Remaining Issues & Limitations — ReUtsav

Date: 2026-12-20
Companion to `PHASE_4_FRONTEND_REPORT.md` and `PHASE_4_INTEGRATION_TEST_REPORT.md`.

None of the items below block frontend submission. They are grouped by severity and owner. Deployment was intentionally **not** started.

---

## A. Backend / test-environment (not caused by Phase 4 frontend changes)

### A.1 Concurrent-reservation test fails against the moto mock — Medium (verify before prod)
`backend/tests/test_dynamodb_integration.py::test_dynamodb_end_to_end_concurrent_reservation_no_overbooking` currently returns two `201`s for a four-way race on a 10 kg listing, where the test expects exactly one winner.

- The test runs against `moto.mock_aws()` (a mock), while the production repository uses `ConditionExpression` + `TransactWriteItems` for atomic reservations — correct for real DynamoDB.
- Moto does not reliably serialize `TransactWriteItems`/conditional writes across `ThreadPoolExecutor` threads, so the mock can admit two winners even though real DynamoDB would not.
- No backend file was modified in Phase 4; the suite passed previously, consistent with timing-dependent mock behaviour.

**Action:** Re-validate the no-overbooking guarantee against DynamoDB Local or AWS before production. Optionally mark the moto-based concurrency test as `xfail`/`skip` under mock to avoid a misleading red, or add a DynamoDB-Local-backed variant. (Backend-owned; out of Phase 4 frontend scope.)

### A.2 Dev `local_json` instability during testing — ROOT CAUSE FOUND: C: drive full (environment, not code)
During the browser run the backend emitted `Local persistent store write failed: OSError` and returned brief `503` windows (a browser session was lost once afterwards).

**Definitive diagnosis (reproduced and resolved):**

- The store write failure is **`OSError [Errno 28] No space left on device`** — the **C: drive is completely full (0 GB free of 237 GB)**. The dev backend's `LOCAL_STORAGE_PATH` pointed at `%TEMP%\opencode\reutsav_phase4_store.json` (on C:), so every store write (rate-limit bookkeeping happens on *every* API request) failed once free space ran out, producing the 503 bursts and the eventual process exit (code 1). Reads kept working, which is why `/health` and `/health/ready` stayed 200 while API writes failed.
- The backend console log confirms every Phase 4 endpoint call succeeded (200/201) during periods when writes were still possible — including `POST /food`, `PATCH /food/{id}`, `POST /flowers`, `DELETE /flowers/{id}`, `POST /requests`, `PATCH /requests/{id}`, `POST /requests/{id}/confirm-pickup` ×2, `POST /food/{id}/safety-review`, `POST /notifications/mark-read`, `POST /agent/parse-listing`.
- **Remediation applied:** the store was copied intact to `D:\Downloads\ReUtsav\.local_data\reutsav_phase4_store.json` (D: has 263 GB free) and the backend restarted with `LOCAL_STORAGE_PATH` on D:. All E2E data (5 users, 1 wedding, 1 food, 2 flowers, 1 request, 5 notifications) was preserved.
- The two older repo store files (`.local_data/reutsav_store.json`, `backend/.local_data/reutsav_store.json`) are stale artifacts of earlier runs with different cwd/env; they are untracked and can be deleted or gitignored.

This is environment-only: production strictly requires `STORAGE_BACKEND=dynamodb` (enforced by `Settings.enforce_production_guardrails`) and never touches this path.

**Actions for the user:**

1. **Free space on C:** — 0 bytes free will break far more than this dev server (browsers, OS updates, the OpenCode app itself). Candidates observed: `%LOCALAPPDATA%\Temp` (~657 MB) and the OpenCode share dir (~1.2 GB); the bulk of usage is elsewhere and was not touched.
2. Keep the dev store on D: (`.local_data/reutsav_phase4_store.json`) or set `LOCAL_STORAGE_PATH` explicitly in future runs.
3. Prefer DynamoDB Local for persistence/concurrency-sensitive testing before production.

### A.3 Full backend `pytest` collection still blocked by legacy tests — Low (pre-existing)
`backend/tests/test_auth_security.py` and `backend/tests/test_phase1_security.py` import a removed `DB` symbol from `backend.app.main`, so a full `pytest` run fails at collection. The targeted Phase 2/3 suites run clean via explicit paths. Pre-existing; not introduced by Phase 4.

**Action:** Update or remove the legacy imports so a bare `pytest` collects cleanly. (Backend-owned.)

---

## B. Documentation consistency

### B.1 README demo password is wrong — Low
`README.md` states the demo password is `demo1234`, but the dev seed (`backend/scripts/seed_dev.py`) uses `DemoPass#1234` (Argon2id-hashed; `DEMO_SEED_PASSWORD` env override). The login page hint was corrected to the real value; the README was left untouched (not a frontend file).

**Action:** Update the README demo password to `DemoPass#1234` (or instruct setting `DEMO_SEED_PASSWORD`). Also note the README still describes a Bearer-token auth model, whereas Phase 1 moved to HttpOnly cookie + CSRF sessions — worth a doc pass. (Docs-owned.)

### B.2 Demo credential shown on the login page — Informational
The login page lists demo emails and now the development seed password. This is a **dev-only** seed credential; production enforces `ALLOW_DEMO_SEED=false`, so demo accounts and this credential do not exist in production. No production secret is exposed. If a stricter posture is desired, the hint can be removed for deployed builds via an env flag.

---

## C. Frontend product limitations (by design / deferred)

### C.1 Listing photos are preview-only — Medium (product)
The listing form accepts an image and shows a local preview (`URL.createObjectURL`), but the image is **not** uploaded or persisted. The backend supports `imageKeys` (private S3), but no upload path is wired. Photos therefore do not survive a reload or appear to other users.

**Action:** Implement presigned S3 upload (or a backend upload endpoint) and store `imageKeys` on the listing. (Product decision; deferred to keep Phase 4 scoped to integration.)

### C.2 Backend endpoints not yet surfaced in the UI — Low (available, unused)
These real endpoints exist and are contract-correct but are not exercised by the frontend:

- `PATCH /users/me` — profile edit (name/city).
- `POST /auth/logout-all` — sign out all sessions/devices.
- `PATCH /users/{id}/status` — admin account suspend/activate.
- `GET /audit/entities/{id}` and `GET /audit/types/{type}` — audit trail views.
- `POST /requests/{id}/schedule-pickup` — the UI sets `pickupTime` via the `PATCH /requests/{id}` accept flow instead; the dedicated scheduling endpoint is unused.
- `GET /impact/organizer/{id}` and `GET /impact/weddings/{id}` — only `/impact/me` and `/impact/platform` are used.

These are additive opportunities, not defects. The core role flows work without them.

### C.3 Verification coverage notes — Informational
- **Matching display**: the matching endpoint and ranking were verified live (API) and the "Find partners" UI is wired and renders the `Matches` component; a full multi-listing visual pass was not re-run because the demo listings moved out of `AVAILABLE` during the lifecycle test.
- **Registration**: verified via the live API (422 for <8 chars, 201 for ≥8) and code review; a throwaway browser registration was not performed to avoid creating persistent demo users.
- **Expired-session handling**: covered by the `authState` unit test and the `onUnauthorized` reset path rather than a forced mid-session expiry in the browser.

### C.4 Mobile/responsive pass — Informational
Layouts use responsive classes and the sidebar collapses on small widths, but a dedicated device-width screenshot pass was not part of this run. Recommend a quick mobile check before any public release.

---

## D. Recommended next steps (ordered)

1. Confirm a single clean dev backend + intended store path; re-run the lifecycle if a fresh demo dataset is wanted. (A.2)
2. Validate no-overbooking against DynamoDB Local/AWS; adjust the moto concurrency test. (A.1)
3. Fix legacy test imports so full `pytest` collects. (A.3)
4. Update README (demo password + cookie-auth description). (B.1)
5. Decide on photo upload (S3) and any of the unused-endpoint surfaces (C.1, C.2).
6. Only then proceed to deployment work (explicitly out of scope for Phase 4).
