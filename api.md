# ReUtsav — API Specification

**Base path:** `/api/v1`  
**Transport:** HTTPS JSON REST  
**Timestamp format:** ISO 8601 UTC  
**Units:** quantity includes explicit unit; currency is INR unless otherwise specified.

## 1. Conventions

Success responses return JSON objects. Errors use a consistent structure:

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Quantity must be greater than zero",
    "requestId": "req_..."
  }
}
```

Use standard HTTP status codes: `200`, `201`, `204`, `400`, `401`, `403`, `404`, `409`, `422`, `429`, `500`.

Authenticated requests use:
`Authorization: Bearer <access-token>`

The backend must derive the current user and roles from verified credentials. Do not trust `organizerId`, `recipientId`, or role fields supplied by the browser.

## 2. Authentication and users

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Register account |
| POST | `/auth/login` | Authenticate |
| POST | `/auth/logout` | Revoke/clear session if supported |
| GET | `/users/me` | Current profile |
| PATCH | `/users/me` | Update allowed profile fields |
| GET | `/users/partners` | Browse verified partners |

Registration request:
```json
{
  "name": "Demo User",
  "email": "user@example.com",
  "password": "use-a-secure-password",
  "roles": ["ORGANIZER"],
  "city": "Pune"
}
```

Partner verification is admin-controlled; clients cannot set `VERIFIED`.

## 3. Weddings

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/weddings` | Create wedding |
| GET | `/weddings` | List current user's weddings |
| GET | `/weddings/{weddingId}` | Get wedding |
| PATCH | `/weddings/{weddingId}` | Update owned wedding |

Create request:
```json
{
  "eventName": "Demo Wedding",
  "eventDate": "2026-12-20",
  "venueName": "Demo Venue",
  "city": "Pune",
  "area": "Demo Area",
  "guestCount": 250
}
```

## 4. FoodLoop

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/food` | Create food listing |
| GET | `/food` | Browse eligible listings (role/access filtered) |
| GET | `/food/{foodId}` | Get listing |
| PATCH | `/food/{foodId}` | Update owned listing before reservation |
| POST | `/food/{foodId}/safety-review` | Authorized human review |

Create request:
```json
{
  "weddingId": "wed_demo_001",
  "foodName": "Vegetable pulao",
  "category": "RICE",
  "quantityAvailable": 12,
  "quantityUnit": "KG",
  "preparedAt": "2026-12-17T13:00:00Z",
  "storageDetails": "Describe actual time and temperature handling",
  "handlingDetails": "Describe whether food remained protected",
  "pickupDeadline": "2026-12-17T19:00:00Z",
  "recoveryMode": "DONATE",
  "city": "Pune"
}
```

New listing is created with `safetyStatus=PENDING_REVIEW`, regardless of any AI output.

Human review request:
```json
{
  "decision": "ELIGIBLE",
  "reason": "Reviewed according to the organization's approved checklist"
}
```
Only authorized reviewers may call this endpoint. The application should store reviewer ID, time, and reason. The API does not replace applicable food-safety rules or professional judgment.

## 5. FlowerLoop

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/flowers` | Create flower listing |
| GET | `/flowers` | Browse available listings |
| GET | `/flowers/{flowerId}` | Get listing |
| PATCH | `/flowers/{flowerId}` | Update owned listing |

Example:
```json
{
  "weddingId": "wed_demo_001",
  "flowerType": "Marigold",
  "quantityAvailable": 15,
  "quantityUnit": "KG",
  "condition": "GOOD",
  "contamination": ["WIRE", "PLASTIC"],
  "contaminationNotes": "Separate non-organic material before processing",
  "recoveryMode": "SELL",
  "askingPriceMinor": 20000,
  "currency": "INR",
  "pickupDeadline": "2026-12-17T22:00:00Z",
  "city": "Pune"
}
```

## 6. Matching

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/matching/food/{foodId}` | Get compatible verified food recipients |
| POST | `/matching/flowers/{flowerId}` | Get compatible verified flower partners |

Example response:
```json
{
  "success": true,
  "matches": [
    {
      "partnerId": "usr_demo_partner_01",
      "organizationName": "Illustrative Community Kitchen",
      "score": 86,
      "reasons": ["ACCEPTS_CATEGORY", "QUANTITY_FIT", "WITHIN_SERVICE_AREA"],
      "distanceKm": 4.2
    }
  ],
  "disclaimer": "Recommendations are not confirmed pickup commitments."
}
```
The values above are illustrative. Production responses must come from stored partner records and actual configured capabilities.

## 7. Recovery requests

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/requests` | Request a quantity |
| GET | `/requests` | List requests visible to current user |
| GET | `/requests/{requestId}` | Get request |
| PATCH | `/requests/{requestId}` | Allowed state transition |
| POST | `/requests/{requestId}/confirm-pickup` | Record party confirmation |
| POST | `/requests/{requestId}/complete` | Finalize after required confirmations |

Create request:
```json
{
  "listingId": "food_demo_001",
  "listingType": "FOOD",
  "requestedQuantity": 5,
  "quantityUnit": "KG",
  "offeredPriceMinor": 0,
  "currency": "INR"
}
```

The backend derives `recipientId` from the authenticated user. It must reject requests above remaining quantity and use conditional/transactional writes to prevent race conditions.

## 8. AI assistant

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/agent/chat` | Ask workflow questions |
| POST | `/agent/parse-listing` | Parse text into a draft |
| POST | `/agent/recommendations` | Explain backend-generated matches |

Parse request:
```json
{
  "listingType": "FLOWER",
  "text": "We have around 15 kg of marigold flowers after the wedding. Some plastic strings may be mixed in."
}
```

Response:
```json
{
  "success": true,
  "draft": {
    "flowerType": "Marigold",
    "quantityAvailable": 15,
    "quantityUnit": "KG",
    "contamination": ["PLASTIC", "UNKNOWN"],
    "missingFields": ["pickupDeadline", "city", "recoveryMode"]
  },
  "requiresUserConfirmation": true
}
```

Agent endpoints must not mutate records unless the user separately confirms through an authenticated, validated endpoint.

## 9. Impact

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/impact/me` | Current user's impact |
| GET | `/impact/platform` | Platform aggregate; admin/approved public summary |
| GET | `/impact/weddings/{weddingId}` | Wedding impact |

Only `COMPLETED` recovery records contribute. Donation and sale totals remain separate. Clearly label demo data and any derived estimates.

## 10. Pagination and filtering

List endpoints should support:
- `limit` (bounded, e.g. 1–50)
- opaque `nextToken`
- `city`
- `status`
- `category` / `flowerType`
- `pickupBefore`

Do not expose unrestricted table scans through public endpoints.

## 11. API versioning and contract ownership

- Keep all routes under `/api/v1`.
- Share Pydantic schemas and an OpenAPI document with frontend and AI teammates.
- Freeze enum names before parallel implementation.
- Use idempotency keys for request creation and completion actions.
