# Frontend Audit — ReUtsav

**Scope:** every route, page, component, context, form, and service in `frontend/`.
**Method:** static inspection + real browser sessions against a locally running backend and Vite dev server. No frontend files were modified.

---

## 1. Stack and structure

- React 18.3.1, TypeScript, Vite 5.4.21, Tailwind CSS 3.4.19, React Router 6.30.6, lucide-react.
- Entry: `src/main.tsx` wraps everything in `React.StrictMode` → **all data fetches run twice in development**.
- Routes (`src/App.tsx`): `/`, `/login`, `/register`, `/app` (index dashboard), `/app/food`, `/app/flowers`, `/app/assistant`, `/app/impact`, `*` → landing.
- State: `AuthContext` (current user) + `DataContext` (users, weddings, listings, requests, toast, actions).
- API layer: `src/services/api.ts` (fetch wrapper, token in `sessionStorage`, `delay()` helper).
- Mock layer: `src/services/matching.ts` and `Assistant.parse()`.

---

## 2. Page / feature matrix

| Page / feature | Status | Evidence |
|---|---|---|
| Landing (`/`) | **Partially functional** | Static sections render; partner cards and impact stats are empty for anonymous users because `/users/partners` requires auth. Lighthouse found no `<main>` landmark. |
| Login | **Fully functional** | Browser login as organizer, admin, NGO succeeded; API returned 200; navigated to `/app`. |
| Registration | **Functional (API-verified)** | `POST /auth/register` verified (success + 409 duplicate + 422 invalid). UI form inspected, not clicked. |
| Logout | **Fully functional** | Browser click cleared `ru_token` from `sessionStorage` and navigated to `/`. |
| Organizer dashboard | **Fully functional** | Wedding registration, stats, recent listings, request review rendered and updated after actions. |
| Wedding registration form | **Fully functional** | Created "Audit UI Wedding" in browser; persisted via API. |
| Food listing creation | **Fully functional** | Created "UI Surplus Rice" in browser; POST `/api/v1/food` returned 200; appeared in list. |
| Flower listing creation | **Implemented, not browser-tested** | Form wired to `POST /flowers`; API path verified separately. |
| Listing browse/filter/search | **Partially functional** | Client-side only; no server-side pagination or category/status query params. |
| Find partners (Loop rows) | **Functional with bug** | Real backend matching returned verified NGO after admin approval. Button issues a matching POST even when food is unreviewed → 409 and error toast before showing the eligibility message. |
| Recipient discovery | **Functional** | `/users/partners` used in admin/landing contexts. |
| Recovery request creation | **Fully functional** | NGO browser flow created a request (POST 200) and UI changed to "Requested". |
| Request status tracking | **Fully functional** | Badge states Pending → Accepted → Completed observed in both dashboards. |
| Pickup scheduling | **Fully functional** | `datetime-local` accepted; organizer PATCH returned 200 and pickup displayed. |
| Two-party completion | **Fully functional** | Both `window.confirm` flows executed; status became Completed on both sides. |
| Notifications | **UI-only derivative** | Bell dropdown is computed from local request state; no notification service, persistence, or read state. |
| AI assistant | **UI-only / mock** | Browser network log showed **zero** `/api/v1/agent/*` calls. Drafts come from `Assistant.parse()`; "Find recyclers" uses `matchListing()` from `services/matching.ts` with local users. |
| Impact page | **Partially functional** | Computes totals from local `requests`; does not call `/impact/*`. Stats updated after completion. |
| Photo upload | **UI-only** | `URL.createObjectURL` preview only; nothing sent to backend; no validation of type/size beyond `accept`. |
| Profile management | **Missing** | No profile route or edit form. |
| Listing detail page | **Missing** | No dedicated route; details shown inline in cards. |
| Separate request-management page | **Missing** | Requests handled inside dashboards. |
| Multi-step listing form | **Missing** | Single dense grid form. |
| Loading / empty / error states | **Implemented** | `Loading…`, `Empty`, `role="alert"` banner, toast with `role="status"`, `Btn busy` spinner. |
| Accessibility | **Partial** | Focus-visible outline, labels wrapping inputs, alt text, aria-labels on icon buttons; Lighthouse details below. |

---

## 3. UI/UX observations

### Branding and consistency
- Consistent palette (`forest`, `plum`, `marigold`, `rose`, `cream`) via Tailwind config, serif headings, rounded cards, `pop` animation with reduced-motion override.
- Reusable `Btn`, `Card`, `Field`, `Stat`, `Badge`, `Empty`, `Logo` in `components/ui.tsx`.
- Responsive utility classes (`sm:`, `md:`, `lg:`, `xl:`) present throughout; mobile nav drawer implemented. Visual responsive verification was not possible because the browser window could not be made visible for screenshots.

### Accessibility (Lighthouse on landing page)
| Metric | Score |
|---|---:|
| Accessibility | 0.90 |
| Best Practices | 1.00 |
| SEO | 0.67 |

Failed audits: `color-contrast`, `landmark-one-main` (landing has no `<main>`), `target-size`, `meta-description`, `robots-txt`.
Keyboard navigation is broadly supported by native elements; no custom key handlers or focus traps exist. No modal dialogs are implemented (only native `window.confirm`).

### Console / network
- No React runtime errors observed.
- Warnings: React Router v7 future-flag notices (2).
- Console shows a 409 from the premature matching POST and a CORS/`ERR_FAILED` pair when the backend was intentionally stopped.
- React StrictMode doubles all `DataContext.refresh()` fetches in development (observed 2× `/food`, `/flowers`, `/requests`, `/users/partners`, `/weddings`).

---

## 4. Functional defects found in browser

| ID | Defect | Reproduction | Impact |
|---|---|---|---|
| FE-01 | Protected-route refresh/deep link redirects to login | With a valid `ru_token`, navigate directly to `/app/food` → lands on `/login`. `Layout` renders `<Navigate to="/login">` before `AuthContext` finishes `/users/me`. | Users lose their place on refresh; breaks shared links. |
| FE-02 | Cross-role state is stale | Admin marks food ELIGIBLE; organizer tab still shows "Pending" and refuses matches until an unrelated action calls `refresh()`. | Confusing demo; wrong decisions. |
| FE-03 | Matching POST before eligibility check | Click "Find partners" on a PENDING listing → `POST /matching/food/{id}` returns 409. | Wasted request, error toast, poor UX. |
| FE-04 | Misleading demo hint | Login page says "any password of 6+ characters"; backend only accepts `demo1234` for seeded accounts. | Failed logins. |
| FE-05 | Assistant is a mock | Enter text and submit; no `/agent/*` request; "Find recyclers" scores locally. | AI feature is not real. |
| FE-06 | Photo not persisted | Select image; preview appears but no upload request and listing has no image after refresh. | Broken feature expectation. |
| FE-07 | Landing stats empty for anonymous users | `/users/partners` requires auth; stats show 0 before login. | Weak first impression. |

---

## 5. Frontend technical checks (actually executed)

| Command | Result |
|---|---|
| `npm ls --depth=0` | All declared dependencies installed; no missing peer errors. |
| `npx tsc --noEmit` | Pass, no output. |
| `npx vite build --outDir <temp> --emptyOutDir` | Pass — 1587 modules; `index.html` 0.60 kB; CSS 18.82 kB (4.22 kB gzip); JS 229.18 kB (71.29 kB gzip); built in 23.10 s. |
| Browser login → dashboard → wedding → listing → admin review → request → accept → dual confirm | Pass (see `INTEGRATION_TEST_REPORT.md`). |
| Backend stopped mid-session | Toast: "Cannot reach the server. Is the backend running on port 8000?" — graceful. |
| Lighthouse | Scores and failures listed above. |

No frontend test framework is configured (`package.json` has no `test` script); no frontend tests exist to run.

---

## 6. Contract observations (frontend ↔ backend)

- Working mappings in `DataContext.tsx`: `userId→id`, `quantityKg→qty`, `foodName/flowerType→title`, `safetyStatus→safety`, `requestedQuantityKg→qty`, `confirmedBy→confirmed`.
- Creation responses expose `foodId`/`flowerId`, while list responses expose `id`; `refresh()` normalises this correctly after each mutation.
- `recoveryMode=AFFORDABLE_SALE` is collapsed into the frontend's `SELL` display value.
- `fetchMatches()` correctly consumes the implemented `{recommendations:[…compatibilityScore…]}` shape, **not** the shape documented in `api.md`.
- No frontend code calls `/agent/chat`, `/agent/recommendations`, or the backend's placeholder `/agent/parse-listing`.

---

## 7. Verdict

**Frontend completion: 65%.** The demonstrated organizer/admin/partner flows are real and persisted. The assistant, recycler-finding inside the assistant, notifications, and photo upload are not real functionality. Two user-visible bugs (deep-link redirect, stale state) would be noticeable in a live demo.
