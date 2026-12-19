# ReUtsav

`backend/` FastAPI (in-memory store) and `frontend/` React + Vite + TypeScript + Tailwind. The frontend now calls the backend; there is no mock data for the core workflow.

ReUtsav helps wedding organizers route surplus food and flowers to recovery partners. Its AI assistant prepares editable drafts, explains approved workflows, and can summarize backend-provided matches and request states. It does not publish listings or make safety or transaction decisions.

> Status note: the AI router is optional and is not mounted by default; the current frontend assistant page uses a local parser until AI integration lands. See "Not built yet" below.

## Run (two terminals)

```bash
# 1. backend  -> http://localhost:8000/docs
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# 2. frontend -> http://localhost:5173
cd frontend
npm install
npm run dev
```

Set `VITE_API_BASE_URL` in `frontend/.env` if the API is not at `http://localhost:8000/api/v1`.

Demo accounts (password `demo1234`): `priya@example.com` (organizer), `help@annapurna.org` (NGO), `hello@phool.in` (recycler), `admin@reutsav.in` (admin). Backend data resets when the server restarts. Login and registration return an opaque session token; send it as `Authorization: Bearer <token>`. Raw user IDs are not valid credentials.

## Tested

Backend workflow through the API test client: validation, role permissions, hidden/unsafe food blocked, admin-only safety review, matching, duplicate/unavailable request blocked, accept needs pickup time, two-party completion, impact totals. Frontend: type-check and production build pass. The server runs and answers CORS calls from the frontend origin.

## Not tested

Clicking through the UI in a browser, responsive layouts, and image upload (photos are preview-only until S3 exists).

## Not built yet

Chat-style AI assistant (current page is a form with a local parser), richer Impact charts, separate Request Management page, separate prep/expiry time fields, multi-step listing form, profile page, listing details page. Landing stats show 0 until logged in. Dev auth only; DynamoDB, S3, Strands and Bedrock are not integrated.

## AI module quick start

Use Python 3.11 or 3.12. Install dependencies and configure Groq by following [AI_SETUP.md](AI_SETUP.md). The AI implementation lives under `app/agents`, `app/tools`, and `app/api.py`. Backend service interfaces and authentication expectations are documented in [AI_INTEGRATION.md](AI_INTEGRATION.md).

Run `python -m pytest` from the repository root. Tests do not require a Groq API key. To mount the optional API router in an existing FastAPI application, include `app.api.router` after the application's trusted authentication middleware is configured.

The backend API contract is documented in [api.md](api.md), and the food safety policy is in [foodsafety.md](foodsafety.md).
