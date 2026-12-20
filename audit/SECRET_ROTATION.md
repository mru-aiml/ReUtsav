# ReUtsav — Secret Rotation and Local Secret Handling

**Phase:** 1 (Security Foundation)  
**Scope:** Environment-based secrets, `.env` hygiene, and rotation procedure.

## Secret handling rules

- All secrets are read from environment variables (or a local `.env` loaded by
  `python-dotenv`). `.env` is ignored by Git; only `.env.example` is committed.
- `.env.example` contains **placeholders only**. Never commit a real key, token,
  password, session identifier or database credential.
- The browser bundle contains no secrets. `VITE_*` variables are public by design;
  only `VITE_API_BASE_URL` (a URL) is used.
- The session cookie is `HttpOnly` and never readable by JavaScript. The
  `ru_csrf` cookie is intentionally readable for double-submit CSRF.
- Passwords, session tokens and CSRF tokens are never logged.

## Rotation procedure

1. **Prepare the replacement.** Generate a new credential in the provider
   console (for example a new Groq API key). Where supported, keep old and new
   credentials valid briefly so traffic can switch without downtime.
2. **Update the secret store.** Set the new value in the deployment environment
   or secret manager and in the local `.env` — never in Git. Relevant variables:
   `GROQ_API_KEY`, `GROQ_MODEL_ID`, and any future signing/database credentials.
3. **Restart the service.** Configuration is read at process start; a restart is
   required for the new value to take effect.
4. **Verify.** Confirm the service starts and the affected integration works.
   Do not print the secret to logs or shell output.
5. **Revoke the old credential.** Disable/delete the previous key once traffic
   has switched over.
6. **Record the rotation** in the deployment log with date and owner, but never
   the secret value.

### Rotating session material

- Session tokens are opaque random identifiers held server-side. Rotate them by
  invalidating existing sessions (clear `DB["sessions"]` / restart the service in
  this in-memory phase) and asking users to log in again.
- After a credential or session-store incident, revoke all sessions and require
  re-authentication; do not attempt to repair a token in place.

## Reporting a suspected secret leak

- Do not paste the value into an issue, chat or commit message.
- Rotate the credential first, then report the affected variable name and the
  file/blob identifier to the maintainer.

## Verification performed

- `git check-ignore -v .env` confirmed `.env` is excluded.
- A scan of tracked text files found no committed secret patterns; values were
  never printed. See `audit/PHASE_1_SECURITY_REPORT.md`.
