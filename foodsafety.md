# ReUtsav — Food Safety and Recovery Policy

**Purpose:** define conservative product workflow controls for food listings. This document is not legal advice, a food-safety certification, or a substitute for current FSSAI requirements, local rules, or qualified food-safety judgment.

## 1. Core rule

**ReUtsav and its AI agent do not determine that food is safe to eat.** The platform records information, routes it for human review, and prevents unreviewed listings from being presented as eligible.

The organizer remains responsible for truthful information and safe handling. The designated qualified reviewer/partner must apply the organization's approved procedure and applicable requirements.

## 2. Separate the recovery pathways

### Donation
Food is offered without payment to an eligible recipient. Donation still requires appropriate handling, traceability, recipient acceptance, and compliance with applicable requirements.

### Affordable recovery / sale
Food is offered for a price. This is a separate commercial workflow. Do not assume that permission or guidance for donation automatically permits commercial sale. Before enabling this mode in a real deployment, obtain compliance review covering licensing, food business operator obligations, labeling, invoicing, transport, and other applicable rules.

For the hackathon, affordable recovery may be shown as a clearly marked prototype workflow, not as a claim of regulatory approval.

## 3. Listing information to collect

- Food name and category.
- Quantity and unit.
- Preparation date/time.
- Time food was made available for collection.
- Actual storage/holding conditions and relevant temperature records where available.
- Whether food remained protected from contamination.
- Packaging/handling details.
- Pickup deadline and proposed transport/collection arrangements.
- Allergen information where known and relevant.
- Organizer contact and event reference.

Do not let a checkbox alone substitute for review or records.

## 4. Conservative workflow

```text
DRAFT
  |
  v
PENDING_REVIEW
  |---------------------|
  v                     v
NEEDS_INFORMATION     REJECTED
  |
  v
PENDING_REVIEW
  |
  v
ELIGIBLE (human reviewer only)
  |
  v
AVAILABLE to authorized recipients
  |
  v
REQUESTED / RESERVED
  |
  v
PICKUP_SCHEDULED
  |
  v
COMPLETED after handover confirmation
```

Expired, cancelled, rejected, or disputed listings must not be included in eligible discovery or impact totals.

## 5. Human review

Only an authorized reviewer can set `safetyStatus=ELIGIBLE`. Record:
- Reviewer user ID and role.
- Review timestamp.
- Decision.
- Reason/checklist reference.
- Relevant observations or missing information.
- Any restriction, quantity limit, or deadline applied.

If the reviewer cannot establish suitability, keep the listing in `NEEDS_INFORMATION` or `REJECTED`. Never let the AI infer eligibility from a photograph or narrative.

## 6. Exclusion and escalation principles

Do not present food for recovery when:
- Handling history is unknown or materially incomplete.
- Food has been served, exposed, or otherwise handled in a way that fails the approved procedure.
- There are signs of spoilage, contamination, damaged packaging, or unsafe holding.
- Pickup/transport cannot occur within the reviewer-approved window.
- A reviewer or recipient raises a safety concern.

These are conservative product safeguards, not a complete technical checklist. Exact time/temperature limits and food categories must come from current applicable guidance and an approved food-safety procedure.

## 7. Collection and traceability

- Recipient sees only information needed to assess and collect the food.
- Quantity requested cannot exceed available eligible quantity.
- Store request, approval, pickup time, and handover confirmation.
- If either party reports a safety issue, stop further distribution and flag the record for admin review.
- ReUtsav must not claim food was donated or consumed until the recipient confirms handover/completion.
- Preserve a record of complaints and corrective action.

## 8. AI restrictions

The AI may:
- Extract food name, category, quantity, preparation time, and handling details into a draft.
- Identify missing information.
- Explain that a human review is required.
- Summarize a reviewer-entered decision without changing it.

The AI must not:
- Say “safe to eat,” “approved,” or “eligible” based on its own analysis.
- Override a human rejection or missing-information state.
- Recommend serving food based on an image.
- invent temperature history, preparation time, or storage conditions.
- Turn an unreviewed listing into a public/eligible listing.

## 9. User-facing disclosure

Suggested notice:

“ReUtsav helps coordinate surplus-food recovery. Submitting a listing does not certify food as safe. Food is shared as eligible only after the required human review. Organizers and recipients must follow applicable food-safety and local requirements.”

## 10. Launch checklist

Before a real pilot:
- Confirm current FSSAI and local requirements with qualified counsel/food-safety personnel.
- Define eligible food categories and a documented review checklist.
- Define who is authorized to review and their training.
- Define transport, packaging, temperature control, traceability, and rejection procedures.
- Define separate compliance checks for any paid recovery/sale.
- Establish incident reporting, contact escalation, and record retention.
- Pilot with a small set of verified partners and monitor outcomes.
