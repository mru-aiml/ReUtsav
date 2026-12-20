# ReUtsav Backend (FastAPI + DynamoDB)

Persistent, security-hardened Phase 2 backend implementing `/api/v1` with Argon2id hashing, opaque DB-backed sessions (HttpOnly cookie + CSRF or Bearer), rate limiting, deterministic matching, atomic recovery-request transactions, audit logging, and notifications.

> **Note:** The Phase 3 AI router (`/api/v1/agent/*`) is intentionally **not mounted** in Phase 2.

## Local Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

### Run (persistent local dev store — no AWS/Docker required)
```bash
ALLOW_DEMO_SEED=true python scripts/seed_dev.py
uvicorn app.main:app --reload   # http://localhost:8000/docs
```
Demo password (configurable via `DEMO_SEED_PASSWORD`, default `DemoPass#1234`):
- `priya@example.com` (ORGANIZER)
- `help@annapurna.org` (NGO)
- `hello@phool.in` (RECYCLER)
- `admin@reutsav.in` (ADMIN)

> `STORAGE_BACKEND=local_json` is strictly forbidden when `APP_ENV=production`.

### Run with DynamoDB (AWS or DynamoDB Local)
```bash
export APP_ENV=development
export STORAGE_BACKEND=dynamodb
export AWS_REGION=ap-south-1
export DYNAMODB_TABLE_PREFIX=reutsav-dev-
# Optional for DynamoDB Local: export DYNAMODB_ENDPOINT_URL=http://localhost:8001
python scripts/init_dynamodb.py
uvicorn app.main:app --reload
```

### Run Tests (includes real `boto3` DynamoDB tests via `moto`)

From the repository root (recommended; root `pytest.ini` maps `app` to `backend/app`):
```bash
python -m pytest -q
```

Or from `backend/`:
```bash
python -m pytest -q tests
```

### AWS Deployment (SAM)
See `template.yaml` (Lambda/Mangum, API Gateway HTTP API, 11 DynamoDB tables with GSIs/TTL/SSE, private S3 bucket, CloudWatch logs, least-privilege IAM).

## Health Endpoints
- `GET /health` — process liveness
- `GET /health/ready` — verifies all 11 database tables are reachable/ACTIVE (`503` if unavailable)

## Phase 2 Reports
- `../audit/PHASE_2_BACKEND_REPORT.md`
- `../audit/PHASE_2_DATABASE_REPORT.md`
- `../audit/PHASE_2_API_CONTRACT_REPORT.md`
