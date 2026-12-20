# Phase 4 Frontend Integration Report — ReUtsav

Date: 2026-12-20
Scope: Audit and complete the React/TypeScript frontend against the real Phase 2 FastAPI backend and the Phase 3 Strands + Groq listing assistant.

---

## 1. Objective and constraints honoured

The goal was to make every frontend surface talk to the **actual** backend, remove fabricated data, and confirm the product works end to end — without regressing earlier phases.

Preserved and unchanged:

- **Phase 1 security** — HttpOnly `ru_session` cookie, readable `ru_csrf` double-submit cookie, `X-CSRF-Token` on every mutation, no token in `sessionStorage`/URL/logs, cookie-based session hydration, fail-closed on 401.
- **Phase 2 backend** — no backend file was modified (confirmed by `git status`: only `frontend/**` changed).
- **Phase 3 AI** — the assistant still calls the live `POST /api/v1/agent/parse-listing` (Strands + Groq); no mock AI response, no auto-publish.
- Branding, visual identity and routing were not redesigned.
- No secrets exposed; no deployment started.

---

## 2. Files modified (all frontend)

| File | Change |
| --- | --- |
| `frontend/src/services/api.ts` | Added `query()` param builder and `apiWithMeta()` (returns body + headers + status); kept `api()` wrapper; removed the dead `delay()` mock helper. CSRF/cookie/error handling preserved. |
| `frontend/src/services/matching.ts` | Removed the local mock matcher; retained only the backend-owned `Match` contract type. |
| `frontend/src/types.ts` | Added `ImpactStats`, `NotificationItem`, and `ListingExtra` (raw editable listing attributes for the edit form). |
| `frontend/src/context/DataContext.tsx` | Rewired to real endpoints: `/impact/me`, `/impact/platform`, `/notifications`, paginated `/food`·`/flowers`·`/requests`·`/weddings` (`?limit=20` + `nextToken`), wedding edit/archive, listing edit/withdraw, request idempotency, `/confirm-pickup`, real match mapping, notification mark-read, `refreshPublic`. |
| `frontend/src/pages/Dashboard.tsx` | Real impact stats, wedding edit/archive, load-more pagination, updated accept/confirm flow. |
| `frontend/src/pages/Impact.tsx` | Uses authoritative `/impact/me` data only. |
| `frontend/src/pages/Landing.tsx` | Uses `/impact/platform` data; removed "illustrative" stats and fake partner cards. |
| `frontend/src/pages/Loop.tsx` | Added inline **Edit** and **Withdraw** UI for owners; added a fix for the wedding-select stale-init race (see §6). |
| `frontend/src/components/Layout.tsx` | Replaced fabricated notification-bell data with real `/notifications` + `markNotificationRead()`, unread badge, relative timestamps. |
| `frontend/src/pages/Auth.tsx` | Aligned password rules with the backend (register min 8, login non-empty) and corrected the demo-password hint. |
| `frontend/src/context/__tests__/authState.test.tsx` | Updated fetch mocks for the new query-string paths and `/impact/*`, `/notifications` endpoints. |

No backend files, no `app/` (Phase 3 AI package) files, and no configuration/secrets were touched.

---

## 3. Mock / fabricated data removed

- **Dashboard & Impact** — hardcoded recovery counts replaced with `/impact/me`.
- **Landing** — "illustrative" impact numbers and fake partner cards replaced with `/impact/platform`; the partner section now shows only the authoritative verified-partner count.
- **Notification bell** — the bell previously invented notes from the local request list; it now renders real `/notifications` items with server-provided titles, messages and timestamps.
- **Matching** — the local `matchListing()` mock was deleted; matches come from `POST /matching/{food|flowers}/{id}`.
- **API client** — the artificial `delay()` latency simulator was removed.
- **AI** — confirmed there is no hardcoded AI response anywhere in `frontend/src`; the only `sessionStorage` key is the transient AI draft handoff (`reutsav.ai.listingPrefill`), which is cleared immediately after use and never holds auth material.

---

## 4. API integration status (frontend → backend)

Verified against the live FastAPI app (OpenAPI surface) and exercised in the browser:

| Area | Frontend call | Backend route | Status |
| --- | --- | --- | --- |
| Session | `GET /users/me` | `GET /users/me` | ✅ cookie hydration |
| Login / Logout | `POST /auth/login`, `POST /auth/logout` | same | ✅ sets/clears `ru_session` + `ru_csrf` |
| Register | `POST /auth/register` | same | ✅ password min 8 enforced both sides |
| Listings | `GET /food?limit=20`, `GET /flowers?limit=20` | same | ✅ paginated (`nextToken`) |
| Create listing | `POST /food`, `POST /flowers` | same | ✅ 201 |
| Edit listing | `PATCH /food/{id}`, `PATCH /flowers/{id}` | same | ✅ 200 (routes by listing type) |
| Withdraw listing | `DELETE /food/{id}`, `DELETE /flowers/{id}` | same | ✅ 200 → `CANCELLED` |
| Safety review | `POST /food/{id}/safety-review` | same | ✅ admin only |
| Matching | `POST /matching/food/{id}`, `POST /matching/flowers/{id}` | same | ✅ ranked recommendations |
| Requests | `GET /requests?limit=20`, `POST /requests` | same | ✅ `Idempotency-Key` header sent |
| Request status | `PATCH /requests/{id}` | same | ✅ accept (with `pickupTime`) / reject |
| Confirm handover | `POST /requests/{id}/confirm-pickup` | same | ✅ used instead of the ambiguous `/complete` alias |
| Weddings | `GET/PATCH/DELETE /weddings/{id}` | same | ✅ edit + archive |
| Impact | `GET /impact/me`, `GET /impact/platform` | same | ✅ confirmed-completion only |
| Notifications | `GET /notifications`, `POST /notifications/mark-read?sortKey=` | same | ✅ unread badge + mark-read |
| Partners | `GET /users/partners`, `GET /users` (admin) | same | ✅ role-aware |

Contract notes:

- **Pagination** — list endpoints send `?limit=20` and follow `nextToken`; "Load more" appends subsequent pages.
- **Idempotency** — `POST /requests` includes a per-attempt `Idempotency-Key` (UUID) header; the backend honours it.
- **Confirm vs complete** — the UI uses `POST /requests/{id}/confirm-pickup`; both parties must confirm before the request becomes `COMPLETED`.
- **Errors** — `ApiError` carries `code`/`status`; a 401 on a non-auth call triggers `onUnauthorized`, which clears cached actor state (session-expiry handling).
- **Empty/network** — empty lists render explicit empty states; a network failure surfaces a readable "Cannot reach the server" message.

---

## 5. Features verified (browser end-to-end against the real backend)

- **Auth** — login as organizer/admin/NGO, logout, session hydration from cookies, role-specific dashboards, protected-route redirect, repeated account switching, CSRF header on mutations.
- **Dashboard** — real user/wedding/listing/request data, real impact tiles, wedding create/edit/archive, request accept/reject, confirm collection.
- **FoodLoop** — created "Paneer Biryani" (25 kg → edited to 20 kg), saw it listed with `AVAILABLE` + safety `Pending review`, admin marked it `ELIGIBLE`, NGO requested 10 kg, organizer accepted with a pickup time, both sides confirmed → `COMPLETED`.
- **FlowerLoop** — created a Marigold listing (contamination shown as "contamination none"), exercised Withdraw (→ `Cancelled`, edit/withdraw buttons correctly hidden).
- **AI assistant** — one mixed description produced two editable drafts (food + flower); missing fields highlighted; safety disclaimers present; "Continue in FoodLoop/FlowerLoop" handed the draft to the prefilled form; `sessionStorage` empty before and after (no secrets).
- **Matching** — `POST /matching/flowers/{id}` returned a ranked recycler ("Phool Upcycle Co.", score 92) with reason codes.
- **Notifications** — real events ("New recovery request", "Food review: Eligible") with unread badge; clicking marks read and the badge decremented 2 → 1.
- **Impact** — after the confirmed completion, `/impact/platform` reported `foodKg=10`, `completedCount=1`, `foodCollections=1`, `donations=1` — counting only the confirmed completion.

---

## 6. Bugs found and fixed during the audit

1. **Wedding-select stale init (real bug).** On a hard refresh or direct navigation to `/app/food` or `/app/flowers`, `NewListing` mounted before the wedding list finished loading, so `weddingId` was seeded empty while the `<select>` visually showed the first option. Submitting then failed with "Register a wedding first". Fixed with an effect that adopts the first wedding once it loads (`frontend/src/pages/Loop.tsx`).
2. **Auth password rules mismatched the backend.** Registration allowed 6 characters (backend requires 8) and login imposed a 6-char client rule the backend does not. Aligned: register min 8, login requires non-empty. Verified live: short password → 422, valid → 201.
3. **Demo-password hint was wrong.** The login page pointed to the README's `demo1234`, but the dev seed uses `DemoPass#1234`. Corrected the hint (see §7 and Remaining Issues for the README discrepancy).
4. **Test mocks drifted** from the new query-string endpoints; updated so the auth-state suite exercises the real call shapes.

---

## 7. UI/UX quality observations

- Navigation, responsive layout, loading indicators, empty states and toast feedback are intact and consistent with the existing ReUtsav branding.
- The notification bell now has an accessible label that includes the unread count and an `aria-expanded` state.
- Edit/Withdraw are only offered for `AVAILABLE` listings, matching the backend's rules (withdrawal is blocked once any quantity is reserved; completed/withdrawn listings are not editable).
- Food safety is never implied by the UI: food shows a `Pending review`/`Eligible` badge and the assistant shows an explicit human-review disclaimer.
- Minor: the demo seed password is displayed on the login page. This is a **development-only** seed credential (production enforces `ALLOW_DEMO_SEED=false`, so demo accounts do not exist in production). It is documented here for transparency; see Remaining Issues for the README consistency fix.

---

## 8. Submission readiness

The frontend is integration-complete against the real backend for every Phase 4 requirement: authentication, dashboards, FoodLoop, FlowerLoop, the AI assistant, notifications, impact and pagination all run on live endpoints with correct auth/CSRF, idempotency and error handling. TypeScript compiles, the production build succeeds, unit tests pass, and the full create→review→request→accept→confirm→impact lifecycle was demonstrated in a real browser against the real backend.

Remaining items are backend/environment-level (a moto concurrency-test artifact, dev-store stability, and documentation consistency) and are detailed in `PHASE_4_REMAINING_ISSUES.md`. None block frontend submission. Deployment was **not** started, per instructions.
