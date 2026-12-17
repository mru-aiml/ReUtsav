# ReUtsav — System Architecture

## 1. Architecture goals

- Deliver a working 4-day MVP with a small team.
- Use AWS-managed services to reduce operational work.
- Keep business rules deterministic and testable.
- Keep the AI agent constrained to approved backend tools.
- Support a mobile-first React web application.

## 2. High-level architecture

```text
Mobile / Desktop Browser
        |
        v
React + Vite + Tailwind
        |
        v
AWS Amplify Hosting
        |
        | HTTPS REST API
        v
Amazon API Gateway
        |
        v
AWS Lambda (Python + Mangum)
        |
        +---- FastAPI routers
        |       +-- Auth / Users
        |       +-- Weddings
        |       +-- FoodLoop
        |       +-- FlowerLoop
        |       +-- Matching
        |       +-- Requests
        |       +-- Impact
        |       +-- Agent
        |
        +---- Domain services
        |       +-- Eligibility / Safety workflow
        |       +-- Deterministic matching
        |       +-- Request lifecycle
        |       +-- Audit service
        |
        +---- Amazon DynamoDB
        +---- Amazon S3 (listing images)
        +---- Amazon Bedrock (via Strands Agent)
```

## 3. Components

### Frontend
- React + Vite + Tailwind CSS.
- Responsive web app; PWA support is optional.
- Calls API Gateway over HTTPS.
- Stores only short-lived session material appropriate to the chosen auth design; never stores AWS credentials.
- Uses role-aware routes for presentation, while backend remains authoritative for authorization.

### API and backend
- FastAPI routers validate input/output with Pydantic.
- Domain services own business rules.
- Repository layer wraps DynamoDB access.
- Mangum adapts ASGI/FastAPI to Lambda.
- API Gateway provides public HTTPS entry point, throttling, and routing.

### Data and media
- DynamoDB stores users, weddings, listings, requests, and audit events.
- S3 stores listing photos using random object keys.
- Use presigned URLs with short expiry for authorized uploads/downloads.
- Keep buckets private; do not make user uploads public by default.

### AI
- Strands Agent runs inside the FastAPI/Lambda application for the MVP.
- Amazon Bedrock provides the selected foundation model.
- Agent invokes narrow Python tools that call domain services.
- The matching service returns structured partner results; LLM only explains or formats them.
- No direct model access to DynamoDB or unrestricted AWS APIs.

## 4. Suggested backend structure

```text
backend/
  app/
    main.py
    core/
      config.py
      auth.py
      permissions.py
    api/
      deps.py
      v1/
        auth.py
        users.py
        weddings.py
        food.py
        flowers.py
        matching.py
        requests.py
        impact.py
        agent.py
    models/
      user.py
      wedding.py
      food.py
      flower.py
      request.py
    schemas/
    services/
      food_safety.py
      matching.py
      request_lifecycle.py
      impact.py
      audit.py
    repositories/
      dynamodb.py
    agents/
      reutsav_agent.py
    tests/
  requirements.txt
  template.yaml
```

## 5. Deployment topology

Recommended hackathon topology:
- Frontend: AWS Amplify Hosting.
- API: API Gateway HTTP API.
- Compute: Lambda Python runtime with Mangum.
- Data: DynamoDB on-demand.
- Images: private S3 bucket.
- AI: Bedrock model access in a supported region.
- Logs: CloudWatch.

Use AWS SAM to define Lambda, API Gateway, DynamoDB, S3, environment variables, and IAM policies in one repeatable deployment. Confirm model availability and access in the selected region before finalizing. If the FastAPI/Lambda packaging becomes a blocker, deploy the same FastAPI app as a container on a suitable managed compute service and keep the data/AI interfaces unchanged.

## 6. Request flow examples

### Create food listing
1. Organizer authenticates.
2. API validates ownership of wedding and listing fields.
3. Listing is stored with `safetyStatus=PENDING_REVIEW`.
4. Listing is not returned in eligible-food discovery.
5. Authorized reviewer inspects details and records decision.
6. Only an `ELIGIBLE` listing can enter FoodLoop matching.

### Match flower listing
1. Organizer requests recommendations.
2. Backend loads the flower listing and verified recyclers.
3. Hard filters remove incompatible or unavailable partners.
4. Deterministic scoring ranks remaining candidates.
5. API returns partner IDs, score, and reason codes.
6. Agent may explain those results but cannot add candidates.

### Complete recovery
1. Organizer accepts request.
2. Parties coordinate pickup.
3. Authorized parties confirm handover.
4. Backend validates state and writes completion/audit data idempotently.
5. Impact aggregate/query includes the completed quantity.

## 7. Security boundaries

- Browser never calls DynamoDB or Bedrock directly.
- Backend derives user identity from verified authentication context.
- Domain services enforce role and ownership checks.
- Agent tools call domain services, not raw database operations.
- Human reviewer owns food eligibility decision.
- Completion requires explicit confirmation and an audit event.
- S3 upload is restricted by content type, size, and ownership.

## 8. Operational considerations

- Add API throttling and model-call timeouts.
- Configure CloudWatch logs without secrets or unnecessary personal data.
- Use least-privilege Lambda execution role.
- Set AWS Budget alerts and clean up unused resources after the hackathon.
- Monitor Lambda duration, API 4xx/5xx, Bedrock throttling, and DynamoDB throttling.
- Keep a deterministic demo fallback if Bedrock is unavailable.
