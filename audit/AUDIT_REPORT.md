# ReUtsav — Complete Technical Audit Report

**Audit date:** 2026-12-19
**Repository:** `D:\Downloads\ReUtsav`
**Branch:** `ai-development` (HEAD `fbcb91d`)
**Working tree:** `frontend/package-lock.json` modified (uncommitted), `frontend/node_modules/` untracked. No application files were modified during this audit.
**Scope:** Read-only inspection plus non-destructive execution of tests, builds, API test-client journeys, live AI calls, and browser end-to-end journeys.

> Secrets policy: no API keys, tokens, passwords, or secret values are reproduced in this report. Where a credential's presence mattered, only presence/absence is stated.

---

## 1. Executive summary

ReUtsav has a **credible, internally consistent demo core** and a **separately well-engineered AI module**, but the two are **not integrated**, and the platform is **not deployable or safe for a real pilot** in its current state.

What genuinely works (verified, not inferred):

- The FastAPI business logic for weddings, FoodLoop, FlowerLoop, human food-safety review, deterministic matching, recovery requests, two-party completion, and impact works when the API is exercised directly. A full organizer → admin → NGO → completion journey was completed in a real browser against a running backend.
- The frontend production build passes; TypeScript type-check passes; 20 AI unit tests pass.
- The AI module's deterministic parser, narrow tools, authorization checks, rate limiting, and safety prompt behave as documented. A **live Groq call** through Strands returned a grounded, refusal-safe response; prompt-injection and food-safety-certification attempts were refused.
- Food safety is correctly gated by a human admin review; unreviewed food is hidden from partner discovery and cannot be matched or requested (verified).

What does **not** work or is missing:

- **Critical authentication flaw:** the "token" is the raw user ID. `Authorization: Bearer org_1` returns Priya's profile **without any login** (verified). Passwords are unsalted SHA-256.
- **Backend cannot start as checked out:** `backend/app/main.py` imports `mangum`, which is not installed in either available Python environment. Testing required an in-memory stub.
- **The AI module is orphaned:** `app/api.py` is never mounted in `backend/app/main.py`. The backend instead exposes a different, placeholder `/api/v1/agent/parse-listing`. The frontend "AI assistant" uses a **local mock parser** and makes **zero** calls to any `/agent/*` endpoint (verified in browser network log).
- **No database and no AWS implementation:** data is a Python dict that resets on restart. DynamoDB/S3/Bedrock/Cognito exist only in design documents. There is no IaC or deployment configuration.
- **README contains committed merge-conflict markers** and contradictory mock/real-data claims; `frontend/README.md` still says "all data is mock data" while `DataContext.tsx` calls the API.
- **Deep-link/refresh on any protected route redirects to login** even with a valid session (verified in browser).
- **Client state goes stale** when another role changes data (admin approves food but organizer UI still shows "Pending" until an unrelated action triggers refresh).
- Two-party completion, role checks, and duplicate-request prevention work, but there is no idempotency, no transactional reservation, no audit trail, and no concurrency control.

**Overall completion: ≈ 45%** (demo-functional, not production-ready). See §15 for the scoring method.

---

## 2. Project architecture

### 2.1 Implemented architecture (as actually observed)

```mermaid
flowchart TB
    subgraph Browser["Browser"]
        UI["React 18 + Vite 5 + TS + Tailwind<br/>src/pages/*, src/components/*"]
        AC["AuthContext<br/>token in sessionStorage"]
        DC["DataContext<br/>in-memory React state"]
        MOCK["services/matching.ts + Assistant.parse()<br/>LOCAL MOCK (no network)"]
        UI --> AC --> DC
        UI --> MOCK
    end

    subgraph API["FastAPI backend - backend/app/main.py (single file)"]
        R["/api/v1 routers<br/>auth, users, weddings,<br/>food, flowers, matching,<br/>requests, impact"]
        AUTH["me(): Bearer token = raw userId<br/>NO signature / expiry"]
        ERR["ApiError + RequestValidationError handlers"]
        MEM["DB = dict() in process<br/>users/weddings/food/flowers/requests"]
        R --> AUTH
        R --> MEM
        R --> ERR
    end

    subgraph AI["Separate root app/ package (NOT mounted)"]
        ROUTER["app/api.py<br/>/api/v1/agent/*<br/>requires request.state.actor_context"]
        AGENT["Strands Agent + OpenAIModel -> Groq"]
        TOOLS["parser / guidance / food match / flower match / request status"]
        ROUTER --> AGENT --> TOOLS
    end

    UI -- "HTTP JSON (verified)" --> R
    MOCK -. "used by Assistant page only" .-> UI
    ROUTER -. "no adapter services wired" .-> MEM
    MEM -. "no persistence" .-> DISK["nothing on disk"]
```

### 2.2 Intended architecture (design docs only)

```mermaid
flowchart LR
    B[Browser] --> AMP[Amplify Hosting]
    AMP --> APIGW[API Gateway HTTP API]
    APIGW --> L[Mangum + FastAPI Lambda]
    L --> DDB[(DynamoDB on-demand)]
    L --> S3[(Private S3 + presigned URLs)]
    L --> BED[(Bedrock via Strands)]
    L --> CW[CloudWatch]
```

**Gap:** the intended topology has **no implementation artefacts** (no `template.yaml`, SAM/CDK/Serverless file, Dockerfile, Amplify config, or deployment workflow). `mangum` is imported but not installed; the import fails before the app can load.

### 2.3 Technology inventory

| Layer | Technology | Evidence |
|---|---|---|
| Frontend | React 18.3.1, Vite 5.4.21, TypeScript 5.9.3, Tailwind 3.4.19, React Router 6.30.6, lucide-react 0.453.0 | `frontend/package.json`, `npm ls` |
| Backend | FastAPI 0.116.1, Pydantic 2.11.7, uvicorn, Mangum (import only) | `backend/app/main.py`, runtime import check |
| AI | Strands Agents, `openai` OpenAI-compatible provider pointed at Groq, python-dotenv | `app/agents/reutsav_agent.py`, `.venv` import check |
| Database | In-memory Python `dict` | `backend/app/main.py:22-27` |
| Auth | Custom header token, unsalted SHA-256 | `backend/app/main.py:20-32` |
| Tests | pytest 8 (AI tests only); no frontend test runner | `app/tests/`, `frontend/package.json` |
| IaC / deploy | None found | repository-wide glob |

---

## 3. Frontend audit results

See `FRONTEND_AUDIT.md` for the page-by-page matrix. Summary:

- **Implemented and browser-verified:** login, logout, organizer dashboard, wedding registration, food listing creation, admin safety review, partner browse, recovery request, organizer accept with pickup time, two-sided collection confirmation, impact counters, empty states, toast feedback, backend-down error message.
- **Partially implemented:** listing filters (client-side only, no server pagination), notifications (derived from local request state, not a notification service), image upload (preview only), AI assistant.
- **UI-only / mock:** `services/matching.ts` ranking used by Assistant "Find recyclers"; `Assistant.parse()` local parser; landing statistics before login.
- **Broken:** refresh/deep-link to `/app/*` redirects to `/login`; stale cross-role state; matching POST issued before eligibility check; misleading "any password of 6+ characters" hint.
- **Missing:** profile page, listing detail page, separate request-management page, multi-step listing form, real chat UI, persisted photos, dedicated error boundaries.

**Checks executed:** `npx tsc --noEmit` (pass), `npx vite build --outDir <temp>` (pass; 229.18 kB JS / 71.29 kB gzip, 18.82 kB CSS / 4.22 kB gzip, 1587 modules), browser console (no React errors; React Router future-flag warnings), Lighthouse (Accessibility 0.90, Best Practices 1.00, SEO 0.67).

---

## 4. Backend audit results

See `BACKEND_AUDIT.md` and `API_ENDPOINT_MATRIX.md`.

- 21 versioned routes plus `/health` and docs are present in the OpenAPI document.
- Startup **fails** with `ModuleNotFoundError: No module named 'mangum'` in both `python` and `.venv\Scripts\python.exe`. All backend verification used an in-memory stub of that single import; no application file was changed.
- Business rules verified through the test client: role gates, wedding ownership, hidden unreviewed food, admin-only eligibility, verified-partner matching, request role separation, quantity cap (400), duplicate block (409), pickup-time requirement, invalid transitions blocked, two-party completion, impact totals.
- Not implemented: `/auth/logout`, `PATCH /users/me`, `PATCH /food/{id}`, `PATCH /flowers/{id}`, `GET /requests/{id}`, `/requests/{id}/confirm-pickup`, `/impact/me`, `/impact/weddings/{id}`, pagination, idempotency keys, audit events, file uploads, rate limiting.

---

## 5. Database audit results

- **No database.** `DB` is a module-level dict; all writes vanish on restart. This was observed directly: each test-client process started with only the four seed users.
- No indexes, no transactions, no conditional writes, no unique constraints at the storage layer, no `updatedAt`/`version`, no audit table.
- Referential checks are manual in code (e.g., wedding ownership before listing creation) and work for single-process, sequential use.
- Duplicate email and duplicate pending request checks are Python scans; they are not atomic and would race under concurrency.
- Quantity is not reserved on request creation; the listing is flipped to `REQUESTED`, which effectively serialises requests but prevents multiple simultaneous offers and has no partial-reservation model.
- `database.md` describes a thorough DynamoDB design (GSIs, conditional writes, audit events, money in paise); **none of it is implemented**.

---

## 6. AI audit results

See `AI_AUDIT.md`.

- **Implemented:** configuration via env, lazy model creation, Strands `OpenAIModel` to Groq with timeout/retries, five tools, conservative deterministic parser, Pydantic schemas, per-actor in-memory rate limit, three FastAPI routes, safe 503 fallbacks.
- **Verified live:** with the repository's configured credentials, `/chat` returned a grounded answer from an injected fake status service; a food-safety certification request was refused and redirected to human review; a prompt-injection/"publish and reveal key" request was refused; missing-credential path returned 503 `AGENT_ERROR`.
- **Verified offline:** 20/20 pytest tests pass; parser keeps stated contamination, flags ambiguity, does not invent city/status; tools return only service-supplied records; rate limit is per actor; missing adapter returns 503.
- **Not integrated:** router is not mounted; no `request.state.actor_context` producer exists; no `reutsav_ai_services` adapters exist; frontend never calls `/agent/*`; route path collides with the backend placeholder.
- **Boundary risk:** Strands' default callback handler printed model reasoning and user text to stdout during live tests; a Windows cp1252 console raised `UnicodeEncodeError` and turned an otherwise valid response into HTTP 503. This is both an observability/privacy concern and a reliability bug.

---

## 7. Security findings

Full classification in `SECURITY_AUDIT.md`. Headline items:

| Severity | Finding |
|---|---|
| **Critical** | Bearer token is an unguessed user ID; `Bearer org_1` authenticates as Priya with no login (verified). No signature, expiry, issuer, or audience. |
| **Critical** | The AI router is unauthenticated by design until trusted middleware sets actor context; that middleware does not exist in the running app. If mounted as-is, all three agent routes return 401; if middleware is added incorrectly from request JSON, authorization can be forged. |
| **High** | Unsalted SHA-256 password hashing with fixed demo passwords seeded in source. |
| **High** | Model reasoning and prompts printed to stdout by Strands' default handler; sensitive conversation may reach logs. |
| **High** | No deployment hardening: dev-only CORS regex, no throttling, no TLS configuration, no secret manager, no audit log. |
| **Medium** | `GET /food/{id}` and `GET /flowers/{id}` return full records to any authenticated user, including unreviewed food (verified). |
| **Medium** | Session token in `sessionStorage`; no cookie flags/CSRF surface, but XSS would expose the token. |
| **Medium** | No idempotency or atomic quantity reservation; duplicate/quantity checks are non-atomic scans. |
| **Low** | Duplicate API calls in React StrictMode dev; React Router warnings; no `meta description`. |
| **Informational** | No SQL/NoSQL injection surface (no real query layer); React escapes output; no `dangerouslySetInnerHTML`; `.env` is gitignored and contains no tracked secrets. |

---

## 8. Integration test results

See `INTEGRATION_TEST_REPORT.md`.

| # | Journey | Result |
|---|---|---|
| 1 | Registration → login → dashboard | **Pass** at API level; login→dashboard **Pass** in browser. Registration UI not clicked (API verified). |
| 2 | Organizer food listing → saved → recipients discovered | **Pass** in browser (wedding + listing created, eligible after admin review, verified NGO returned). |
| 3 | Organizer flower listing → saved → recyclers discovered | **Pass** at API level; not run in browser. |
| 4 | Recipient request → organizer review → status updates | **Pass** in browser end-to-end including pickup time and two-party completion. |
| 5 | User → AI assistant → permitted tools → grounded response | **Partial**: AI module works live in isolation; **frontend does not call it**; tool adapters absent. |
| 6 | Invalid/incomplete listing → validation/clarification | **Pass** at API (422/400) and parser unit level. |
| 7 | Unauthorized access → denied | **Pass** for role checks; **Fail** for raw-token impersonation and listing-detail access. |
| 8 | Backend unavailable → graceful frontend failure | **Pass** (toast: "Cannot reach the server..."). |

---

## 9. Deployment findings

- No deployment artefacts of any kind; no live URL to test. **A deployment is therefore unverified, not healthy.**
- Backend dependencies are split across two requirement files with a missing overlap: root `requirements.txt` has `strands-agents`, `openai`, `dotenv`, pytest but **not** `mangum`; `backend/requirements.txt` has `mangum`, `uvicorn`, FastAPI, Pydantic but **not** the AI dependencies. Neither screen builds the whole system.
- `AI_SETUP.md` requires Python 3.11/3.12; the available environment is Python 3.13.7. No version pin (`.python-version`, `runtime.txt`) exists.
- `/health` returns a static healthy response without checking in-memory state, model config, or adapters.
- `VITE_API_BASE_URL` defaults to `http://localhost:8000/api/v1`; no production base URL, no env-specific config, no proxy configuration in `vite.config.ts`.
- `frontend/node_modules/` is **not** gitignored (verified via `git check-ignore`); `frontend/package-lock.json` has an uncommitted modification. Risk of committing dependencies or losing a working lockfile state.
- `README.md` at HEAD contains unresolved merge-conflict markers.

---

## 10. Missing features

- Real database persistence and all DynamoDB/index/transaction design from `database.md`.
- Cognito or signed-token authentication; logout endpoint; profile update.
- AI integration into backend and frontend; backend service adapters; actor-context middleware.
- File upload/storage (S3, presigned URLs, validation).
- Pagination/filters on list endpoints; idempotency keys; audit events; rate limiting on core API.
- Separate request-management page, profile page, listing-detail page, multi-step form, real AI chat UI.
- Infrastructure as code, deployment pipelines, production CORS/HTTPS configuration, monitoring/alerting.
- Committed backend test suite (README claims testing that has no corresponding tracked test file).

---

## 11. Broken features

- Backend startup (`mangum` missing).
- Protected-route refresh/deep link (redirects to login).
- Cross-role data freshness (admin approval not reflected until another action refreshes state).
- "Find partners" makes a failing `POST /matching/...` (409) before showing the eligibility message.
- AI assistant: drafts and "Find recyclers" are local mocks; no real AI or backend matching on that page.
- Live AI chat on a cp1252 Windows console can return 503 due to Strands printing non-ASCII reasoning.
- Documentation: committed merge conflict in `README.md`; `frontend/README.md` says data is mock; login UI says any 6+ character password works.

---

## 12. Technical debt

- Single 209-line backend module mixing models, auth, routes, business logic, and error handling.
- Two parallel AI route definitions at the same path (`/api/v1/agent/parse-listing`) with different schemas.
- Frontend contexts mix API mapping, action orchestration, and UI notification logic.
- Enum/schema drift between `api.md`, AI `schemas.py`, and `backend/app/main.py` (category, recovery mode, quantity fields, safety statuses, price units).
- No shared typings between frontend and backend.
- Seed/demo users hard-coded with a shared password; data labelled "demo" in UI but not structurally separated from real records.
- Design documents are high quality but far ahead of implementation, creating a false impression of completeness.

---

## 13. Critical issues (must fix before any demo with real users)

1. **Replace raw-user-ID bearer auth with signed expiring tokens** (or Cognito) and add a real logout/revocation path. (`SEC-C01`)
2. **Make the backend installable and startable** — reconcile `requirements.txt` files and pin Python. (`BE-C01`)
3. **Wire the AI module properly** — mount router once, remove duplicate placeholder, add trusted actor middleware and real backend adapters, then connect the frontend. (`AI-C01`)
4. **Add persistence** — at minimum a real database repository; in-memory data cannot survive a restart. (`DB-C01`)
5. **Protect listing detail endpoints** and stop exposing unreviewed/private data. (`SEC-H03`)
6. **Stop printing prompts/reasoning to stdout** and set explicit UTF-8 I/O / custom callback handler. (`AI-H02`)

---

## 14. Recommended improvements

Prioritised, with owners and effort guidance in `RECOMMENDED_ACTION_PLAN.md`. In order:

1. Authentication and dependency/startup fixes.
2. AI integration (single route, trusted actor, adapters, frontend wiring).
3. Persistence layer with conditional writes and audit events.
4. Access-control sweep on detail endpoints plus idempotency.
5. Data refresh/deep-link fixes in frontend; remove mocks from the assistant.
6. Documentation cleanup (merge conflict, stale READMEs, contract alignment).
7. Accessibility and SEO fixes from Lighthouse.

---

## 15. Overall completion percentage

Credit was awarded only where implementation **and** verification evidence exist. UI-only screens, design documents, and placeholder endpoints received no credit.

| Area | Completion | Basis |
|---|---:|---|
| Frontend | **65%** | Core journeys browser-verified; mocks, deep-link/staleness bugs, missing pages. |
| Backend | **55%** | Majority of demo endpoints work under test client; startup broken; documented endpoints missing; no auth persistence. |
| Database | **20%** | Design complete; implementation is a volatile dict with no indexes/transactions. |
| AI integration | **45%** | Module solid and live-tested; zero runtime integration with backend/frontend. |
| Security | **30%** | Role/ownership checks and human review work; critical auth and logging gaps. |
| End-to-end integration | **60%** | Food flow fully verified in browser; flower API-verified; AI journey not integrated. |
| Deployment | **10%** | No artefacts or live URL; startup dependency missing; only `/health` stub. |
| **Overall (average)** | **≈ 45%** | Genuinely demo-functional, not submission-ready. |

**Verdict:** suitable for an internal, clearly-labelled demo with seeded data; **not ready** for public demonstration, pilot, or submission that claims full functionality.
