# Demo Login UI Report — ReUtsav

Date: 2026-12-21
Task: restore easy demo-account access on the login page for hackathon judges and visitors.

---

## 1. Files modified

| File | Change |
|---|---|
| `frontend/src/pages/Auth.tsx` | Added the "Try Demo Accounts" section to the `Login` component (the only code file changed). `Register` and all shared components are untouched. |
| `audit/DEMO_LOGIN_UI_REPORT.md` | New — this report. |

No backend file, no auth/authorization/cookie/CSRF logic, no seed API, and no routing change was made.

## 2. What was added to the login page

- Heading **"Explore ReUtsav with Demo Accounts"** in a separated section directly below the login form.
- Three compact pill buttons — **Organizer Demo**, **NGO Demo**, **Recycler Demo** — in a responsive grid (1 column on mobile, 3 columns from `sm:` upward).
- Clicking a button **fills the email and password fields only** (`type="button"`, outside the `<form>`): the form is never auto-submitted; the visitor presses **Log in** themselves.
- The selected role is shown clearly: the active button gets a solid plum fill with `aria-pressed="true"`, and a green status line (`role="status"`) reads e.g. *"Organizer Demo selected (priya@example.com) — credentials filled. Press "Log in" to continue."*
- Manually editing either field clears the demo selection (the status line never lies), and picking a demo clears stale validation errors. Normal manual login is fully unchanged.
- Notes (exact required wording + the admin clarification):
  - "Demo accounts contain fictional sample data and are shared for evaluation."
  - "No admin demo account is available."
- Styling stays inside the existing palette: plum (`#6A1B9A`) outline buttons → solid plum when selected, forest-green (`#2E7D32`) status text, same rounded/`text-xs` language as the rest of the app; accessible via native buttons, `role="group"`, `aria-label`, `aria-pressed`, and `role="status"`.
- The credentials are defined once as `DEMO_PASSWORD` / `DEMO_LOGINS` constants at the top of the file, with a comment documenting the required match with the backend's `DEMO_SEED_PASSWORD`.

Demo accounts used (verified against `backend/app/demo_seed.py`):

| Button | Email | Role |
|---|---|---|
| Organizer Demo | `priya@example.com` | ORGANIZER |
| NGO Demo | `help@annapurna.org` | NGO |
| Recycler Demo | `hello@phool.in` | RECYCLER |

## 3. Backend verification (performed before implementation)

`backend/app/demo_seed.py` was inspected:

- **Emails match exactly** — `DEMO_ACCOUNTS` seeds `priya@example.com` (ORGANIZER), `help@annapurna.org` (NGO), `hello@phool.in` (RECYCLER). ✓
- **No ADMIN account** is created by the startup auto-seed (`DEMO_ADMIN_SPEC` is used only by the manual CLI script), consistent with the UI note. ✓
- **Password behavior** (`seed_demo_data`, lines ~470–472):
  ```python
  env_password = os.getenv("DEMO_SEED_PASSWORD", "").strip()
  generated_password = not env_password
  password = env_password or secrets.token_urlsafe(12)
  ```
  The accounts receive `DEMO_SEED_PASSWORD` when it is set; otherwise a **one-time random password** is generated and logged once to the server log. Passwords are stored only as Argon2id hashes.

## 4. ⚠️ Password mismatch analysis (important)

`ReUtsavDemo#2026` (the password the demo buttons autofill) is accepted by the backend **only if the running instance seeded the demo accounts while `DEMO_SEED_PASSWORD=ReUtsavDemo#2026` was set in its environment.**

Current knowledge:

- `DEMO_SEED_PASSWORD` is **not set in any local env file** on this machine (the root `.env` has no such key; `backend/.env` does not exist).
- The Render service's environment variables **cannot be inspected from this machine**, so the deployed instance's seeding state is unverified. The Render service config used for the demo deployment (documented in `audit/DEPLOYMENT_ENVIRONMENT_VARIABLES.md`) did **not** include `DEMO_SEED_PASSWORD` — if the service was deployed and seeded before it was added, the live demo accounts hold the one-time random password from the Render logs, and the demo buttons will fail with *"Invalid email or password"*.

**Per the task instruction, this report does not assume `ReUtsavDemo#2026` works on the current deployment.** To guarantee alignment:

1. **Free tier (ephemeral `/tmp` — the current setup):** set `DEMO_SEED_PASSWORD=ReUtsavDemo#2026` in the Render service's environment, then **redeploy**. Every redeploy starts from an empty `/tmp`, so startup seeding runs again and creates the demo accounts with exactly this password. The UI buttons will then work end-to-end. (The marker-based idempotency only skips re-seeding within an existing store; a fresh `/tmp` means a fresh seed.)
2. **Persistent-disk instance already seeded:** the `DEMO_SEED` marker will skip re-seeding, so adding the env var alone changes nothing. The store would have to be removed (requires shell/disk access) or the log-generated password kept — in which case the autofilled password will not match and visitors must type the logged password manually.
3. After any change, verify once: click **Organizer Demo** → **Log in** should reach the dashboard.

Note: the one-time-password WARNING appears in the Render logs only for the startup that actually created the accounts.

## 5. Verification results (all executed, 2026-12-21)

| Check | Command | Result |
|---|---|---|
| TypeScript | `npx tsc --noEmit` | **Exit 0** |
| Unit tests | `npm run test` (vitest run) | **11/11 passed** (2 test files), exit 0 |
| Production build | `npm run build` (`tsc && vite build`) | **Succeeded**, exit 0 |
| Bundle audit | grep `dist/assets/*.js` | Demo password, heading, and all three demo emails present; **no admin email present** |

Existing tests (`api.test.ts`, `authState.test.tsx`) do not render the Login page, so they are unaffected; they continue to verify cookie credentials, CSRF header behavior, and session hydration — all unchanged.

(Local-environment note: npm/Node temp dirs were redirected to D: because the C: drive remains nearly full — a known machine issue, not a code issue.)

## 6. Security notes

- The exposed credentials are **intentionally public, synthetic demo accounts only** (fictional names/emails, demo data marked "DEMO RECORD" in the backend seed). No real user password is exposed anywhere.
- No authentication bypass was added: demo buttons only prefill the standard login form; the normal `/auth/login` flow, session cookies, CSRF double-submit, and rate limiting apply unchanged.
- No new seed endpoints, no backend changes, no admin credential displayed (the UI explicitly states no admin demo account is available).
- The password constant lives in frontend source (public by design, like any client-side demo credential) and is documented to match the backend `DEMO_SEED_PASSWORD`.

## 7. Deployment reminder

For the demo buttons to work on the deployed site, the backend must be seeded with `DEMO_SEED_PASSWORD=ReUtsavDemo#2026` (see §4, option 1), and the frontend must be redeployed with this change. Nothing was committed, pushed, or deployed by this task.
