# ReUtsav — Product Requirements Document

**Version:** 1.0  
**Status:** Hackathon MVP specification  
**Product:** ReUtsav  
**Tagline:** Every Celebration Deserves a Second Life.  
**Primary market:** India; initial pilot geography should be one city (for example, Pune).

## 1. Product overview

ReUtsav is an AI-assisted circular-economy platform that helps wedding organizers recover value from suitable surplus food and used floral decorations. It connects organizers with verified NGOs, community food partners, flower recyclers, composters, and local artisans.

The product has two core workflows:
- **FoodLoop:** publish surplus food for an appropriate donation or eligible affordable-recovery workflow.
- **FlowerLoop:** publish used flowers and connect them with suitable agarbatti/dhoop makers, composters, and other reuse partners.

ReUtsav coordinates discovery, matching, requests, approvals, pickup, and impact reporting. It does not itself certify food as safe, transport food, manufacture products, or guarantee that a recipient will collect a listing.

## 2. Problem statement

Weddings can generate substantial surplus food and used floral material. Organizers may not know which local organizations can collect these resources, while NGOs and recyclers may struggle to discover suitable, timely supplies. Existing informal coordination can be fragmented, time-sensitive, and difficult to verify.

## 3. Goals

1. Make it simple for an organizer to register a wedding and publish food/flower listings.
2. Help eligible recipients discover relevant listings using transparent matching.
3. Separate donation from affordable sale/recovery workflows.
4. Support human review and conservative handling of food-safety information.
5. Track requests through approval and confirmed collection.
6. Report impact only from verified completed transactions.
7. Provide a mobile-first responsive experience for organizers, NGO teams, and recyclers.
8. Demonstrate meaningful AI assistance using AWS Bedrock and Strands Agents without delegating safety or transaction authority to an LLM.

## 4. Non-goals for the hackathon MVP

- Food production, packaging, cold-chain logistics, or delivery fleet management.
- Automated food-safety certification or AI image-based safety approval.
- Payment processing, escrow, refunds, or tax invoicing.
- Nationwide multi-city operations.
- WhatsApp/SMS notification integrations.
- Automatic flower-to-product manufacturing.
- Advanced demand forecasting, route optimization, or carbon accounting claims.
- Public user reviews and reputation scoring beyond basic partner verification.

## 5. User roles

| Role | Main needs | Permissions |
|---|---|---|
| Organizer | Create event, list surplus, review requests, confirm handover | Manage own weddings/listings and requests |
| NGO / Food recipient | Find eligible food, request quantity, confirm collection | Browse food listings and manage own requests |
| Recycler | Find suitable floral material, request quantity, confirm collection | Browse flower listings and manage own requests |
| Admin / Reviewer | Verify partners and review food listings | Review/verify; privileged moderation actions |

A user may have more than one role only if explicitly granted.

## 6. Core user journeys

### 6.1 Organizer
1. Register and sign in.
2. Create a wedding/event with date, venue, city, and guest count.
3. Create a FoodLoop or FlowerLoop listing.
4. Review the listing details and submit.
5. For food, provide handling details for a designated human reviewer.
6. View ranked partner recommendations and reasons.
7. Review and accept/reject requests.
8. Coordinate pickup outside the platform or through agreed contact details.
9. Confirm handover only after it occurs.
10. View impact based on completed records.

### 6.2 NGO / food recipient
1. Register and submit organization details for verification.
2. Browse eligible food listings.
3. View quantity, category, location, pickup deadline, and handling information.
4. Request an available quantity.
5. Coordinate pickup with the organizer.
6. Confirm collection after handover.

### 6.3 Flower recycler
1. Register and submit business/partner details for verification.
2. Browse flower listings with material condition and contamination details.
3. Request a quantity and optionally offer a price.
4. Coordinate pickup.
5. Confirm collection after handover.

## 7. Functional requirements

### FR-01 Authentication and profiles
- Users can register, sign in, sign out, and view their profile.
- Role-based authorization is enforced by the backend.
- Partner accounts have verification status: `PENDING`, `VERIFIED`, or `REJECTED`.
- Unverified partners cannot create requests or appear as eligible match candidates.

### FR-02 Wedding management
- Organizer can create, view, update, and archive their own wedding records.
- Required fields: event name, date, venue/city, guest count.
- Event ownership is validated server-side.

### FR-03 FoodLoop listings
- Capture food name/type, category, quantity (kg or portions with explicit unit), preparation time, storage/handling details, pickup deadline, recovery mode, and optional images.
- Recovery mode is `DONATE` or `AFFORDABLE_RECOVERY`.
- Affordable recovery is a separate workflow and must not be treated as automatically permitted by donation rules.
- New food listings begin with `PENDING_REVIEW`; they are not discoverable as eligible food until a qualified human reviewer changes the status.
- A listing may be rejected, expired, unavailable, or partially reserved.

### FR-04 FlowerLoop listings
- Capture flower/material type, quantity, condition, contamination (plastic, wire, foam, thread, etc.), pickup deadline, recovery mode, and optional price.
- Recovery mode is `DONATE` or `SELL`.
- Listings with unknown or unacceptable contamination may be excluded from matching pending clarification.
- Only suitable material should be recommended to a compatible partner.

### FR-05 Partner discovery and matching
- Apply hard eligibility filters before ranking.
- Use deterministic backend scoring for distance, quantity fit, timing, accepted material/category, and partner capability.
- Show match reasons and the source data used.
- Never invent partners, availability, prices, or pickup capacity.
- LLM-generated explanations must not change the underlying score or eligibility result.

### FR-06 Requests and lifecycle
- A recipient can request a quantity no greater than the unreserved available quantity.
- Organizer can accept or reject a pending request.
- Accepted requests can be marked `PICKUP_SCHEDULED`, then `COMPLETED` only after both parties or an authorized operator confirm handover.
- Support cancellation and dispute/manual review states.
- Prevent overbooking through conditional writes or transactional updates.

### FR-07 AI assistant
- Convert natural-language descriptions into a draft listing.
- Ask for missing required details.
- Explain matching results using actual backend results.
- Provide workflow guidance and summaries.
- Require user review and explicit confirmation before creating or changing records.
- Never decide food safety, verify a partner, accept a request, or mark a pickup complete.

### FR-08 Impact dashboard
- Show food quantity and flower quantity from completed recovery records only.
- Show completed donation and sale/recovery counts separately.
- Show money recovered only when a completed affordable transaction has a confirmed amount.
- Clearly label estimates and demo data.
- Do not claim emissions, meals, or other derived impacts unless methodology and inputs are disclosed.

### FR-09 Mobile-first responsive UI
- Support widths from 320px through desktop.
- Use responsive navigation, stacked cards, large touch targets, and full-screen mobile forms.
- Core organizer, NGO, and recycler journeys must be usable on mobile browsers.

### FR-10 Admin
- Verify/reject partner profiles.
- Review food listing details and record reviewer, timestamp, outcome, and reason.
- Suspend suspicious listings or accounts with an audit record.

## 8. Non-functional requirements

- **Usability:** primary listing flow should be achievable on a phone with minimal typing.
- **Performance:** ordinary API reads should target sub-second server processing under demo load; external model calls may take longer and need loading/error states.
- **Reliability:** transaction state changes must be validated and persisted atomically where required.
- **Security:** least-privilege IAM, server-side authorization, input validation, safe file upload, secret management, audit trail.
- **Privacy:** collect only necessary personal and organization data; restrict contact details to authorized users.
- **Accessibility:** semantic controls, keyboard access, readable contrast, labels, and status text not conveyed by color alone.
- **Maintainability:** modular FastAPI services and typed request/response schemas.

## 9. Success metrics for the hackathon demo

- An organizer can create a wedding and submit one food and one flower listing.
- A human-reviewed eligible food listing can be matched to a verified NGO.
- A flower listing can be matched to a compatible verified recycler.
- A recipient can submit a request; organizer can approve it.
- A completed handover updates the impact dashboard.
- AI produces a draft listing and explains matches without making unauthorized decisions.
- Core journeys work at 360px mobile width and desktop width.
- Automated tests cover authorization, safety-state transitions, matching filters, and request quantity constraints.

## 10. Assumptions and risks

- Initial deployment is a controlled pilot in one city with a small manually verified partner set.
- Real partner data and operating hours must be confirmed before launch.
- Food safety, food donation, commercial sale, local waste handling, and transport requirements need review against current applicable Indian and local rules.
- Partner capacity and pickup commitments may change; recommendations are not guarantees.
- Hackathon sample records must be labeled as illustrative/demo data.

## 11. Release scope

**MVP:** authentication, profiles, weddings, FoodLoop, FlowerLoop, partner verification, human food review, deterministic matching, request lifecycle, AI draft assistant, impact dashboard, responsive UI, AWS deployment.

**Later:** notifications, payment integrations, partner onboarding automation, route coordination, richer analytics, pre-wedding recovery planning, multilingual voice interface.
