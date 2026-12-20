# Deployment Environment Variables — ReUtsav (temporary demo)

Date: 2026-12-20
Companion to `FINAL_README_AND_DEPLOYMENT_REPORT.md`.

Reference files in the repo (names and safe placeholders only):

- `backend/.env.example` — backend runtime variables (local development defaults).
- `.env.example` (repository root) — AI module variables + `VITE_API_BASE_URL`.

**Never commit real values.** Only `VITE_`-prefixed variables are exposed to the browser; the Groq key and any AWS credential must stay backend-only.

---

## 1. Backend — Render (web service, root directory `backend`)

### Required for the demo

| Variable | Demo value | Notes |
|---|---|---|
| `APP_ENV` | `development` | `production` + `local_json` is rejected at startup by design. Do not set `production` for this demo. |
| `STORAGE_BACKEND` | `local_json` | Demo storage. Production target is `dynamodb` (not deployed here). |
| `LOCAL_STORAGE_PATH` | `/tmp/reutsav_store.json` | `/tmp` is writable on Render. Ephemeral: data is lost on restart/redeploy. Single uvicorn worker only. |
| `CORS_ALLOWED_ORIGINS` | `https://YOUR-VERCEL-APP.vercel.app,http://localhost:5173,http://127.0.0.1:5173` | Comma-separated explicit origins. Wildcard `*` is rejected at startup. Keep the localhost entries if you also test locally against the deployed backend; otherwise only the Vercel origin is needed. |
| `COOKIE_SECURE` | `true` | Required with `SameSite=none`; Render serves HTTPS. |
| `COOKIE_SAMESITE` | `none` | Required for cross-site cookies (vercel.app frontend ↔ onrender.com backend). Browsers only send cookies cross-site when `Secure` + `SameSite=None`. CSRF protection remains enforced via the double-submit `X-CSRF-Token` header. |
| `ALLOW_DEMO_SEED` | `true` | Only needed to run `python scripts/seed_dev.py` once (Render shell). The script refuses to run in `production` or without this flag. Safe to leave `true` in development; it does not seed automatically at startup. |

### Optional (sane defaults already in code)

| Variable | Default | Notes |
|---|---|---|
| `APP_NAME` | `ReUtsav` | Shown in `/health`. |
| `LOG_LEVEL` | `INFO` | Structured JSON logs with secret redaction. |
| `SESSION_COOKIE_NAME` | `ru_session` | HttpOnly session cookie. |
| `CSRF_COOKIE_NAME` | `ru_csrf` | **Keep as `ru_csrf`** — the frontend hardcodes this cookie name for the CSRF double-submit header (`frontend/src/services/api.ts`). |
| `SESSION_TTL_HOURS` | `24` | Session lifetime. |
| `CURSOR_SIGNING_SECRET` | dev-only default | Pagination cursor signing + IP hashing salt. Only enforced (≥24 chars) in production. Recommended hygiene: set a random 24+ char value on Render anyway. |
| `RATE_LIMIT_ENABLED` | `true` | DB-backed fixed-window limiter (works with `local_json`). |
| `RATE_LIMIT_LOGIN_MAX` / `_WINDOW_SECONDS` | `10` / `300` | |
| `RATE_LIMIT_REGISTER_MAX` / `_WINDOW_SECONDS` | `10` / `3600` | |
| `RATE_LIMIT_API_MAX` / `_WINDOW_SECONDS` | `120` / `60` | Per authenticated user. |
| `PYTHON_VERSION` | — | Render env var; fully qualified (e.g. `3.13.7`). Recommended because Render's default for new services is 3.14.x (untested here). `backend/.python-version` (`3.13`) is a secondary pin. |

### AI assistant (backend-only; optional for the demo)

| Variable | Value | Notes |
|---|---|---|
| `GROQ_API_KEY` | `<your Groq key>` | **Never** prefix with `VITE_`, never put in frontend code. Without it the app runs normally and `POST /api/v1/agent/parse-listing` returns a safe `503 AI_NOT_CONFIGURED`. |
| `GROQ_MODEL_ID` | `<model enabled for your Groq account>` | Required together with the key when the AI route is used. The app does not assume a fixed model. |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Default; OpenAI-compatible endpoint. |
| `AGENT_TIMEOUT_SECONDS` | `20` | Optional. |
| `AGENT_RATE_LIMIT_PER_MINUTE` | `30` | Optional (AI-module-level limiter). |

### Not needed for the demo

`AWS_REGION`, `DYNAMODB_TABLE_PREFIX`, `DYNAMODB_ENDPOINT_URL`, `S3_BUCKET_NAME` — only used when `STORAGE_BACKEND=dynamodb` / S3 image storage (production path, `backend/template.yaml`). The demo must not require AWS credentials; leave them unset.

---

## 2. Frontend — Vercel (root directory `frontend`)

| Variable | Value | Notes |
|---|---|---|
| `VITE_API_BASE_URL` | `https://YOUR-RENDER-BACKEND.onrender.com/api/v1` | Public API base URL. Must include the `/api/v1` prefix. Build-time variable: changing it requires a redeploy. Verified to be embedded into `dist/assets/*.js`. |

That is the **only** frontend variable. No secret may be placed in Vercel environment variables. If `VITE_API_BASE_URL` is unset, the client falls back to `http://localhost:8000/api/v1` (development convenience only — always set it on Vercel).

---

## 3. Local development profiles (for reference)

### Backend (`backend/.env`, created from `backend/.env.example`)

```
APP_ENV=development
STORAGE_BACKEND=local_json
LOCAL_STORAGE_PATH=.local_data/reutsav_store.json
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:5175,http://127.0.0.1:5175
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
ALLOW_DEMO_SEED=true
```

Local (same-site) development keeps `COOKIE_SECURE=false` / `COOKIE_SAMESITE=lax`; only the deployed cross-site profile uses `true` / `none`.

### AI module (root `.env`, created from root `.env.example`)

`GROQ_API_KEY`, `GROQ_MODEL_ID`, `GROQ_BASE_URL`, `AGENT_TIMEOUT_SECONDS`, `AGENT_RATE_LIMIT_PER_MINUTE`. The root `.env.example` also lists legacy `REUTSAV_*` variables used by the retired Phase 1 in-memory module (`backend/app/security.py`); the deployed FastAPI backend uses the `backend/.env.example` names above.

### Frontend (`frontend/.env`, optional)

```
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Only needed if the backend runs somewhere other than the default local address.

---

## 4. Security reminders

- Wildcard CORS origins are rejected at startup (`Settings.allowed_origins`).
- `credentials: 'include'` + `SameSite=None` requires `Secure`; never set `COOKIE_SECURE=false` together with `COOKIE_SAMESITE=none` on a public deployment.
- Session cookie is HttpOnly; CSRF cookie is deliberately readable (double-submit pattern) and must be sent as `X-CSRF-Token` on mutating requests — the frontend does this automatically.
- Bearer-token auth (API tokens) and cookie auth coexist; CSRF is only enforced for cookie-authenticated mutations.
- Rate limiting, audit logging, and Argon2id hashing are enabled by default; nothing in this demo disables them.
