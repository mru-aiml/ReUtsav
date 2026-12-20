# ReUtsav — Recover • Reuse • Recelebrate

An AI-assisted platform that gives surplus wedding food and used flowers a second life by connecting wedding organizers with verified NGOs, community food partners, and flower recyclers.

## Overview

Indian weddings generate large amounts of surplus food and floral waste — cooked meals, whole dishes, marigold and rose garlands — much of it discarded within a single day. Organizers rarely know which local organizations can collect these resources, while NGOs and recyclers struggle to find suitable, timely supply. ReUtsav turns that fragmented, same-day coordination problem into a structured workflow: list the surplus, get matched with verified partners, confirm the handover, and count the impact.

## Problem and solution

- **Problem:** Surplus food and flower waste at Indian weddings is invisible to the organizations that could reuse it. Informal coordination is slow, unverifiable, and breaks down under time pressure.
- **Solution:** ReUtsav is a coordination platform. Organizers publish food and flower listings; the platform matches them with verified partners using transparent, deterministic rules; recovery requests move through a human-confirmed workflow; and impact is reported only from confirmed collections. An AI assistant lowers the effort of listing creation, but every AI output is an editable draft that a human reviews before anything is published.

## Core features

- **FoodLoop** — publish surplus food for donation or affordable sale and route it to verified NGOs and community food partners. Food eligibility is decided only by an authorized human reviewer; the platform never auto-certifies food as safe.
- **FlowerLoop** — publish used flowers with condition and contamination details and match them with recyclers who convert them into incense (agarbatti), dhoop, and compost.
- **AI Assistant** — describe what is left in natural language and receive structured, editable listing drafts. Drafts are never published automatically; the organizer reviews them and continues in the normal listing form.
- **Matching and recovery requests** — deterministic partner matching with hard filters (verification status, accepted categories, contamination tolerance, service area) and explainable scores; recovery requests support accept/reject with pickup time and two-party completion confirmation.
- **Notifications and impact tracking** — in-app notifications for request lifecycle events; impact totals (kg of food and flowers recovered, completed collections, verified partners) are computed only from confirmed handovers.
- **Human review and confirmation** — admin food-safety review, partner verification, and organizer/partner pickup confirmation are all required human steps. The AI assistant has no authority to publish, approve, certify, or confirm.

## How the platform works

1. An organizer registers a wedding and creates a food or flower listing (optionally drafted by the AI assistant).
2. The organizer reviews and publishes the listing. Food listings require admin safety review before partners can act on them.
3. Recovery partners (NGOs, recyclers) browse eligible listings and submit recovery requests.
4. The organizer reviews ranked partner matches, accepts a request, and sets a pickup time.
5. Both parties confirm the handover. Only confirmed collections count toward impact.
6. Impact totals and notifications update automatically.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12/3.13, FastAPI, Pydantic v2, pydantic-settings, uvicorn, Mangum (serverless adapter) |
| Security | Argon2id password hashing (argon2-cffi), opaque DB-backed sessions, HttpOnly cookies, double-submit CSRF, strict CORS allowlist, DB-backed rate limiting |
| AI assistant | Strands Agents with a Groq model via its OpenAI-compatible endpoint (`openai` SDK); backend-only credentials |
| Frontend | React 18, TypeScript, Vite 5, Tailwind CSS, React Router 6, lucide-react |
| Testing | pytest, httpx, moto (DynamoDB mocking), Vitest, Testing Library, jsdom |
| Storage (demo) | Local JSON file store (atomic, TTL-pruned, optimistic concurrency) |
| Storage (production target) | Amazon DynamoDB via boto3 — defined in `backend/template.yaml` (AWS SAM), **not used by the temporary demo deployment** |

## Architecture

```
React + Vite SPA (Vercel)
        │  HTTPS · cookie credentials (credentials: "include") + X-CSRF-Token header
        ▼
FastAPI backend /api/v1 (Render)
        │
        ├── REST routers: auth, users, organizations, weddings, food, flowers,
        │   matching, requests, impact, notifications, audit
        ├── AI route: POST /api/v1/agent/parse-listing
        │       └── Strands Agents → Groq (OpenAI-compatible) — key stays server-side
        └── Storage layer (repository pattern)
                ├── local_json  → single JSON file (demo deployment)
                └── dynamodb    → 11 tables via boto3 (production target, see backend/template.yaml)
```

The AI module itself lives in the repository-root `app/` package (`app/agents`, `app/tools`) and is loaded by the backend's `app/ai` package. The Groq API key is only ever read from backend environment variables and is never exposed to the frontend.

## Repository layout

```
ReUtsav/
├── app/                  # AI module: Strands agents, tools, optional router, tests
├── backend/              # FastAPI application (deployable unit)
│   ├── app/              # main.py, core/, api/v1/, services/, database/, schemas/
│   ├── scripts/          # seed_dev.py, init_dynamodb.py
│   ├── tests/            # backend test suite
│   ├── requirements.txt  # production dependencies (used by Render)
│   └── template.yaml     # AWS SAM template (production path, not used for the demo)
├── frontend/             # React + Vite SPA (deployable unit)
│   ├── src/              # components, pages, context, services
│   └── vercel.json       # SPA rewrite for deep links
├── audit/                # phase audit and verification reports
├── .env.example          # AI module + frontend variable reference
└── backend/.env.example  # backend variable reference
```

## Local development (Windows PowerShell)

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then adjust values if needed
uvicorn app.main:app --reload # http://localhost:8000/docs
```

Optional demo seed data (refuses to run when `APP_ENV=production` or `ALLOW_DEMO_SEED` is not `true`; see `backend/README.md` for the demo accounts):

```powershell
$env:ALLOW_DEMO_SEED = "true"
python scripts/seed_dev.py
```

### Frontend

```powershell
cd frontend
npm install
npm run dev   # http://localhost:5173
```

If the backend is not at `http://localhost:8000/api/v1`, create `frontend/.env` with:

```
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

### Tests

```powershell
# From the repository root (backend suite; no Groq key required)
python -m pytest -q

# Frontend
cd frontend
npm run test
npm run build
```

Note: `backend/tests/test_auth_security.py` and `backend/tests/test_phase1_security.py` are legacy Phase 0/1 modules that target a removed in-memory API and currently fail at collection. They are superseded by `test_workflows_and_security.py` and are excluded from the deployment verification (see `audit/DEPLOYMENT_BLOCKERS.md`).

## Environment variables

Reference files (names and safe placeholders only — never commit real values):

- `backend/.env.example` — backend runtime: `APP_ENV`, `STORAGE_BACKEND`, `LOCAL_STORAGE_PATH`, `CORS_ALLOWED_ORIGINS`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, session/CSRF cookie names, rate limits, `ALLOW_DEMO_SEED`.
- `.env.example` (repository root) — AI module: `GROQ_API_KEY`, `GROQ_MODEL_ID`, `GROQ_BASE_URL`, `AGENT_TIMEOUT_SECONDS`, `AGENT_RATE_LIMIT_PER_MINUTE`, and `VITE_API_BASE_URL` for the frontend.

Key rules:

- `STORAGE_BACKEND=local_json` is rejected when `APP_ENV=production` (by design). The demo runs `APP_ENV=development`.
- Wildcard CORS origins (`*`) are rejected at startup; use an explicit comma-separated allowlist.
- Keep `CSRF_COOKIE_NAME=ru_csrf` — the frontend reads that cookie name for the CSRF double-submit header.
- Only `VITE_`-prefixed variables reach the browser. Never put the Groq key or any AWS credential in a `VITE_` variable.

## Demo deployment (temporary hackathon deployment)

This deployment is a temporary demo using local JSON storage. It is **not** a production deployment.

### Backend — Render

| Setting | Value |
|---|---|
| Root directory | `backend` |
| Runtime | Python 3 (pin `PYTHON_VERSION=3.13.x`; `backend/.python-version` pins `3.13`) |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |

Environment variables (see `audit/DEPLOYMENT_ENVIRONMENT_VARIABLES.md` for the full list):

```
APP_ENV=development
STORAGE_BACKEND=local_json
LOCAL_STORAGE_PATH=/tmp/reutsav_store.json
CORS_ALLOWED_ORIGINS=https://YOUR-VERCEL-APP.vercel.app,http://localhost:5173,http://127.0.0.1:5173
COOKIE_SECURE=true
COOKIE_SAMESITE=none
ALLOW_DEMO_SEED=true
GROQ_API_KEY=<your Groq key — backend only>
GROQ_MODEL_ID=<a model enabled for your Groq account>
```

`COOKIE_SECURE=true` and `COOKIE_SAMESITE=none` are required because the deployed frontend (vercel.app) and backend (onrender.com) are different sites; browsers only send cookies cross-site when they are `Secure` + `SameSite=None`. Run a single uvicorn worker (the default) — the local JSON store is process-local.

Optional: seed demo accounts once via the Render shell (`python scripts/seed_dev.py`).

### Frontend — Vercel

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| Framework | Vite |
| Build command | `npm run build` |
| Output directory | `dist` |

Environment variable:

```
VITE_API_BASE_URL=https://YOUR-RENDER-BACKEND.onrender.com/api/v1
```

`frontend/vercel.json` contains the SPA rewrite so refreshing nested routes (for example `/app/food`) works. No secret may be placed in Vercel environment variables — only the public API URL.

### Order of operations

1. Create the Render service first to obtain the backend URL.
2. Create the Vercel project with `VITE_API_BASE_URL` pointing at that URL.
3. Update `CORS_ALLOWED_ORIGINS` on Render with the real Vercel URL and redeploy the backend.

## Demo limitations

- **Ephemeral storage:** the demo writes to `/tmp/reutsav_store.json` on the host. All data (accounts, listings, requests) is lost when the service restarts, redeploys, or is recycled.
- **Production storage:** a real deployment requires persistent managed storage such as DynamoDB (`STORAGE_BACKEND=dynamodb`), which is strictly enforced by the configuration guardrails.
- **Images:** listing photos are preview-only; no upload/storage backend (for example S3) is wired up in this deployment.
- **AI drafts require human review:** the assistant only prepares editable drafts. It never publishes listings, certifies food safety, approves requests, or confirms collections.
- **Free-tier hosting:** Render free instances spin down when idle; the first request after idle can be slow.
- **Demo seed accounts** exist only after running the seed script, and their credentials are publicly documented in `backend/README.md` — do not reuse them for anything real.

## Further documentation

- `PRD.md` — product requirements · `api.md` — API contract · `agent.md` — AI agent specification
- `AI_SETUP.md`, `AI_INTEGRATION.md` — AI module setup and integration boundaries
- `foodsafety.md`, `security.md` — food safety policy and security model
- `backend/README.md` — backend run/test/seed instructions
- `audit/` — phase-by-phase audit, security, and verification reports

## Contributors

- Mrugakshi Nilesh Shete
- Mayank Kumar Singh
- Garima Singh
