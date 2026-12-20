# Deployment Blockers — ReUtsav (temporary demo)

Date: 2026-12-20
Companion to `FINAL_README_AND_DEPLOYMENT_REPORT.md`.

Verdict: **no blocker prevents the temporary demo deployment** (Render backend with `local_json` + Vercel frontend), provided the environment variables in `DEPLOYMENT_ENVIRONMENT_VARIABLES.md` are applied. Items in section B are known issues that do not block deployment but should not be ignored.

---

## A. Blockers found during the audit — FIXED in this task

### A.1 Vercel deep links / refreshed nested routes returned 404 — FIXED

- **Problem:** Vercel serves Vite output as plain static files. Routes such as `/app/food`, `/login`, `/register` exist only in the React Router client; a full page load or refresh of those paths found no matching file and returned `404 NOT_FOUND`.
- **Fix:** added `frontend/vercel.json` with the documented SPA rewrite:
  `{ "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }] }`
- **Impact:** static assets keep filesystem precedence; only unmatched paths fall through to `index.html`. No app code changed.

### A.2 Render Python version default is untested for this project — MITIGATED

- **Problem:** Render's current default for newly created Python services is 3.14.x. This project is tested on Python 3.12/3.13 (local verification: 3.13.7). Key dependencies (`strands-agents`, `argon2-cffi-bindings`, `pydantic-core`) are unverified on 3.14, so a default-version build could fail or behave differently.
- **Fix:** added `backend/.python-version` containing `3.13`, and documented the authoritative override `PYTHON_VERSION=3.13.x` (fully qualified) as a Render environment variable.
- **Note:** if the `.python-version` file is not picked up from the service root directory, the env var guarantees the pin.

### A.3 Root `.local_data/` was committable — FIXED

- **Problem:** the root-level local JSON store directory (`.local_data/reutsav_store.json`) was untracked but not covered by `.gitignore` (only `backend/.local_data/` was). A `git add -A` would have committed local database content.
- **Fix:** added `.local_data/` to `.gitignore`. No secrets were present; this is pure prevention.

### A.4 Cross-site cookie/CORS configuration — VERIFIED (no code change needed)

- The deployed frontend (vercel.app) and backend (onrender.com) are different sites. Verified live that with `COOKIE_SECURE=true` + `COOKIE_SAMESITE=none`:
  - login/register set `ru_session=…; HttpOnly; SameSite=none; Secure` and a readable `ru_csrf=…; SameSite=none; Secure`;
  - CORS preflight from `https://reutsav-demo.vercel.app` returns the origin echoed with `Access-Control-Allow-Credentials: true`;
  - the frontend already sends `credentials: 'include'` and the `X-CSRF-Token` header (unit-tested).
- This is configuration-only (Render env vars). No security behavior was weakened: CSRF double-submit, HttpOnly session cookie, Argon2id, rate limiting, and audit logging all remain active.

### A.5 AI module location relative to Render root directory — VERIFIED (no change needed)

- `backend/app/ai/loader.py` loads the repository-root `app/` package (Strands agents/tools) from `parents[3]/app`.
- Render's official monorepo documentation states that **native-runtime services can access files outside their root directory** (only Docker-based services are restricted). With root directory `backend`, the full repo checkout makes `../app` available at runtime.
- Caveat: changes confined to `app/` do not trigger auto-deploys when root directory is `backend`. If that becomes annoying, add `app/**` to the service's build filters. If Render ever changes this behavior, the fallback is root directory = repo root with build command `pip install -r backend/requirements.txt` and start command `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`.
- Without `GROQ_API_KEY`/`GROQ_MODEL_ID`, only the AI route fails (safe 503); the rest of the platform is unaffected.

## B. Known issues — NOT deployment blockers

### B.1 Two legacy test modules fail at collection (pre-existing)

`backend/tests/test_auth_security.py` and `backend/tests/test_phase1_security.py` import removed Phase 0/1 APIs:

- `from backend.app.main import DB, app` — `DB` (in-memory store) no longer exists in `backend/app/main.py`;
- `backend_main.issue_token`, `backend_main.SecurityContextMiddleware`, `backend.app.security.reset_rate_limits` usage patterns, seeded `demo1234` users, and the standalone `app.api` router import.

A bare `python -m pytest` therefore fails during collection. The security coverage these files represented is now provided against the real application by `test_workflows_and_security.py` (Argon2id, opaque sessions, CSRF, legacy hash migration, rate limiting, CORS allowlist, role restrictions, full lifecycle) plus `test_phase3_ai.py` and `test_dynamodb_integration.py`.

- **Decision:** left untouched in this task (rewriting legacy tests is out of the stated scope, and deleting tests is prohibited without confirmation). Deployment verification ran the suite with these two modules explicitly ignored, and the exclusion is reported, not hidden.
- **Recommendation (follow-up):** archive or repair these two files so a bare `pytest` collects cleanly.

### B.2 This development machine's C: drive is full (0 bytes free)

- Symptom observed during verification: `npm` failed with `ENOSPC`, and the first pytest run produced 4 failures ("Local persistent store write failed: OSError") because pytest's `tmp_path` lives on C:. Re-running with `--basetemp` (and redirecting `TMP`/`TEMP`/npm cache) on D: produced 30/30 backend and 11/11 frontend passes.
- Not a code defect and not a deployment blocker (Render provides its own disk). **Action:** free space on C: or point npm cache and `TMP`/`TEMP` at another drive before local work.

### B.3 Stray tracked artifact in the repository

- `tatus\uf03aDownloadsReUtsav.venvScriptsactivate.bat` (filename contains a Unicode private-use character) is tracked in Git. It is a Windows path-paste accident (a fragment of a venv activate path), contains no secrets, and does not affect deployment.
- **Recommendation (follow-up):** `git rm` it in a normal commit. Not done here to keep this change set minimal.

### B.4 Ephemeral demo storage (inherent, accepted)

- `/tmp/reutsav_store.json` on Render is wiped on every restart, redeploy, or instance recycle; free instances also spin down when idle (first request is slow). Re-seed with `python scripts/seed_dev.py` (Render shell) after a data reset if needed.
- A production deployment requires persistent managed storage (`STORAGE_BACKEND=dynamodb`, schema in `backend/template.yaml`). The configuration guardrails enforce this; the demo must not set `APP_ENV=production`.

### B.5 Single-process constraints

- The `local_json` store uses in-process locks and reads/writes a single file. Run **one** uvicorn worker and **one** instance. Scaling out requires shared storage (DynamoDB) — out of scope for the demo.

### B.6 Minor documentation drift (informational)

- `frontend/README.md` still describes the old mock-data phase and `backend/README.md` notes the AI router as "not mounted" (it is mounted since Phase 3). Root README now reflects reality; the other docs were intentionally left untouched by this task. Worth a small follow-up doc pass.
- `audit/PHASE_4_REMAINING_ISSUES.md` was modified externally during this session (another work stream). It already documents several of the items above (A.1 concurrency-test caveat, B.1 legacy tests, image upload deferral) and was not modified by this task.

## C. Things deliberately NOT done

- No AWS resources created; no DynamoDB tables; no SAM deployment (`backend/template.yaml` left as the production-path reference).
- No new storage mechanism introduced; no application code changed.
- No authentication, authorization, CSRF, CORS, or rate-limiting behavior changed or disabled.
- No secrets committed or printed; `.env` files remain local and ignored.
- No commits, branches, pushes, or deployments performed.
