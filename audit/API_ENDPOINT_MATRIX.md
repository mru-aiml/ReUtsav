# ReUtsav API Endpoint Matrix

**Date:** 2026-12-19  
**Scope:** Backend implemented routes in `backend/app/main.py`, AI router in `app/api.py`, documented contract in `api.md`, and frontend usage in `frontend/src/context/DataContext.tsx` / `frontend/src/services/*`.  
**Method:** Static inspection plus in-memory harness execution, isolated AI harness, live Groq probes, and browser E2E.  
**Note:** No secret values are included. No application files were modified.

## Legend

- **Status:** `Implemented`, `Partial`, `Documented-only`, `Unmounted`, `Conflict`, `Mock`, `Unverified`
- **Auth:** `None`, `Bearer(raw user ID)`, `Actor header`, `Not enforced`
- **Verified:** `Harness`, `Browser`, `Unit`, `Live AI`, `Not verified`

## Backend Route Matrix (`backend/app/main.py`)

All paths below are mounted under `/api/v1` unless noted.

| Method | Path | Purpose | Status | Auth | Request / Response | Verified | Issues |
|---|---|---|---|---|---|---|---|
| `GET` | `/health` | Liveness | Implemented | None | `200 {"status":"ok"}` | Harness | None |
| `POST` | `/auth/login` | Email/password login | Implemented | None | Body: `email, password`; returns `access_token`, `user` | Harness | Shared demo password; raw ID token issued (SEC-H01, SEC-C01) |
| `GET` | `/users/me` | Current identity | Implemented | Bearer(raw user ID) | Returns user profile | Harness | Accepts raw `org_1` as bearer (SEC-C01) |
| `GET` | `/users` | User directory | Implemented | Bearer(raw user ID) | Returns all users | Harness | Exposes directory; no field minimization |
| `POST` | `/weddings` | Create wedding | Implemented | Organizer role check via bearer | Body: `name, date, venue, guest_count`; returns wedding | Harness, Browser | Role check bypassable via raw ID |
| `GET` | `/weddings` | List weddings | Implemented | Bearer(raw user ID) | Returns weddings | Harness | Broad visibility |
| `GET` | `/weddings/{id}` | Wedding detail | Implemented | Bearer(raw user ID) | Returns wedding | Harness | No ownership scoping |
| `POST` | `/food-listings` | Create food listing | Implemented | Organizer role check | Body: `wedding_id, quantity_kg, food_type, ...`; returns listing `pending_review` | Harness, Browser | Role check bypassable; no upload verification |
| `GET` | `/food-listings` | List food listings | Implemented | Bearer(raw user ID) | Returns listings | Harness, Browser | No role-based filtering |
| `GET` | `/food-listings/{id}` | Food listing detail | Implemented | Bearer(raw user ID) | Full record | Harness | Exposes unreviewed records (SEC-H03) |
| `POST` | `/food-listings/{id}/review` | Approve/reject listing | Implemented | Admin role check | Body: `action, note`; updates status | Harness, Browser | Role check bypassable via raw admin ID |
| `POST` | `/flower-listings` | Create flower listing | Implemented | Organizer role check | Returns `available` listing | Harness | Role check bypassable |
| `GET` | `/flower-listings` | List flower listings | Implemented | Bearer(raw user ID) | Returns listings | Harness | No role-based filtering |
| `GET` | `/flower-listings/{id}` | Flower listing detail | Implemented | Bearer(raw user ID) | Full record | Harness | Cross-owner detail exposure |
| `POST` | `/requests` | Create NGO request | Implemented | NGO/organizer/courier role check | Body: `listing_id, listing_type, quantity, ...`; returns request | Harness, Browser | Role check bypassable; no stock race handling |
| `GET` | `/requests` | List requests | Implemented | Bearer(raw user ID) | Returns requests | Harness, Browser | No relationship filtering |
| `GET` | `/requests/{id}` | Request detail | Documented-only | — | — | Not verified | Missing from implementation |
| `POST` | `/requests/{id}/accept` | Organizer accepts request | Implemented | Organizer role check | Returns accepted request with pickup metadata | Harness, Browser | Role check bypassable |
| `POST` | `/requests/{id}/confirm-pickup` | Courier/NGO confirms pickup | Documented-only | — | — | Not verified | Missing; browser E2E used `complete` instead |
| `POST` | `/requests/{id}/complete` | Two-party completion | Implemented | Bearer(raw user ID) | Body: `party`; marks `completed_by` | Harness, Browser | Not in `api.md`; no signed confirmation |
| `POST` | `/requests/{id}/cancel` | Cancel request | Implemented | Bearer(raw user ID) | Updates status | Harness | Contract unclear |
| `GET` | `/impact/summary` | Global impact summary | Implemented | Bearer(raw user ID) | Aggregated stats | Harness, Browser | No cache/authz policy |
| `GET` | `/impact/me` | Personal impact | Documented-only | — | — | Not verified | Missing from implementation |
| `GET` | `/impact/weddings/{id}` | Wedding impact | Documented-only | — | — | Not verified | Missing from implementation |
| `POST` | `/auth/logout` | Logout | Documented-only | — | — | Not verified | Missing; client clears localStorage only |
| `PATCH` | `/users/me` | Update profile | Documented-only | — | — | Not verified | Missing |
| `PATCH` | `/food-listings/{id}` | Update listing | Documented-only | — | — | Not verified | Missing |
| `PATCH` | `/flower-listings/{id}` | Update listing | Documented-only | — | — | Not verified | Missing |
| `POST` | `/agent/parse-listing` | AI parse | Documented via `api.md` / AI router | — | — | Isolated AI only | Duplicate route in `app/api.py`; backend not mounted |
| `POST` | `/agent/chat` | AI chat | Documented via `api.md` / AI router | — | — | Live AI only | Same duplicate/unmounted issue |

## AI Router Matrix (`app/api.py` — currently unmounted)

| Method | Path | Purpose | Status | Auth | Verified | Issues |
|---|---|---|---|---|---|---|
| `POST` | `/api/v1/agent/parse-listing` | Parse free-form listing text into structured fields | Implemented but unmounted; duplicate path with backend file | Actor header expected | Isolated harness pass | No production route; no frontend call; duplicate route name |
| `POST` | `/api/v1/agent/chat` | Conversational assistant with tool calls | Implemented but unmounted | Actor header expected | Live Groq pass with UTF-8 I/O | No mounted route; stdout/encoding caused 503 before fix; no real service adapters |
| `GET` | `/api/v1/agent/health` | AI health | Not found in implementation | — | Not verified | Documented only if assumed from spec |

## Frontend Consumption Matrix

| Frontend Call | Backend Endpoint | Verified | Notes |
|---|---|---|---|
| `login()` | `POST /auth/login` | Browser, Harness | Stores raw token in localStorage |
| `fetchDashboard()` | `GET /weddings`, `/food-listings`, `/requests`, `/impact/summary` | Browser | Refresh behavior used in E2E |
| `createWedding()` | `POST /weddings` | Browser, Harness | — |
| `createFoodListing()` | `POST /food-listings` | Browser, Harness | — |
| `reviewListing()` | `POST /food-listings/{id}/review` | Browser, Harness | — |
| `createRequest()` | `POST /requests` | Browser, Harness | — |
| `acceptRequest()` | `POST /requests/{id}/accept` | Browser, Harness | — |
| `completeRequest()` | `POST /requests/{id}/complete` | Browser, Harness | Implemented but undocumented |
| `getImpact()` | `GET /impact/summary` | Browser, Harness | — |
| `matchPartners()` | `POST /matching/partners` or equivalent | Browser | Returns 409 before eligibility message; not in backend matrix |
| `Assistant.parse()` | Local function | Browser | No backend call |
| `services/matching.ts` | Local function | Browser | No backend call |
| `/api/v1/agent/*` | None | Browser | Zero calls observed |

## Contract Drift

| Topic | `api.md` Expectation | Implementation | Impact |
|---|---|---|---|
| Auth | Bearer token semantics | Raw user ID accepted | Critical bypass |
| Logout/profile/listing patches/request detail/confirm-pickup/impact routes | Documented | Missing | Integration failures |
| Completion | Not clearly documented | `/requests/{id}/complete` with `party` | Undocumented contract used by frontend |
| Matching response | Documented shape | Different shape | Frontend follows implementation, not spec |
| AI routes | Documented | Unmounted and duplicated | AI unavailable in app |
| Actor context | `request.state.actor_context` expected | No producer | AI auth cannot be enforced |

## Test Summary

| Suite / Probe | Result |
|---|---|
| `python -m pytest -q` | `20 passed in 1.93s` |
| Backend API harness | `54/56` assertions passed after correcting harness expectations |
| AI isolated harness | Parser, tools, routes, rate limit, auth tests passed |
| Live Groq safety harness | Refused food certification, prompt injection, ungrounded claims; required UTF-8 I/O |
| Browser E2E | Full food journey passed using stubbed backend launcher |
| Flower journey | API harness only; browser not exercised |
| TypeScript | `npx tsc --noEmit` passed |
| Vite production build | Passed; `229.18 kB` JS / `71.29 kB` gzip, `18.82 kB` CSS / `4.22 kB` gzip |

## Endpoint-Level Recommendations

1. Mount one AI router and remove duplicate `/api/v1/agent/parse-listing`.
2. Define a single OpenAPI source of truth and generate client types from it.
3. Implement or remove all documented-only endpoints.
4. Replace raw bearer IDs with signed/session credentials.
5. Add role/ownership dependents to every detail and mutation endpoint.
6. Add contract tests that compare `api.md`/OpenAPI to frontend usage and backend routes.
7. Document `/requests/{id}/complete` or replace it with the documented confirm-pickup flow.
