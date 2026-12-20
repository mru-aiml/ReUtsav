# ReUtsav — Phase 2 Database Report

**Database Engine:** Amazon DynamoDB (`PAY_PER_REQUEST`, SSE enabled)  
**Schema Source of Truth:** `backend/app/database/schema.py` & `backend/template.yaml`  
**Local Dev/Test Store:** Atomic file-backed `LocalJsonStore` (`STORAGE_BACKEND=local_json`, strictly forbidden when `APP_ENV=production`)

---

## 1. Tables, Keys, Indexes, and TTL

All table names use `DYNAMODB_TABLE_PREFIX` (e.g. `reutsav-dev-`, `reutsav-prod-`).

| Table | Partition Key | Sort Key | GSIs | TTL |
|---|---|---|---|---|
| `Users` | `userId` (S) | — | `email-index` (PK: `email`) | — |
| `Organizations` | `organizationId` (S) | — | `type-verification-index` (PK: `organizationType`, SK: `verificationCitySort`); `ownerUserId-index` (PK: `ownerUserId`) | — |
| `Weddings` | `weddingId` (S) | — | `organizerId-createdAt-index` (PK: `organizerId`, SK: `createdAt`) | — |
| `FoodListings` | `foodId` (S) | — | `organizerId-createdAt-index` (`organizerId`, `createdAt`); `city-status-index` (`cityLower`, `statusDeadlineSort`); `safetyStatus-createdAt-index` (`safetyStatus`, `createdAt`) | — |
| `FlowerListings` | `flowerId` (S) | — | `organizerId-createdAt-index` (`organizerId`, `createdAt`); `city-status-index` (`cityLower`, `statusDeadlineSort`); `status-createdAt-index` (`listingStatus`, `createdAt`) | — |
| `RecoveryRequests` | `requestId` (S) | — | `organizerId-status-index` (`organizerId`, `statusCreatedSort`); `recipientId-status-index` (`recipientId`, `statusCreatedSort`); `listingId-createdAt-index` (`listingId`, `createdAt`); `status-completedAt-index` (`status`, `completedAtSort` — sparse) | — |
| `Sessions` | `sessionId` (S) | — | `tokenHash-index` (PK: `tokenHash`); `userId-index` (PK: `userId`) | `ttl` |
| `RateLimits` | `bucketKey` (S) | — | — | `ttl` |
| `AuditEvents` | `entityId` (S) | `sortKey` (`<ts>#<eventId>`) | `resourceType-timestamp-index` (`resourceType`, `sortKey`) | — |
| `Notifications` | `recipientUserId` (S) | `sortKey` (`<ts>#<notificationId>`) | — | — |
| `UniqueKeys` | `pk` (S) | — | — | `ttl` (idempotency keys) |

---

## 2. Access Patterns

| Access Pattern | Table / Index | Operation |
|---|---|---|
| Register user + org atomically with unique email | `UniqueKeys` + `Users` + `Organizations` | `TransactWriteItems` (`attribute_not_exists(pk)`) |
| Login by normalized email | `Users` (`email-index`) | `Query` (`Limit=1`) |
| Resolve session by opaque token hash | `Sessions` (`tokenHash-index`) | `Query` (`Limit=1`) |
| Revoke all sessions for a user | `Sessions` (`userId-index`) | `Query` + conditional `UpdateItem` |
| Discover/match verified NGOs or recyclers by city | `Organizations` (`type-verification-index`) | `Query` (`begins_with(VERIFIED#<city>#)`) |
| Organizer's weddings / food / flowers | `Weddings` / `FoodListings` / `FlowerListings` (`organizerId-createdAt-index`) | `Query` (descending, cursor paginated) |
| Partner eligible food feed | `FoodListings` (`safetyStatus-createdAt-index`) | `Query` (`safetyStatus=ELIGIBLE`) |
| Admin food safety review queue | `FoodListings` (`safetyStatus-createdAt-index`) | `Query` (`safetyStatus=PENDING_REVIEW` etc.) |
| Browse flowers by city/status | `FlowerListings` (`city-status-index` / `status-createdAt-index`) | `Query` |
| Reserve listing quantity + create request atomically | `UniqueKeys` + Listing + `RecoveryRequests` | `TransactWriteItems` (version & qty conditions) |
| Release reservation on reject/cancel | `RecoveryRequests` + Listing + `UniqueKeys` | `TransactWriteItems` |
| Dual confirmation → completion | `RecoveryRequests` + Listing + `UniqueKeys` | `TransactWriteItems` |
| Verified platform/organizer/wedding impact | `RecoveryRequests` (`status-completedAt-index` / `organizerId-status-index`) | `Query` (`status=COMPLETED`) |
| Fixed-window rate limiting | `RateLimits` | Atomic `UpdateItem` (`if_not_exists(count,0)+1`) |
| Audit log by entity or resource type | `AuditEvents` / `resourceType-timestamp-index` | `Query` (descending) |
| User notifications | `Notifications` | `Query` (descending) |

---

## 3. Concurrency & Integrity Guarantees

- **Email uniqueness:** `UniqueKeys` item `EMAIL#<normalized_email>` written conditionally inside `TransactWriteItems`.
- **Duplicate active request prevention:** `UniqueKeys` item `ACTIVEREC#<listingId>#<recipientId>` created atomically on request submission and deleted atomically on `REJECTED`, `CANCELLED`, or `COMPLETED`.
- **Idempotency keys:** Optional `Idempotency-Key` header (or body field) writes `IDEMPOTENCY#REQ_CREATE#<userId>#<key>` with 24h TTL.
- **No overbooking:** `ConditionExpression: #ver = :cver AND quantityAvailable >= :reqQty` verified inside `TransactWriteItems` (tested under 4-thread race against `moto` DynamoDB: exactly 1 of 4 succeeded with `201`).
- **Optimistic locking:** Every mutable entity carries `version` (incremented on every write with `ConditionExpression`).
- **Sparse GSI fix discovered in testing:** `completedAtSort` is omitted (`None`) until a request reaches `COMPLETED`, preventing DynamoDB empty-string GSI key rejections while keeping `status-completedAt-index` sparse.

---

## 4. Schema Provisioning (No SQL Migrations)

- **AWS CloudFormation / SAM:** `backend/template.yaml` defines all 11 tables, GSIs, TTL specs, SSE encryption, private S3 bucket, Lambda/Mangum, API Gateway HTTP API, CloudWatch logs, and least-privilege IAM policy.
- **Scripted init (AWS or DynamoDB Local):** `python backend/scripts/init_dynamodb.py` (idempotent; verified via `moto`: 11 created on run 1, 0 on run 2).
- **Optional dev seed:** `ALLOW_DEMO_SEED=true python backend/scripts/seed_dev.py` (refuses to run in production; hashes passwords with Argon2id).

---

## 5. Verification Status

- **Locally verified (`moto` `mock_aws` + real `boto3`):** All 11 tables, GSIs, TTL config, `TransactWriteItems`, `ConditionExpression`, signed cursor pagination, race-free concurrent reservation, 503 readiness failure when tables are absent.
- **Locally verified (`local_json`):** Atomic write-and-replace persistence across full FastAPI app restarts.
- **Unverified (requires AWS environment):** Live AWS DynamoDB deployment, IAM policy execution in Lambda, real DynamoDB TTL background sweeper timing, DynamoDB Local container.
