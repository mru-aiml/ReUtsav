# ReUtsav Recommended Action Plan

**Date:** 2026-12-19  
**Goal:** Convert the current ≈45% prototype into a secure, integrated, verifiable submission-ready application.  
**Constraint:** This plan does not authorize code changes. Estimates are planning ranges to be confirmed by each team lead.

## Guiding Principles

1. Fix critical security and startup blockers before feature work.
2. Make one source of truth for API contracts.
3. Replace mocks with real integrations only after backend routes and auth are trustworthy.
4. Treat every status transition and impact update as auditable data.
5. Do not claim deployment success without a live smoke test.

## Phase 0 — Stabilize and Triage (1–2 days)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Fix backend startup (`mangum` dependency or unused import) | Backend Lead | `uvicorn backend.app.main:app` starts with no stub |
| P0 | Remove raw user IDs as bearer credentials from the critical path | Security Lead + Backend Lead | `Bearer org_1` no longer authenticates |
| P0 | Resolve README merge-conflict markers | Backend Lead | Clean README, accurate setup instructions |
| P0 | Add `frontend/node_modules/` to `.gitignore`; review lockfile change | Frontend Lead | Clean `git status` aside from intended work |
| P1 | Create issue IDs in tracker and assign owners | Audit Owner/Leads | All critical/high issues assigned |

## Phase 1 — Security Foundation (3–5 days)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Signed expiring tokens or server sessions; login returns secure credential | Security Lead + Backend Lead | Token tampering/expiry tests pass |
| P0 | Argon2id/bcrypt password hashing; remove shared demo passwords from prod | Security Lead | Password audit and reset policy documented |
| P0 | Central auth dependency; role/ownership checks on all detail/mutation routes | Backend Lead | Authz matrix tests pass for every role |
| P1 | Move token/role out of `localStorage`; add CSP and CORS allowlist | Frontend Lead + Security Lead | Browser storage no longer holds bearer secret |
| P1 | Rate limiting/lockout on auth and mutation endpoints | Backend Lead + Security Lead | Abuse tests pass |
| P1 | Secret rotation policy, `.env.example`, CI secret scan | DevOps Lead + AI Lead | No secrets in repo; rotation documented |
| P2 | Fix login hint and accessibility contrast/target issues | Frontend Lead | Lighthouse a11y improved |

## Phase 2 — Backend & Data Integrity (4–7 days)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Replace in-memory `DB` with database + migrations | Backend Lead | Restart preserves data; migrations tested |
| P0 | Audit tables for review/request/impact transitions | Backend Lead | Every state change has actor/timestamp |
| P0 | Implement or remove documented-only endpoints | Backend Lead | API matrix has no mismatch |
| P1 | Align matching response with `api.md` | Backend Lead + Frontend Lead | Contract test passes |
| P1 | Document or replace `/requests/{id}/complete` | Backend Lead | Single documented completion flow |
| P1 | Add concurrency tests for request/accept/complete | QA Lead | No double-accept or impact drift |

## Phase 3 — AI Integration (4–7 days, after Phase 1/2 auth)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Mount AI router once; remove duplicate route | AI Lead + Backend Lead | `/api/v1/agent/*` reachable from app |
| P0 | Add `request.state.actor_context` producer | Backend Lead | AI routes receive verified actor |
| P0 | Initialize `app.state.reutsav_ai_services` adapters | AI Lead + Backend Lead | Tools call real services |
| P0 | Fix Strands stdout/encoding behavior | AI Lead | No cp1252 503; no reasoning printed to stdout |
| P1 | Replace frontend mock parser/matching with real API calls | Frontend Lead + AI Lead | Browser network shows `/api/v1/agent/*` calls |
| P1 | Re-run live safety probes through mounted routes | AI Lead + QA Lead | Certification/injection/grounding tests pass in app |

## Phase 4 — Frontend UX & Quality (3–5 days, parallel where safe)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Fix protected-route refresh/deep links | Frontend Lead | Refresh and direct URL stay authenticated |
| P0 | Reset cross-role state on identity change | Frontend Lead | No stale dashboard data |
| P1 | Fix “Find partners” 409 before eligibility message | Frontend Lead | Eligibility shown without failed request |
| P1 | Add `<main>` landmark, contrast fixes, larger targets | Frontend Lead | Lighthouse a11y ≥ 0.95 |
| P2 | Add meta description, robots.txt, canonical metadata | Frontend Lead | Lighthouse SEO improved |

## Phase 5 — Verification & Deployment (3–5 days)

| Priority | Action | Owner | Acceptance |
|---|---|---|---|
| P0 | Run full E2E for food and flower journeys | QA Lead | Both pass in browser, no stubs |
| P0 | Add contract tests (OpenAPI ↔ `api.md` ↔ frontend client) | QA Lead + Backend Lead | Drift detected in CI |
| P0 | Deployment smoke test with real URL | DevOps Lead | Health, login, create/approve/request/complete verified |
| P1 | Monitoring, logging, alerting, backup/restore | DevOps Lead + Backend Lead | Operational readiness documented |
| P1 | Final security regression pass | Security Lead | Critical/high issues closed or accepted |

## Top 10 Pre-Submission Blockers

| Rank | Issue | Owner | Why it blocks |
|---:|---|---|---|
| 1 | SEC-C01 raw user ID auth bypass | Security Lead + Backend Lead | Complete impersonation |
| 2 | BE-C01 backend startup fails (`mangum`) | Backend Lead | App cannot run normally |
| 3 | AI-C01 AI unmounted/no adapters/frontend mock | AI Lead + Backend Lead | Headline feature not real |
| 4 | DB-C01 in-memory DB | Backend Lead | No persistence or auditability |
| 5 | SEC-H01 unsalted SHA-256 + shared demo passwords | Security Lead | Credential compromise risk |
| 6 | SEC-H03 listing detail access gap | Backend Lead | Unreviewed/cross-owner data exposure |
| 7 | API-C01 missing documented endpoints | Backend Lead | Contract/integration failures |
| 8 | FE-01 protected-route refresh/deep links | Frontend Lead | Broken navigation on reload |
| 9 | FE-02 stale cross-role state | Frontend Lead | Wrong data shown to switched users |
| 10 | AI-H02 Strands stdout/cp1252 503 | AI Lead | Live AI fails in some environments |

## Approval Gate

No application code changes are included in this audit. Implementation should start only after explicit approval of the prioritized plan and owner assignments.
