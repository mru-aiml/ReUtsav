# ReUtsav — UX and Design Specification

**Design direction:** premium Indian sustainability marketplace; modern, trustworthy, warm, and practical. ReUtsav should feel like a useful coordination platform—not a wedding invitation site or a generic NGO portal.

## 1. Brand

- **Name:** ReUtsav
- **Tagline:** Every Celebration Deserves a Second Life.
- **Primary:** Forest Green `#174D3A`
- **Background:** Warm Ivory `#F5EBDD`
- **Accent:** Marigold `#C78B42`
- **Surface:** White `#FFFFFF`
- **Text:** Deep Charcoal `#202923`
- **Muted:** `#68736C`
- **Danger:** `#B5473C`
- **Success:** `#28734D`

Use green for primary actions and trust cues, marigold sparingly for highlights, and ivory for warm page backgrounds. Avoid excessive gradients, ornate wedding motifs, and decorative clutter.

## 2. Product principles

1. **Mobile-first:** caterers, volunteers, and recyclers may use the product at the venue or while travelling.
2. **Trust before cleverness:** show verification and review states clearly.
3. **Human control:** AI drafts and recommends; users and authorized reviewers decide.
4. **Clear status language:** distinguish listed, under review, requested, accepted, scheduled, and completed.
5. **Transparent impact:** count only confirmed completed handovers.
6. **Low-friction forms:** progressive disclosure, sensible defaults, clear units, camera upload.

## 3. Information architecture

### Public
- Landing
- How it works
- About / impact approach
- Sign in
- Register

### Authenticated
- Dashboard
- My Weddings
- FoodLoop
- FlowerLoop
- AI Assistant
- Requests
- Impact
- Profile / Settings

Role-specific dashboard content:
- Organizer: weddings, active listings, incoming requests, completed recovery.
- NGO: eligible food nearby, active requests, collection schedule.
- Recycler: available flower material, compatible listings, active requests.
- Admin: pending partner verification, food reviews, flagged listings.

## 4. Key screens

### 4.1 Landing page
- Top navigation with logo, How it works, For organizers, For partners, Sign in.
- Hero headline: **“Your wedding can create more than memories.”**
- Supporting copy: “Give surplus food and used flowers a second life through trusted local recovery partners.”
- Primary CTA: “Make Your Wedding Sustainable”
- Secondary CTA: “Join as a Recovery Partner”
- Visual: real, respectful photography of wedding flowers/food being sorted or repurposed; avoid images implying an unverified ReUtsav operation.
- Below hero: FoodLoop and FlowerLoop cards, 3-step process, participant types, transparent impact explanation, CTA/footer.

### 4.2 Authentication
- Simple split layout on desktop; single-column on mobile.
- Ask role during onboarding, not repeatedly.
- Explain partner verification and what information is public.
- Never display passwords or API credentials.

### 4.3 Organizer dashboard
Desktop:
- Left sidebar; top bar with profile and notifications.
- Welcome panel and event selector.
- Four compact stats: active food listings, flower listings, pending requests, completed recoveries.
- FoodLoop and FlowerLoop summary cards.
- Recent requests/activity.

Mobile:
- Compact header.
- Two-column stat cards only when they remain readable; otherwise stack.
- Single-column listing cards.
- Bottom navigation: Home, Food, Flowers, AI, Profile. Put Requests within dashboard/profile navigation or a clearly visible dashboard shortcut.
- Add bottom safe-area padding so content is not hidden behind navigation.

### 4.4 FoodLoop
Listing form fields:
- Food name and category
- Quantity and unit
- Prepared-at time
- Storage/handling details
- Pickup deadline
- Recovery mode: Donate / Affordable recovery
- Optional asking price only for affordable recovery
- Image upload
- Safety review explanation and declaration

Show a persistent notice: “Submitting a listing does not certify food as safe. A designated human review is required before it is shared as eligible.”

Food card:
- Food/category, quantity, city/area, deadline
- Recovery mode
- Human review status
- Organizer/partner verification cues
- Request action only when eligible and available

### 4.5 FlowerLoop
Form fields:
- Flower/material type
- Quantity and unit
- Condition
- Contamination checklist: plastic, wire, foam, thread, unknown/other
- Recovery mode: Donate / Sell
- Asking price (if selling)
- Pickup deadline
- Optional photos

Card shows type, quantity, condition, contamination, location, recovery mode, deadline, and request status.

### 4.6 AI Assistant
- Dedicated page with chat and suggested prompts.
- Example prompts: “Help me list 12 kg of marigold flowers”; “Find verified food recipients for this eligible listing”; “Explain why this recycler matches.”
- Display parsed fields as an editable draft preview.
- Buttons: Edit draft / Create listing (explicit confirmation).
- Match results must link to real listing/partner records.
- Show a note that AI does not certify food safety or confirm collections.

### 4.7 NGO / recycler dashboards
- Search/filter by material, category, quantity, city/area, deadline, recovery mode.
- Use cards on mobile; avoid dense tables.
- Request quantity control must not exceed available quantity.
- Show verification status and pickup coordination details only to authorized parties.

### 4.8 Requests
Use a clear timeline:
`Pending → Accepted → Pickup scheduled → Completed`
Additional states: `Rejected`, `Cancelled`, `Disputed`.
Show who must take the next action and whether confirmation is still pending.

### 4.9 Impact
- Food recovered (kg)
- Flowers recovered (kg)
- Completed donations
- Completed paid recoveries / confirmed value
- Date range and methodology note
- Explicitly exclude pending, cancelled, rejected, and demo records from real totals.

## 5. Responsive behavior

| Breakpoint | Layout |
|---|---|
| 320–374px | Single column; compact spacing; no horizontal scroll |
| 375–639px | Mobile single column; bottom navigation |
| 640–1023px | Tablet; two-column cards where useful |
| 1024–1279px | Desktop sidebar and content |
| 1280px+ | Wider content with readable max-width |

Suggested Tailwind patterns:
```jsx
<div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
```
```jsx
<aside className="hidden lg:flex">...</aside>
<nav className="fixed bottom-0 inset-x-0 lg:hidden">...</nav>
```

## 6. Interaction and accessibility

- Minimum touch target: 44×44px.
- Use visible focus rings and semantic buttons/labels.
- Do not use color as the only status indicator.
- Provide loading, empty, error, success, and offline/network-failure states.
- Confirm destructive actions and transaction-state changes.
- Use numeric input modes for quantity and price.
- Compress and validate images before upload; show upload progress.
- Forms should preserve draft values after recoverable errors.
- Test at 360px, 390px, 768px, and desktop widths.

## 7. Suggested frontend structure

```text
frontend/
  src/
    assets/
    components/
      Navbar.jsx
      Sidebar.jsx
      BottomNav.jsx
      StatCard.jsx
      FoodCard.jsx
      FlowerCard.jsx
      RequestCard.jsx
      StatusBadge.jsx
      ProtectedRoute.jsx
    layouts/
      MainLayout.jsx
      DashboardLayout.jsx
    pages/
      Landing.jsx
      Login.jsx
      Register.jsx
      OrganizerDashboard.jsx
      FoodLoop.jsx
      FlowerLoop.jsx
      AIAssistant.jsx
      NGODashboard.jsx
      RecyclerDashboard.jsx
      Requests.jsx
      ImpactDashboard.jsx
    services/
      api.js
      authService.js
      weddingService.js
      foodService.js
      flowerService.js
      requestService.js
      agentService.js
      impactService.js
    context/
      AuthContext.jsx
    utils/
    App.jsx
    main.jsx
    index.css
```

## 8. Demo content rules

Use clearly labeled sample organizations, sample weddings, and sample listings. Never use a fabricated completed transaction or impact figure as a real platform result. Demo mode should be visibly indicated.
