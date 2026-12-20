# ReUtsav — Phase 2 Database Review

**Date:** 2026-12-20 · **HEAD:** `664c420` · Read-only audit (no application files modified)
**Companion:** `audit/PHASE_2_REVIEW_REPORT.md` (executive summary), `audit/PHASE_2_REMAINING_ISSUES.md`

Scope: verify the persistent database implementation against `database.md` and `architecture.md`, and against the teammate's `audit/PHASE_2_DATABASE_REPORT.md` claims.

---

## 1. Storage engines and configuration

| Component | File | Assessment |
|---|---|---|
| Storage factory | `backend/app/database/connection.py` | **Verified.** `DatabaseContainer` selects `dynamodb` (boto3 resource+client, retries, timeouts, optional `DYNAMODB_ENDPOINT_URL` for DynamoDB Local) or `local_json`. Hard `RuntimeError` if `local_json` is used with `APP_ENV=production` (line 33-34). Exposes 11 typed repositories + `tx`. Readiness check probes all 11 tables via `describe_table` and raises `DatabaseUnavailableError` (→ 503) when any is missing/not ACTIVE. |
| Configuration | `backend/app/core/config.py` | **Verified.** Pydantic settings; production guardrails validated at startup: `STORAGE_BACKEND=dynamodb` required, `CURSOR_SIGNING_SECRET` ≥ 24 chars and not the dev default, `COOKIE_SECURE=true` required, `ALLOW_DEMO_SEED` forbidden. Wildcard CORS rejected. All four guardrails are covered by `test_production_guardrails_reject_unsafe_config` (currently unrunnable — see §8). |
| DynamoDB schema | `backend/app/database/schema.py` | **Verified.** 11 tables (`Users`, `Organizations`, `Weddings`, `FoodListings`, `FlowerListings`, `RecoveryRequests`, `Sessions`, `RateLimits`, `AuditEvents`, `Notifications`, `UniqueKeys`), on-demand billing, GSIs, TTL attributes (`sessions.ttl`, `rate_limits.ttl`, `unique_keys.ttl`). Matches `backend/template.yaml` table-for-table and the teammate's report. |
| Provisioning | `backend/scripts/init_dynamodb.py` | **Verified by inspection.** Idempotent `create_table` + TTL enablement, prefix/endpoint aware (AWS or DynamoDB Local). Requires boto3 (missing in every installed environment). |
| Dev seed | `backend/scripts/seed_dev.py` | **Verified by inspection.** Refuses production/`ALLOW_DEMO_SEED=false`; Argon2id-hashes the demo password; idempotent via the email-lock transaction. Note: `backend/.local_data/reutsav_store.json` on disk is an **empty 160-byte skeleton** — the seed was never successfully run against the local store, so the README's documented demo accounts do not exist in the delivered local data. |

## 2. Persistence implementation

### 2.1 DynamoDB path (production)
`backend/app/database/repositories/dynamodb.py` — **real boto3 implementation, verified by inspection:**
- All reads are `GetItem` (consistent) or `Query` on PK/GSI. **Zero table scans** on user-facing paths. The only scan is `list_all_for_admin` (bounded `Limit`, admin-only user directory) — explicitly documented as a known limitation, consistent with the absence of a role GSI on `Users`.
- Writes use parameterized `UpdateExpression`s built by `build_update_expression` (`repositories/base.py:46`) with `#f{n}`/`:v{n}` placeholders — no expression injection surface; attribute names are mapped, values are serialized via `TypeSerializer` after float→`Decimal` conversion.
- Error wrapping: `ClientError`/`BotoCoreError` → `DatabaseUnavailableError` (503) except conditional failures → typed `DuplicateRecordError` / `VersionConflictError` / `PreconditionFailedError`. Stack details are not propagated to responses.
- `_is_conditional_failure` (line 41-43) treats **any** `TransactionCanceledException` as a conditional failure. Minor concern: transaction cancellations caused by throttling or item-size limits would be misreported as 409-type conflicts instead of 5xx/retry. Low impact at hackathon scale; worth a reason-code check like the one already done in `create_request_and_reserve_listing` (lines 807-813).

### 2.2 Transactions and conditional writes (the core integrity claims)
`_DynamoTx` (lines 670-874) — **verified by inspection:**
- `register_user_with_email_lock`: `TransactWriteItems` over `UniqueKeys` (`EMAIL#<email>`, `attribute_not_exists(pk)`) + `Users` (`attribute_not_exists(userId)`) + optional `Organizations` put. Email uniqueness is atomic and normalization is lowercase-trim. Matches `database.md` §2.1's "conditional write to a dedicated lookup item" guidance (the `UniqueKeys` table is the implementation of the suggested `UserEmailLookup`).
- `create_request_and_reserve_listing` (lines 723-816): atomic 3–4 item transaction — active-request lock put (`ACTIVEREC#<listingId>#<recipientId>`, `attribute_not_exists`), listing update with `#ver = :cver AND quantityAvailable >= :reqQty`, request put (`attribute_not_exists(requestId)`), optional idempotency-key put with 24h TTL. This satisfies `database.md` §4 ("reserve quantity and create request atomically", "reject if available quantity changed or the request is duplicated") and `security.md` ("conditional/transactional DynamoDB writes for reservations"). Cancellation reasons are partially disambiguated (lock conflict → `DUPLICATE`; idempotency conflict at index 3 → duplicate key; otherwise → availability conflict).
- `update_request_with_listing` (lines 818-874): version-conditioned request update + optional version-conditioned listing update + optional active-lock delete in one transaction. Used for reject/cancel release, admin completion, and dual-confirmation completion.
- Optimistic locking: every mutable entity carries `version`; every update path passes `expected_version` and maps conflicts to `409 VERSION_CONFLICT`. Verified across user/org/wedding/listing/request services.

### 2.3 local_json path (dev/test)
`backend/app/database/local_store.py` + `repositories/local_json.py` — **verified by inspection and by one executed test:**
- Atomic write-and-replace (`tempfile.mkstemp` + `os.fsync` + `os.replace`), full-file read per operation, `threading.RLock` serialization, TTL pruning of `sessions`/`rate_limits`/`unique_keys`, deep-copy snapshots so a failing transaction never writes.
- Mirrors the DynamoDB semantics: same unique-key locks, same version checks, same transaction API (`transact` raises before commit).
- **Limitation (acceptable, documented):** the lock is per-process. Multiple uvicorn workers or processes would race (lost updates). Fine for dev/test; production is DynamoDB.
- **Executed verification:** `test_persistence_across_application_restart` (`backend/tests/test_workflows_and_security.py:186`) creates app #1, registers a user + wedding, closes it, creates app #2 over the same file, and re-reads both — **this test passes** in the only runnable configuration. Data persistence across restart is therefore genuinely verified for local_json.

## 3. Entity coverage (vs. `database.md`)

| database.md requirement | Implementation | Status |
|---|---|---|
| Users: UUID ids, normalized email, roles, verificationStatus, timestamps, createdAt/updatedAt, version | `auth_service.register` user record + `_DynamoUserRepo` | ✅ (superset; adds `accountStatus`, `organizationId`, denormalized `accepts`/`distanceKm`) |
| Email uniqueness via lookup/GSI | `UniqueKeys` + transaction | ✅ (stronger than GSI-only) |
| Weddings: organizerId, eventName, eventDate, venue, city, area, guestCount, status + GSI `organizerId-createdAt-index` | `wedding_service` + schema | ✅ (adds `weddingName`/`venue` aliases, `ARCHIVED` soft-delete via DELETE) |
| FoodListings: all §2.3 attributes incl. safetyStatus, listingStatus, review fields, version, GSIs `city-status-index`/`organizerId-createdAt-index` | `food_service.create` | ✅ superset (`quantityTotal/Reserved/Kg`, `servingState`, `dietaryType`, `canonicalRecoveryMode`, `statusDeadlineSort`, `cityLower`; extra `safetyStatus-createdAt-index` GSI) |
| FlowerListings: condition, contamination list, contaminationNotes, recoveryMode SELL/DONATE, price minor units | `flower_service.create` | ✅ superset (`hasPlastic/hasWire/hasFoam` flags, `flowerTypeLower`, `status-createdAt-index`) |
| RecoveryRequests: listing/organizer/recipient, quantities, offered price, full status enum, confirmations, completedAt, idempotencyKey, version + 3 GSIs | `request_service.create` | ✅ superset (`stateHistory`, `confirmedBy`, `collectedAt/By`, `statusCreatedSort`, sparse `completedAtSort`, 4th GSI `status-completedAt-index`) |
| AuditEvents: entityId PK, `eventTime#eventId` SK, actor/action/entity/reason/source | `services/audit.py` | ✅ with naming deviations: `actorId` (not `actorUserId`), `metadata` dict instead of before/afterSummary; GSI `resourceType-timestamp-index`. Functionally equivalent; document the deviation. |
| Impact from completed requests | `impact_service.py` | ✅ COMPLETED-only; donations vs sales split; minor-unit money |
| **Not in database.md:** `Organizations`, `Sessions`, `RateLimits`, `Notifications`, `UniqueKeys` tables | — | ➕ Additions. `Organizations` is the significant one: partner capability/capacity/contamination data moved out of `Users` into a dedicated table (justified; `database.md` §2.1 only listed `organizationName`/`serviceAreas` on Users). **`database.md` should be updated** to reflect the Organizations table and the UniqueKeys/Sessions/RateLimits/Notifications additions, or the doc is now misleading for future phases. |

Minor enum deviations to note: `FoodRecoveryMode` accepts legacy `AFFORDABLE_SALE` and normalizes to `AFFORDABLE_RECOVERY` (`models/enums.py:84`); `SafetyStatus` accepts legacy `PENDING`; `ListingStatus` includes a non-`database.md` `REQUESTED` value (used only in a dead merge branch of `flower_service.list`). None break the contract, but they widen the surface for confusion.

## 4. Indexes and query efficiency

- GSI design matches access patterns (organizer feeds, city+status browse, safety-status review queue, partner-type verification browse, request party/status, completed-impact, audit entity/type). `cityLower`/`statusDeadlineSort`/`verificationCitySort` denormalized sort keys are written consistently at create/update time (verified in food/flower/org update paths).
- Sparse-index handling: `completedAtSort` is only set on completion — correct sparse GSI practice (the teammate's report's "sparse GSI fix" claim is reflected in code: `request_item["completedAtSort"] = None` at creation, and `to_dynamodb` strips `None` values — `repositories/base.py:27`).
- Pagination: signed HMAC opaque cursors wrapping DynamoDB `LastEvaluatedKey` (`core/pagination.py`); limits bounded 1–50; tampered cursors → 400 `INVALID_CURSOR` (covered by an unrunnable test).
- Weak spots (minor):
  - `food_service.list` / `flower_service.list` / `requests.list` admin-default branches merge several GSI pages and return `nextToken=None` — **pagination is lost** on those views (bounded, but silently truncated).
  - Post-query in-memory filters (city/category/search on top of a GSI page) can shrink pages below `limit` while still emitting a `nextToken` — correct (no item loss) but sparse pages.
  - `matching_service` fetches organizations with `limit=100` and no pagination — beyond 100 orgs of a type, matches are silently incomplete (and because `verificationCitySort` starts with `PENDING#`, a large PENDING population could crowd out VERIFIED orgs within the 100-item window).
  - `impact_service.query_completed_all` loops GSI pages — fine, unbounded loop in theory; acceptable.

## 5. Concurrent updates

- Reservation race: prevented by the transaction's `#ver = :cver AND quantityAvailable >= :reqQty` condition plus the per-(listing, recipient) active lock. A 4-thread race test exists (`test_dynamodb_end_to_end_concurrent_reservation_no_overbooking`, asserting exactly one 201) — **it cannot run in any installed environment** (no boto3/moto), so the headline concurrency guarantee is **unverified at HEAD**, though the code path is sound by inspection.
- Optimistic locking on all entity updates; transitions re-read then version-write; `VERSION_CONFLICT` → 409.
- local_json concurrency: single-process lock only (see §2.3).
- Rate limiting: fixed-window buckets keyed by `scope#hashedId#windowIndex` (`services/rate_limit.py:20-22`) with atomic `if_not_exists(count,0)+1` updates and TTL — a correct fixed-window design (the window is part of the key, so counters never leak across windows).

## 6. Error handling

- DB unavailability → `DatabaseUnavailableError` → 503 `DATABASE_UNAVAILABLE`; `/health/ready` returns 503 when tables are missing (test exists, unrunnable).
- Conditional failures mapped to typed errors → 409 families.
- **Runtime caveat:** at HEAD, *all* of these surface as 500 because of the `ApiError` shadowing bug in `backend/app/main.py:182` (see executive report §1.1.3). The mapping code is correct; the delivery is broken.
- Audit writes are **not** best-effort: an audit append failure after a committed write turns a successful operation into a 500 (inconsistent with notifications, which are best-effort). Decide and document the intended semantics (`services/audit.py:47` vs `services/notifications.py:58-68`).

## 7. Comparison with architecture.md

- Repository layer wraps DynamoDB ✅ (`architecture.md` §3 "Repository layer wraps DynamoDB access").
- Domain services own business rules; routers stay thin ✅.
- Mangum/Lambda packaging preserved in intent ✅ — but broken at HEAD via the corrupted `handler` (§ see executive report §4).
- "Use IDs rather than relational joins", "calculate impact by querying completed requests" ✅ exactly as implemented.

## 8. Verification matrix

| Claim (teammate report) | Audit result |
|---|---|
| 11 tables/GSIs/TTL match template.yaml | ✅ Verified by inspection (schema.py ↔ template.yaml ↔ report) |
| Atomic transactions & conditional writes | ✅ Verified by inspection; ⚠️ unrunnable tests at HEAD |
| Race-free 4-thread reservation | ⚠️ Test exists, **cannot run** (no boto3/moto in any env); would also fail on error-code assertions due to the 500 bug |
| local_json persistence across restarts | ✅ **Executed and passing** |
| 503 readiness when tables absent | ⚠️ Test exists, cannot run (same env gap) |
| Signed cursor pagination + tamper rejection | ⚠️ Code verified; test cannot run |
| Live AWS DynamoDB behavior / TTL sweeper / IAM | ❌ Unverified (no AWS credentials/environment) — and the template's IAM policy is missing `dynamodb:TransactWriteItems` (`template.yaml:58-95`), which would break registration/reservation on real AWS |

**Database area estimate: ~80% as code; ~40% as verified-and-runnable.** The design and implementation are sound; the verification story collapses with the rest of Phase 2.
