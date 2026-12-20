# Final README & Deployment Report — ReUtsav

Date: 2026-12-20
Scope: root README rewrite + deployment readiness audit and fixes for a **temporary hackathon demo** (Render backend + Vercel frontend, local JSON storage).

> This deployment is a temporary demo, **not** a production deployment. No AWS resources were created and no Git branches/commits were made by this task.

---

## 1. Files modified

| File | Change | Reason |
|---|---|---|
| `README.md` | Rewritten | Task Part 1: concise, professional, hackathon-ready README |
| `.gitignore` | Added `.local_data/` | Root-level local JSON store directory was untracked but **not ignored**; prevents accidental commit of local database files |
| `frontend/vercel.json` | **New file** | SPA rewrite so deep links / refreshed nested routes (e.g. `/app/food`) do not 404 on Vercel (Vite static output has no automatic SPA fallback) |
| `backend/.python-version` | **New file** (`3.13`) | Render defaults new Python services to 3.14.x, which this project has never been tested on; pins the interpreter to the locally verified 3.13 line. The `PYTHON_VERSION` Render env var is the guaranteed override (see env-var doc) |

**Not modified (deliberately):** all application code, `backend/template.yaml`, `pytest.ini`, both `.env.example` files, every other document in `audit/`, and the two legacy test modules (see §8).

**External change observed:** `audit/PHASE_4_REMAINING_ISSUES.md` was modified at 23:52 local time during this session by a process outside this task (+15/−5 lines, an A.2 section update). It was treated as user/other-session work and left untouched.

## 2. README sections — added and removed

**Added:** title + tagline ("Recover • Reuse • Recelebrate"); overview (wedding food/flower waste in India); problem & solution; core features (FoodLoop, FlowerLoop, AI Assistant, matching & recovery requests, notifications & impact, human review workflow); how the platform works (6-step flow); technology stack (actual repo dependencies only); architecture diagram (frontend → REST → FastAPI → storage/AI); repository layout; local development (PowerShell); environment variable rules; demo deployment (exact Render + Vercel settings); testing commands incl. legacy-test caveat; demo limitations; further documentation links; contributors (from `git log` authors only).

**Removed:** the old status note about an unmounted AI router (the `/api/v1/agent/parse-listing` route **is** mounted and wired to the frontend Assistant page); the outdated "Not built yet" list where it no longer matched code (chat assistant, AI integration claims); the incorrect demo password (`demo1234` — the actual seed default is defined in `backend/scripts/seed_dev.py` and shown on the login page; the new README deliberately does not reprint it); "Tested / Not tested" phase-style notes (replaced by a factual Testing section); duplicate feature explanations; decorative content.

**Unchanged:** all other project documents (`PRD.md`, `api.md`, `agent.md`, `AI_SETUP.md`, `AI_INTEGRATION.md`, `foodsafety.md`, `security.md`, `architecture.md`, `database.md`, `design.md`, `phases.md`, `backend/README.md`, `frontend/README.md`) and everything in `audit/`.

## 3. Deployment fixes made

1. **`frontend/vercel.json` (new).** Vercel serves Vite output as plain static files; refreshing a client-side route returned 404. The catch-all rewrite to `/index.html` fixes deep links. Filesystem assets (`/assets/*`, `/img/*`) keep precedence, so nothing else changes.
2. **`backend/.python-version` (new, `3.13`).** Render's current default for new Python services is 3.14.x. The project is tested on 3.12/3.13 (local: 3.13.7); `strands-agents`/`argon2-cffi` wheels on 3.14 are unverified. Pinning avoids a build/runtime surprise. `PYTHON_VERSION=3.13.x` env var remains the authoritative override.
3. **`.gitignore` (+`.local_data/`).** The root store directory held demo data and was one `git add -A` away from being committed.
4. **No code changes were required.** The backend already supports everything the demo needs through environment variables: `local_json` storage, configurable CORS allowlist, configurable `COOKIE_SECURE`/`COOKIE_SAMESITE`, DB-backed rate limiting, and a fail-safe production guardrail that rejects `APP_ENV=production` with `local_json`. The frontend already reads `VITE_API_BASE_URL` and sends `credentials: 'include'`. No security behavior was changed, disabled, or weakened.

## 4. Exact Render configuration (backend)

| Setting | Value |
|---|---|
| Service type | Web Service |
| Runtime | Python 3 |
| Root directory | `backend` |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |
| Python version | `PYTHON_VERSION=3.13.x` env var (recommended) and/or `backend/.python-version` |

Environment variables: see `audit/DEPLOYMENT_ENVIRONMENT_VARIABLES.md`. Summary: `APP_ENV=development`, `STORAGE_BACKEND=local_json`, `LOCAL_STORAGE_PATH=/tmp/reutsav_store.json`, `CORS_ALLOWED_ORIGINS=<vercel origin + localhost dev origins>`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, `ALLOW_DEMO_SEED=true` (for seeding), `GROQ_API_KEY`/`GROQ_MODEL_ID` (backend-only, optional — without them the app runs and the AI route returns a safe 503).

Notes:
- Single uvicorn worker (default). Do **not** add `--workers > 1`: the local JSON store is process-local.
- `APP_ENV=production` + `local_json` is rejected at startup by design — do not set it.
- Changes to the repo-root `app/` package (AI module) do not trigger Render auto-deploys when root directory is `backend` (native runtimes can still *read* those files at runtime). Add `app/**` to build filters if AI-module changes should retrigger deploys.

## 5. Exact Vercel configuration (frontend)

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| Framework preset | Vite |
| Build command | `npm run build` (`tsc && vite build`) |
| Output directory | `dist` |
| Install command | default (`npm install`) |

Environment variable: `VITE_API_BASE_URL=https://<render-backend>.onrender.com/api/v1` (public value; no secrets).

`frontend/vercel.json` (committed with this change) provides the SPA rewrite. Verified: building with `VITE_API_BASE_URL` set embeds that URL into `dist/assets/*.js`; building without it falls back to the localhost dev default (never used in production when the env var is set).

## 6. Required environment variables

Full tables, safe placeholders, and local-vs-deployed profiles: **`audit/DEPLOYMENT_ENVIRONMENT_VARIABLES.md`**.

## 7. Test results (all actually executed on 2026-12-20)

### Backend (Python 3.13.7, `backend/.venv`)

| Check | Command | Result |
|---|---|---|
| Targeted backend suite | `python -m pytest -q --ignore=backend/tests/test_auth_security.py --ignore=backend/tests/test_phase1_security.py --basetemp=<D:\…\.pytest_tmp>` | **30 passed**, 0 failed (41.2 s) |
| Full suite, no ignores | `python -m pytest -q` | **Collection error** in the two legacy modules (pre-existing, see §8) |
| Health endpoint | live uvicorn with Render-equivalent env vars | `GET /health` → 200 `{"status":"healthy",…,"environment":"development","storageBackend":"local_json"}`; `GET /health/ready` → 200, store ready, 11 tables |
| Startup test | `uvicorn app.main:app --host 127.0.0.1 --port 8123` (cwd `backend`) | Started cleanly; served requests; stopped cleanly |
| Config validation | covered by suite | `test_production_guardrails_reject_unsafe_config` passed (production+local_json rejected; wildcard CORS rejected); live check: `COOKIE_SECURE=true` + `COOKIE_SAMESITE=none` produced `Set-Cookie: ru_session=…; HttpOnly; SameSite=none; Secure` and readable `ru_csrf` cookie |
| CORS cross-site | live preflight `OPTIONS /api/v1/auth/login` with `Origin: https://reutsav-demo.vercel.app` | 200, `access-control-allow-origin` echoed, `access-control-allow-credentials: true` |
| Registration flow | live `POST /api/v1/auth/register` | 201 + session cookies as above |

Transparency notes:
- An initial run showed 4 failures in `test_workflows_and_security.py` ("Local persistent store write failed: OSError"). Root cause: the **C: drive of this machine is completely full (0 bytes free)**, and pytest's default `tmp_path` lives on C:. Re-running with `--basetemp` on D: produced 30/30 passing. The failures were environmental, not code.
- Two legacy modules were excluded **and reported**, not hidden: `backend/tests/test_auth_security.py` and `backend/tests/test_phase1_security.py` fail at collection because they import removed Phase 0/1 APIs (`DB`, `issue_token`, `SecurityContextMiddleware`, seeded `demo1234` users). They are superseded by `test_workflows_and_security.py`. Details in `audit/DEPLOYMENT_BLOCKERS.md`.

### Frontend (Node, `frontend/`)

| Check | Command | Result |
|---|---|---|
| Production build | `npm run build` | **Succeeded** — `dist/index.html`, `dist/assets/*.css`, `dist/assets/*.js` |
| Type-check | `npx tsc --noEmit` | **Exit 0** |
| Unit tests | `npm run test` (vitest run) | **11 passed / 11** (2 files: `api.test.ts` 6, `authState.test.tsx` 5) |
| Env-var embedding | build with `VITE_API_BASE_URL=https://verify-backend.onrender.com/api/v1`, grep bundle | URL present in bundle; rebuild without it restores the localhost dev fallback |

Frontend test/build runs required `TMP`/`TEMP`/npm-cache redirection to D: because C: is full (environmental, same root cause as above).

### Git

| Check | Result |
|---|---|
| `git diff --check` | Exit 0 (no whitespace errors; only informational LF→CRLF warnings from Windows autocrlf) |
| `git status --short` | Modified: `.gitignore`, `README.md` (+ externally modified `audit/PHASE_4_REMAINING_ISSUES.md`, not touched by this task). Untracked (new): `backend/.python-version`, `frontend/vercel.json`. Nothing else; `.env`, `.venv`, `node_modules`, `dist`, `.local_data/` all ignored or untracked-and-ignored |

No commits, branches, pushes, or cloud resources were created.

## 8. Remaining deployment blockers

**None block the temporary demo deployment.** Remaining items (details in `audit/DEPLOYMENT_BLOCKERS.md`):

1. Two legacy test modules fail collection (pre-existing; non-blocking for deployment; recommend archive/repair in a follow-up).
2. This machine's C: drive is full — blocks npm/pytest default temp usage locally until freed.
3. A stray tracked artifact `tatus\uf03aDownloadsReUtsav.venvScriptsactivate.bat` exists in the repo (Windows path-paste accident). Harmless to deployment; candidate for removal in a follow-up commit (not done here to keep changes minimal).
4. Render free-tier spin-down and ephemeral `/tmp` storage — inherent demo limitations, documented in the README.

## 9. Readiness verdict

**Ready for a temporary hackathon demo deployment** on Render (backend, `local_json` in `/tmp`) + Vercel (frontend), provided the environment variables in `audit/DEPLOYMENT_ENVIRONMENT_VARIABLES.md` are set exactly as specified. The application must **not** be described as production-ready: storage is ephemeral, there is no persistent database, no image upload backend, and the AI assistant requires a Groq key configured server-side.

## 10. Known limitations (demo)

- All demo data (accounts, listings, requests, sessions) is lost on every Render restart, redeploy, or instance recycle (`/tmp` is ephemeral; free instances also sleep when idle).
- Production use requires `STORAGE_BACKEND=dynamodb` (enforced guardrail) with the schema in `backend/template.yaml` — intentionally not deployed here.
- Listing photos are preview-only (no upload endpoint wired; `imageKeys`/S3 path exists only in the production design).
- AI-generated listings are editable drafts only; human review and confirmation remain mandatory. Without `GROQ_API_KEY`/`GROQ_MODEL_ID`, the AI route returns a safe 503 and everything else works.
- Demo seed accounts (created only by `scripts/seed_dev.py`) use a publicly documented dev password — do not reuse for anything real.
- Single-worker uvicorn only; horizontal scaling requires shared storage.
