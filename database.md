# ReUtsav — Database Design

**Database:** Amazon DynamoDB  
**Billing mode:** On-demand for hackathon/demo workloads  
**Region:** Select a region after verifying service and Bedrock model availability. Mumbai (`ap-south-1`) may be a practical choice for an India pilot, but confirm model support before committing.

## 1. Data principles

- Use opaque UUID/ULID identifiers; do not encode personal data in keys.
- Store timestamps as ISO 8601 UTC strings.
- Store quantities as numeric values with an explicit unit (`KG`, `PORTION`, `ITEM`).
- Store money as integer paise or decimal-safe integer minor units plus currency (`INR`).
- Keep user identity and role claims server-controlled.
- Denormalize small display fields where it avoids expensive reads, but treat canonical records as the source of truth.
- Add `createdAt`, `updatedAt`, and version/audit metadata to mutable entities.
- Use TTL only for temporary records, never as the only lifecycle mechanism.

## 2. Tables

### 2.1 Users
**Partition key:** `userId`

| Attribute | Type | Notes |
|---|---|---|
| userId | String | PK |
| name | String | Display name |
| email | String | Normalized; unique via separate lookup/index strategy |
| phone | String | Private; access-controlled |
| roles | String Set/List | `ORGANIZER`, `NGO`, `RECYCLER`, `ADMIN` |
| organizationName | String | For partner profiles |
| city | String | Initial service area |
| serviceAreas | List | Areas/cities covered |
| location | Map | Optional approximate coordinates; restrict access |
| verificationStatus | String | `PENDING`, `VERIFIED`, `REJECTED` |
| verificationNotes | String | Admin-only |
| createdAt / updatedAt | String | UTC ISO 8601 |

Suggested GSI: `email-index` with normalized email as partition key, or a separate `UserEmailLookup` table to enforce uniqueness safely.

### 2.2 Weddings
**Partition key:** `weddingId`

Attributes: `organizerId`, `eventName`, `eventDate`, `venueName`, `city`, `area`, `guestCount`, `status`, `createdAt`, `updatedAt`.

GSI: `organizerId-createdAt-index` (`organizerId` PK, `createdAt` SK).

### 2.3 FoodListings
**Partition key:** `foodId`

Attributes:
- `weddingId`, `organizerId`
- `foodName`, `category`
- `quantityAvailable`, `quantityUnit`
- `preparedAt`, `storageDetails`, `handlingDetails`
- `pickupDeadline`, `city`, `area`, optional approximate `location`
- `recoveryMode`: `DONATE` or `AFFORDABLE_RECOVERY`
- `askingPriceMinor`, `currency`
- `safetyStatus`: `PENDING_REVIEW`, `ELIGIBLE`, `REJECTED`, `NEEDS_INFORMATION`, `EXPIRED`
- `reviewedBy`, `reviewedAt`, `reviewReason`
- `listingStatus`: `DRAFT`, `AVAILABLE`, `PARTIALLY_RESERVED`, `RESERVED`, `UNAVAILABLE`, `EXPIRED`, `CANCELLED`
- `imageKeys`, `createdAt`, `updatedAt`, `version`

GSI examples:
- `city-status-index`: `city` PK, `listingStatus#pickupDeadline` SK.
- `organizerId-createdAt-index`: organizer PK, createdAt SK.

### 2.4 FlowerListings
**Partition key:** `flowerId`

Attributes:
- `weddingId`, `organizerId`
- `flowerType`, `quantityAvailable`, `quantityUnit`
- `condition`: `GOOD`, `FAIR`, `WET`, `MIXED`, `UNKNOWN`
- `contamination`: list such as `PLASTIC`, `WIRE`, `FOAM`, `THREAD`, `OTHER`, `UNKNOWN`, `NONE`
- `contaminationNotes`
- `pickupDeadline`, `city`, `area`, optional approximate `location`
- `recoveryMode`: `DONATE` or `SELL`
- `askingPriceMinor`, `currency`
- `listingStatus`: `DRAFT`, `AVAILABLE`, `PARTIALLY_RESERVED`, `RESERVED`, `UNAVAILABLE`, `EXPIRED`, `CANCELLED`
- `imageKeys`, timestamps, `version`

GSI examples:
- `city-status-index`
- `organizerId-createdAt-index`

### 2.5 RecoveryRequests
**Partition key:** `requestId`

Attributes:
- `listingId`, `listingType` (`FOOD`/`FLOWER`)
- `organizerId`, `recipientId`
- `requestedQuantity`, `quantityUnit`
- `offeredPriceMinor`, `currency`
- `status`: `PENDING`, `ACCEPTED`, `REJECTED`, `PICKUP_SCHEDULED`, `COMPLETED`, `CANCELLED`, `DISPUTED`
- `pickupTime`, `organizerConfirmedAt`, `recipientConfirmedAt`
- `completedAt`, `createdAt`, `updatedAt`
- `idempotencyKey`, `version`

GSIs:
- `recipientId-status-index`
- `organizerId-status-index`
- `listingId-createdAt-index`

### 2.6 AuditEvents (recommended)
**Partition key:** `entityId`; **sort key:** `eventTime#eventId`

Attributes: `actorUserId`, `action`, `entityType`, `beforeSummary`, `afterSummary`, `reason`, `requestId`, `source`, `createdAt`.

Use for partner verification, food safety review, request state changes, admin actions, and completion confirmation. Avoid storing unnecessary sensitive payloads.

## 3. Entity relationships

- One User (organizer) can own many Weddings.
- One Wedding can have many FoodListings and FlowerListings.
- One listing can have many RecoveryRequests.
- One recipient can create many RecoveryRequests.
- A completed RecoveryRequest contributes to impact totals.

Use IDs rather than relational joins. For the hackathon, calculate impact by querying completed requests and summing confirmed quantities; for scale, maintain carefully updated aggregate records from idempotent completion events.

## 4. Request and quantity consistency

When creating a request:
1. Read listing and verify status, eligibility, deadline, and remaining quantity.
2. Validate recipient verification and capability.
3. Use a DynamoDB transaction/conditional update to reserve quantity and create request atomically.
4. Reject if available quantity changed or the request is duplicated.
5. Release reservation on rejection/cancellation according to a tested state transition.

Never rely on a frontend-only quantity check.

## 5. Index design caveats

DynamoDB GSIs must match actual access patterns. Avoid scans for ordinary user-facing queries. A GSI does not guarantee strongly consistent reads. For uniqueness, use a conditional write to a dedicated lookup item. Add pagination to list endpoints.

## 6. Example listing record

```json
{
  "foodId": "food_demo_001",
  "weddingId": "wed_demo_001",
  "organizerId": "usr_demo_001",
  "foodName": "Vegetable pulao",
  "category": "RICE",
  "quantityAvailable": 12,
  "quantityUnit": "KG",
  "preparedAt": "2026-12-17T13:00:00Z",
  "storageDetails": "Demo value; review required",
  "pickupDeadline": "2026-12-17T19:00:00Z",
  "city": "Pune",
  "recoveryMode": "DONATE",
  "safetyStatus": "PENDING_REVIEW",
  "listingStatus": "DRAFT"
}
```

This is illustrative data, not a claim of actual food availability or safety.
