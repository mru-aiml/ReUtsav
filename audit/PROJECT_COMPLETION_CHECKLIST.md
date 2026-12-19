# ReUtsav Project Completion Checklist

**Date:** 2026-12-19  
**Basis:** Read-only audit with static inspection, unit tests, API harnesses, local browser E2E, live AI safety probes, and build verification.  
**Important:** This checklist reflects actual verified behavior, not feature intent. Mock, partial, and unverified items are explicitly labeled.

## Overall Completion

| Area | Completion | Basis |
|---|---:|---|
| Frontend | 65% | Pages/flows exist; mock AI/matching; routing/state UX gaps; a11y/SEO findings |
| Backend | 55% | Core routes work via harness; startup broken; contract drift; no authz depth |
| Database | 20% | In-memory `DB`; no persistence/migrations/transactions |
| AI | 45% | Guardrails/tools/routes exist; module unmounted; frontend mock; runtime encoding issue |
| Security | 30% | Critical auth bypass; weak passwords; missing authz; gitignored `.env` |
| E2E | 60% | Food journey verified in browser; flower API only; deployment unverified |
| Deployment | 10% | No URL/config provided; backend cannot start normally as checked out |
| **Overall** | **≈45%** | Weighted qualitative estimate across all areas |

## Checklist

### Frontend

- [x] Login page and role-based navigation exist
- [x] Dashboard, wedding, food/flower listing, request, impact, and assistant pages exist
- [x] Core food journey works in browser E2E
- [x] Backend-down toast/error handling verified
- [x] TypeScript check passes
- [x] Production build passes
- [ ] Protected-route refresh/deep links work (currently redirects to `/login`) — **Partial**
- [ ] Cross-role state resets on account switch — **Partial**
- [ ] Assistant uses real backend AI — **Mock**
- [ ] Matching uses real backend/AI service — **Mock/409 before eligibility message**
- [ ] Login hint matches backend password policy — **Broken**
- [ ] Lighthouse a11y/seo issues fixed — **Partial** (Accessibility 0.90, Best Practices 1.00, SEO 0.67)

### Backend

- [x] FastAPI app with health, login, users, weddings, food, flowers, requests, impact routes
- [x] Core state transitions verified via harness (FoodLoop/FlowerLoop)
- [x] Python unit tests pass
- [ ] Backend starts without stub — **Broken** (`mangum` missing)
- [ ] Secure token auth — **Broken** (raw user IDs)
- [ ] Password hashing with salt/work factor — **Broken** (unsalted SHA-256)
- [ ] Role/ownership authorization on detail and mutation endpoints — **Partial/Broken**
- [ ] Documented endpoints implemented — **Partial** (8 missing)
- [ ] Matching response matches `api.md` — **Conflict**
- [ ] Persistent database with migrations — **Missing**

### AI

- [x] AI router/parser/tools/guardrails implemented in isolation
- [x] Isolated harness passes parser/tool/route/rate-limit/auth checks
- [x] Live Groq safety probes pass with UTF-8 I/O
- [ ] AI router mounted in backend — **Missing**
- [ ] Auth actor context producer — **Missing**
- [ ] Service adapters wired (`app.state.reutsav_ai_services`) — **Missing**
- [ ] Frontend calls `/api/v1/agent/*` — **Missing**
- [ ] Duplicate `/api/v1/agent/parse-listing` removed — **Open**
- [ ] Strands stdout/encoding issue fixed — **Open**

### Security

- [x] `.env` is gitignored; no secret values disclosed in audit
- [x] AI guardrails refuse unsafe certification/injection in isolated/live probes
- [ ] No raw-ID auth bypass — **Critical failure**
- [ ] Password brute-force resistance — **Weak**
- [ ] Session storage hardening — **Open** (`localStorage`)
- [ ] CORS allowlist — **Open**
- [ ] Rate limiting/lockout on core API — **Open**
- [ ] Secret rotation policy — **Open**
- [ ] Listing detail authorization — **Open**
- [ ] Security test suite for authz — **Missing**

### Testing & Verification

- [x] `python -m pytest -q` → `20 passed in 1.93s`
- [x] `npx tsc --noEmit` → Pass
- [x] Vite build → Pass
- [x] Backend harness → `54/56` assertions passed after expectation corrections
- [x] AI isolated harness → Pass
- [x] Live AI safety → Pass with UTF-8 I/O
- [x] Browser food E2E → Pass
- [ ] Browser flower E2E → **Not executed**
- [ ] Contract tests (OpenAPI vs `api.md` vs frontend) → **Missing**
- [ ] Concurrency tests → **Missing**
- [ ] Deployment smoke test → **Unverified**

### Deployment

- [ ] Deployment URL/config provided → **No**
- [ ] Clean local backend startup → **Broken**
- [ ] Environment variables documented via `.env.example` → **Missing**
- [ ] Secret manager/rotation in production → **Missing**
- [ ] Health/monitoring deployed → **Unverified**

### Repository Hygiene

- [ ] `README.md` merge-conflict markers resolved → **Open**
- [ ] `frontend/node_modules/` ignored → **Open**
- [ ] Unexpected `frontend/package-lock.json` modification reviewed → **Open**

## Definition of Done Status

**Not ready for submission or production.** Blocking categories: critical auth bypass, backend startup failure, in-memory persistence, unmounted/mock AI, missing documented endpoints, and unverified deployment.
