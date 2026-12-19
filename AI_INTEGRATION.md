# ReUtsav AI integration contract

## API routes

Mount `app.api.router` in the existing FastAPI application. It exposes:

- `POST /api/v1/agent/chat` with `{ "message": "..." }`.
- `POST /api/v1/agent/parse-listing` with `{ "listingType": "FOOD" | "FLOWER", "text": "..." }`. `listingType` may be omitted for mixed descriptions.
- `POST /api/v1/agent/recommendations` with `{ "listingId": "...", "listingType": "FOOD" | "FLOWER" }`.

Success responses use `{ "success": true, "message": ..., "draft": ..., "matches": ..., "requiresUserConfirmation": ... }`. Errors use FastAPI's `detail` object with `code` and `message`; the host application should wrap these in the common API error envelope defined in `api.md` if it has a global exception handler. The routes are read-only and never publish a listing, approve food, or mutate requests.

## Authentication

Before including these routes, configure verified-token middleware or dependencies to set `request.state.actor_context` to `app.agents.context.ActorContext(user_id, frozenset(roles))`. Do not build this object from request JSON or model output. The backend functions below must independently enforce ownership and roles. This repository does not implement identity validation.

## Backend adapters

Set `app.state.reutsav_ai_services` to a mapping with these callable signatures:

```python
{
  "find_food_matches": callable(food_id: str, actor: ActorContext) -> list[dict],
  "find_flower_matches": callable(flower_id: str, actor: ActorContext) -> list[dict],
  "get_request_status": callable(request_id: str, actor: ActorContext) -> dict | None,
}
```

Food matching must return only actual verified/active compatible partners and must enforce human `ELIGIBLE` status, quantity, location and time rules. Flower matching must enforce partner capability, contamination, quantity, location and time constraints. Request lookup must return records only when the actor is an authorized participant or administrator. Services own all filtering and authorization; these adapters add no database layer and do not invent demo records. A missing adapter causes a safe unavailable response or removes that tool from the agent.

No `find_*_matches` or `get_request_status` backend implementation exists in this repository, so these are integration dependencies for the Backend Lead. The existing API contract uses `/agent/*` in its route table while the implementation request specifies `/api/v1/agent/*`; the router follows the versioned path from the implementation request and the base path in `api.md`.

## Listing fields and safety

Parser values are user-stated facts only. Unknown values remain null and appear in `missingFields`; ambiguous quantities trigger clarification. Weight conversions support grams and pounds to kilograms. The result is an editable draft requiring user confirmation. Food guidance is sourced from `foodsafety.md`: the AI never establishes safety or eligibility. Donation and sale remain separate recovery modes.
