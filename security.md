# ReUtsav — Security and Privacy Specification

## 1. Security objectives

- Protect personal, organization, location, and transaction data.
- Prevent users from accessing or modifying another user's records.
- Prevent unverified partners from receiving restricted listings or creating requests.
- Prevent the AI agent from bypassing business rules.
- Protect AWS resources, uploaded images, and model access.
- Maintain traceability for sensitive decisions and state changes.

## 2. Authentication and authorization

- Use a managed identity provider such as Amazon Cognito for a real deployment; a hackathon demo auth implementation must still hash passwords and issue signed, expiring tokens.
- Validate token signature, issuer, audience, and expiry on every protected request.
- Derive user ID and roles from verified token claims.
- Enforce role-based and ownership-based checks in FastAPI service/dependency layers.
- Never trust a browser-supplied `userId`, `organizerId`, `recipientId`, `role`, `verified`, or `safetyStatus`.
- Admin operations require explicit admin authorization and audit logging.
- Re-check authorization inside agent tools; do not assume the chat endpoint's initial check is sufficient.

## 3. Data protection

- Use HTTPS for all public traffic.
- Encrypt DynamoDB and S3 at rest using AWS-managed encryption; use customer-managed KMS keys if justified by the deployment.
- Keep S3 buckets private and block public access.
- Use short-lived presigned URLs scoped to a single object and operation.
- Do not put phone numbers, email addresses, or precise location in public listing responses.
- Show exact pickup/contact information only to parties with an accepted request or another justified permission.
- Collect approximate location when sufficient; avoid retaining precise coordinates unnecessarily.
- Define retention and deletion procedures for account and event data.

## 4. Secrets and AWS IAM

- Never put AWS access keys, Bedrock credentials, database secrets, or private API keys in React/Vite environment variables.
- Use Lambda execution roles and temporary AWS credentials.
- Apply least privilege: restrict DynamoDB actions to required tables/indexes and S3 actions to the required bucket/prefix.
- Restrict Bedrock invocation permissions to the chosen model/inference profile.
- Store any unavoidable secrets in AWS Secrets Manager or Systems Manager Parameter Store.
- Keep `.env` out of Git; commit only `.env.example`.
- Rotate exposed credentials immediately.

## 5. API security

- Validate all request bodies, query parameters, IDs, enum values, file metadata, and numeric ranges.
- Enforce request size limits, pagination limits, and API throttling.
- Configure CORS for known frontend origins only; do not use wildcard origins with credentials.
- Use idempotency keys for request creation and completion.
- Use conditional/transactional DynamoDB writes for reservations and lifecycle changes.
- Return generic authentication errors; do not leak internal stack traces.
- Add request IDs and structured security logs.
- Protect against brute force and abuse with rate limits and lockout/backoff where appropriate.

## 6. File upload security

- Allow only required image formats (e.g. JPEG, PNG, WebP).
- Validate actual file content, not just extension or browser MIME type.
- Set strict maximum file size and image dimensions.
- Generate random object keys; never trust user-supplied paths.
- Scan uploads where suitable capability is available; otherwise treat uploaded files as untrusted.
- Do not serve uploaded content from an executable application origin.
- Restrict read access to authorized users and use expiring URLs.

## 7. AI and prompt-injection security

- Treat user prompts, listing descriptions, image-derived text, partner descriptions, and retrieved records as untrusted data.
- Do not put secrets or unnecessary personal data in model context.
- Give the agent only narrow tools; no arbitrary database query, shell, filesystem, or unrestricted network tool.
- Tool functions validate arguments and perform normal authorization/business checks.
- Agent cannot verify partners, decide food safety, accept/reject requests, or complete collections.
- Require explicit user confirmation for any operation that changes state.
- Validate structured model output against Pydantic schemas; reject invalid output.
- Rate-limit model calls and set timeouts/token limits.
- Log tool names and outcomes, not credentials or sensitive raw prompts.

## 8. Audit and monitoring

Audit:
- Partner verification decisions.
- Food safety review decisions.
- Listing creation/update/cancellation.
- Request creation, approval, rejection, cancellation, and completion.
- Admin actions and access to sensitive information where appropriate.

Monitor:
- API 401/403 spikes.
- Unusual listing/request volume.
- Repeated failed login attempts.
- Bedrock throttling/errors.
- Lambda failures and latency.
- DynamoDB conditional-check failures and throttling.
- S3 upload errors and unusual access.

Do not log passwords, access tokens, secret keys, or unnecessary personal data.

## 9. Privacy and consent

- Publish a clear privacy notice and purpose for collecting contact/location details.
- Collect only what is required for coordination and verification.
- Explain what details are shared with a matched/accepted partner and when.
- Restrict admin access to legitimate operational need.
- Provide a process for correcting or deleting account information subject to applicable retention obligations.
- Avoid public exposure of exact wedding venue/contact information before an accepted recovery request.

## 10. Hackathon deployment checklist

- [ ] `.env` and credentials are excluded from Git.
- [ ] Frontend bundle contains no AWS secrets.
- [ ] Lambda uses an execution role with least privilege.
- [ ] S3 public access is blocked.
- [ ] CORS allows only expected origins.
- [ ] API validates ownership and roles.
- [ ] Food eligibility is human-controlled.
- [ ] Agent tools cannot perform privileged state changes.
- [ ] Quantity reservation is atomic/conditional.
- [ ] Completion is idempotent and audited.
- [ ] Demo records are clearly labeled.
- [ ] AWS budget alert is configured.
- [ ] Unused resources are removed after the event.
