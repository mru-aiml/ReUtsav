# ReUtsav

`backend/` FastAPI (in-memory store) and `frontend/` React + Vite + TypeScript + Tailwind. The frontend now calls the backend; there is no mock data.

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
Demo accounts (password `demo1234`): `priya@example.com` (organizer), `help@annapurna.org` (NGO), `hello@phool.in` (recycler), `admin@reutsav.in` (admin). Backend data resets when the server restarts.

## Tested
Backend workflow through the API test client: validation, role permissions, hidden/unsafe food blocked, admin-only safety review, matching, duplicate/unavailable request blocked, accept needs pickup time, two-party completion, impact totals. Frontend: type-check and production build pass. The server runs and answers CORS calls from the frontend origin.

## Not tested
Clicking through the UI in a browser, responsive layouts, and image upload (photos are preview-only until S3 exists).

## Not built yet
Chat-style AI assistant (current page is a form with a local parser), richer Impact charts, separate Request Management page, separate prep/expiry time fields, multi-step listing form, profile page, listing details page. Landing stats show 0 until logged in. Dev auth only; DynamoDB, S3, Strands and Bedrock are not integrated.
