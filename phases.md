# ReUtsav — Implementation Phases

**Constraint:** 3-person team, 4-day hackathon. Prioritize one complete end-to-end workflow over many incomplete screens.

## Team ownership

| Owner | Responsibility |
|---|---|
| Member 1 — Frontend | React/Vite/Tailwind, responsive UI, API integration |
| Member 2 — Backend/AWS | FastAPI, DynamoDB, S3, API Gateway, Lambda, deployment |
| Member 3 — AI | Strands Agent, Bedrock, tool integration, matching support, AI tests |

All members agree on API contracts and status enums on Day 1. Integrate continuously; do not wait until the final day.

## Day 1 — Foundation and contracts

**Frontend**
- Create Vite React app and Tailwind setup.
- Implement theme tokens, typography, navigation, responsive layout.
- Build landing, login/register shell, dashboard shell.

**Backend/AWS**
- Create FastAPI project and health endpoint.
- Define Pydantic models and API contract.
- Create DynamoDB tables and IAM role/policies.
- Configure environment variables and local AWS credentials/profile safely.

**AI**
- Verify Bedrock model access in the chosen AWS region.
- Create a minimal Strands Agent proof of concept.
- Define tool input/output schemas and safety prompt.
- Agree with backend on tool interfaces.

**Exit criteria**
- All services run locally.
- `/health` works.
- Shared API contract and database fields are agreed.
- One Bedrock/Strands call works, or a documented deterministic fallback is ready.

## Day 2 — Core listings

**Frontend**
- Organizer wedding form.
- FoodLoop and FlowerLoop listing forms and cards.
- NGO and recycler browse screens.
- Mobile layout and form validation.

**Backend/AWS**
- Authentication/profile baseline.
- Wedding CRUD.
- Food and flower listing CRUD.
- S3 image upload using presigned URLs or a controlled upload endpoint.
- Human food-review endpoint and partner verification state.

**AI**
- Natural-language listing parser returning a draft only.
- Deterministic matching service interface.
- Test prompt injection and incomplete input behavior.

**Exit criteria**
- Organizer can create a wedding and submit food/flower listings.
- Food listings remain unavailable to recipients until human review.
- Partner verification is enforced server-side.

## Day 3 — Matching and requests

**Frontend**
- Connect API services.
- Render real listings and match recommendations.
- Request forms and request management timeline.
- AI assistant draft preview and explicit create confirmation.

**Backend/AWS**
- Partner discovery endpoints.
- Deterministic matching filters and scoring.
- Request create/accept/reject/cancel lifecycle.
- Conditional updates to prevent over-reserving quantity.
- Audit events for privileged and lifecycle changes.

**AI**
- Connect Strands tools to backend services.
- Explain matches using returned data only.
- Ensure agent cannot approve, certify, or complete transactions.
- Add timeouts and graceful fallback.

**Exit criteria**
- Verified NGO can request eligible food.
- Verified recycler can request compatible flowers.
- Organizer can accept/reject.
- No request can exceed available quantity.

## Day 4 — Impact, hardening, deployment, demo

**Frontend**
- Impact dashboard.
- Empty/error/loading states.
- Mobile testing at 360px and 390px; desktop regression.
- Fix navigation, validation, and accessibility issues.

**Backend/AWS**
- Complete deployment via AWS SAM or agreed deployment method.
- Configure API Gateway, Lambda/Mangum, DynamoDB, S3.
- CORS, logs, least-privilege IAM, budget alert.
- Run API and authorization tests.

**AI**
- End-to-end AI demo.
- Verify no fabricated partners/prices/availability.
- Confirm human confirmation before mutations.
- Prepare fallback demo path if Bedrock throttles or is unavailable.

**Exit criteria**
- Complete demo flow works on mobile and desktop.
- Impact counts only completed handovers.
- All demo records are labeled.
- No credentials in frontend bundle or Git repository.
- Team has a short demo script and backup recording/screenshots.

## MVP priority order

### P0 — Must work
1. Wedding registration.
2. Food listing with human review.
3. Flower listing with contamination fields.
4. Verified partner profiles.
5. Deterministic matching.
6. Request and approval lifecycle.
7. Confirmed collection and impact update.
8. Responsive UI and AWS deployment.

### P1 — Important if time allows
- Strands natural-language listing assistant.
- Match explanation.
- Image upload.
- Admin review screen.

### P2 — Defer
- Payments.
- WhatsApp/SMS.
- Route tracking.
- Automatic image classification.
- Voice interface.
- Pre-wedding planning and forecasting.
- Multi-city operations.

## Integration rules

- Freeze request/response schemas early.
- Keep a shared `.env.example`; never share actual secrets in source control.
- Frontend uses `VITE_API_BASE_URL`; no AWS secret keys in browser code.
- Backend exposes stable service functions for the agent; agent does not access tables directly.
- Merge small pull requests and run builds/tests after each integration.
- Keep a deterministic mock-data mode for demos, clearly labeled.
