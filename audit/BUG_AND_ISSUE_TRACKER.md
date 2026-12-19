# ReUtsav Bug and Issue Tracker

**Date:** 2026-12-19  
**Source:** Read-only technical audit across frontend, backend, AI, security, integration, and verification harnesses.  
**Status values:** `Open`, `Partial`, `Unverified`, `Resolved in harness only`  
**Note:** No application files were modified. Temp harnesses used stubs only to exercise real code where noted.

| ID | Component | Issue | Severity | Evidence | Fix | Owner | Status |
|---|---|---|---|---|---|---|---|
| SEC-C01 | Auth/Backend | Raw user IDs accepted as bearer tokens; `Bearer org_1` returned organizer identity | Critical | `GET /api/v1/users/me` → `200`, `priya@example.com` without login | Signed/session tokens with expiry; never treat user ID as credential | Security Lead + Backend Lead | Open |
| BE-C01 | Backend startup | `ModuleNotFoundError: No module named 'mangum'` blocks normal startup | Critical | Direct backend launch failed; stub required for harness | Pin/install `mangum` or remove unused import; verify clean boot | Backend Lead | Open |
| AI-C01 | AI integration | AI router unmounted; no actor context, no service adapters; frontend uses mock parser | Critical | `backend/app/main.py` lacks router include; browser network log has zero `/agent/*` calls | Mount router once, add auth middleware/adapters, wire frontend | AI Lead + Backend Lead | Open |
| DB-C01 | Data layer | In-memory `DB` loses all data on restart; no transactions/audit | High | Module-level dictionaries/lists in `backend/app/main.py` | Real database with migrations, transactions, audit tables | Backend Lead | Open |
| SEC-H01 | Auth/Backend | Unsalted SHA-256 passwords; shared `demo1234` seed | High | `hashlib.sha256` in `backend/app/main.py` | Argon2id/bcrypt with per-user salt; remove demo creds in prod | Security Lead | Open |
| AI-H02 | AI runtime | Strands stdout/cp1252 unicode error causes 503 without `PYTHONIOENCODING=utf-8` | High | Live Groq harness initially returned 503 until UTF-8 I/O | Disable reasoning stdout callback; enforce UTF-8 logs | AI Lead | Open |
| SEC-H03 | Backend authz | Listing detail endpoints expose full/unreviewed records to any authenticated user | High | `GET /food/{id}`, `/flowers/{id}` accessible cross-role | Role/ownership filters and field redaction | Backend Lead | Open |
| FE-01 | Frontend routing | Protected-route refresh/deep link redirects to `/login` | High | Browser E2E: refresh on dashboard route | Persist auth hydration before route guard; support deep links | Frontend Lead | Open |
| FE-02 | Frontend state | Cross-role login leaves stale dashboard state until reload | High | Browser E2E role switching without full reload | Clear/reset stores on auth identity change | Frontend Lead | Open |
| FE-05 | Frontend AI | Assistant and matching are local mocks, not backend AI | High | `Assistant.parse()`, `services/matching.ts`; no network call | Replace with real API calls after AI mount | Frontend Lead + AI Lead | Open |
| API-C01 | API contract | Documented endpoints missing: logout, PATCH profile/listings, request detail, confirm-pickup, impact routes | High | `api.md` vs `backend/app/main.py`; API matrix | Implement or remove from spec; add contract tests | Backend Lead | Open |
| SEC-H02 | Frontend security | Token and role stored in `localStorage` | High | `frontend/src/store/authStore.ts` | `HttpOnly`/`Secure`/`SameSite` cookies; CSP | Frontend Lead + Security Lead | Open |
| SEC-M01 | Backend CORS | CORS defaults allow all origins | Medium | No restrictive origin config observed | Explicit allowlist per environment | Backend Lead | Open |
| SEC-M02 | Backend abuse | No rate limiting/lockout on core API; AI only has in-memory limiter | Medium | `app/api.py` limiter; no core limiter | Per-user/IP limits and auth lockout | Backend Lead + Security Lead | Open |
| SEC-M03 | Secrets | Populated `.env` with live key; no rotation/validation policy | Medium | `.env` gitignored; values not disclosed | `.env.example`, secret manager, rotation docs, CI secret scan | DevOps Lead + AI Lead | Open |
| SEC-M04 | Auth UX | Login hint says any 6+ char password; backend requires exact demo passwords | Medium | Browser UI hint vs backend login | Align UX after password/session redesign | Frontend Lead | Open |
| AI-M01 | AI contract | Duplicate `/api/v1/agent/parse-listing` path between AI router and backend | Medium | Static route inspection | Single route registration; generate OpenAPI | AI Lead + Backend Lead | Open |
| FE-03 | Frontend matching | “Find partners” sends 409 matching POST before eligibility message | Medium | Browser network log | Pre-check eligibility client-side or adjust backend response | Frontend Lead | Open |
| FE-04 | Frontend accessibility/a11y | Lighthouse failures: color-contrast, single main landmark, target size | Medium | Lighthouse: Accessibility `0.90` | Fix contrast, add `<main>`, enlarge targets | Frontend Lead | Open |
| FE-06 | Frontend SEO | Lighthouse SEO `0.67`: missing meta description and robots.txt | Low/Medium | Lighthouse report | Add meta description, robots.txt, canonical URL | Frontend Lead | Open |
| BE-M01 | Backend contract | `/requests/{id}/complete` used but undocumented | Medium | API matrix; browser E2E | Document or replace with confirm-pickup flow | Backend Lead | Open |
| BE-M02 | Backend authz | Role checks bypassable via raw bearer IDs across create/review/accept routes | High | Static inspection + raw ID probe | Resolve identity from secure token first | Backend Lead + Security Lead | Open |
| TEST-GAP01 | Testing | Flower journey verified by API harness only, not browser | Medium | Integration test report | Add browser E2E for flower flow | QA Lead | Open |
| TEST-GAP02 | Testing | No deployment URL/config; deployment smoke test unverified | Medium | Integration test report | Provide target and run smoke tests | DevOps Lead | Unverified |
| REPO-01 | Repository hygiene | `README.md` contains committed merge-conflict markers | Low/Medium | `<<<<<<< HEAD`, `=======`, `>>>>>>> 231b7ae...` | Resolve README conflict content | Backend Lead | Open |
| REPO-02 | Git hygiene | `frontend/node_modules/` untracked and not in `.gitignore`; `package-lock.json` modified | Low | `git status` | Add ignore rule, review lockfile change | Frontend Lead | Open |

## Severity Counts

| Severity | Count |
|---|---:|
| Critical | 3 |
| High | 10 |
| Medium | 12 |
| Low/Low-Medium | 2 |

## Ownership Summary

| Owner | Primary Issues |
|---|---|
| Security Lead | SEC-C01, SEC-H01, SEC-H02, SEC-M01, SEC-M02, SEC-M03, SEC-M04 |
| Backend Lead | BE-C01, DB-C01, SEC-H03, API-C01, BE-M01, BE-M02, REPO-01 |
| AI Lead | AI-C01, AI-H02, AI-M01, SEC-M03 |
| Frontend Lead | FE-01, FE-02, FE-03, FE-04, FE-05, FE-06, SEC-H02, SEC-M04, REPO-02 |
| QA/DevOps Lead | TEST-GAP01, TEST-GAP02, SEC-M03 |
