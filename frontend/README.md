# ReUtsav frontend

React + Vite + TypeScript + Tailwind CSS + Lucide + React Router. Frontend only: all data is mock data held in `src/context/DataContext.tsx`.

## Run
```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # type-check and production build
```
Copy `.env.example` to `.env` and set `VITE_API_BASE_URL` when the FastAPI backend exists.

## Demo accounts (any password of 6+ characters)
organizer `priya@example.com` · NGO `help@annapurna.org` · recycler `hello@phool.in` · admin `admin@reutsav.in`

## Demo flow
1. Organizer: save a wedding, create food and flower listings (or use the AI assistant), then use "Find partners".
2. Admin: mark the pending food listing eligible.
3. NGO / recycler: request a listing.
4. Organizer: pick a pickup time, accept, then confirm collection.
5. Open Impact to see totals update.

## Wiring the backend
- `src/services/api.ts` holds the base URL and mock latency helper.
- `DataContext.tsx` actions map to the blueprint endpoints (`/weddings`, `/food`, `/flowers`, `/requests`).
- `services/matching.ts` mocks `/matching/*`; `Assistant.tsx` `parse()` mocks `/agent/parse-listing`.
- Authentication is a demo stand-in; replace it with real tokens before any pilot.
