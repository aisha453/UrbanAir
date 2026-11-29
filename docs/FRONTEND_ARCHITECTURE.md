# Frontend Architecture — UrbanAir / CommuteDose

> **Development order:** Start `frontend/` **only after** `backend/` passes all tests and live API checks. Keep UI minimal, fast, and focused on the 3-card choreography demo and weekly budget.

## 1. Tech Stack (Minimal, Zero-Bloat)

- **Framework:** Vite + React + TypeScript
- **Styling:** Tailwind CSS (clean dark/light utility UI, no heavy component library)
- **Auth:** `firebase` JS SDK (`firebase/auth` — Google Sign-In + Email/Password)
- **API Client:** Native `fetch` wrapper that attaches `await auth.currentUser?.getIdToken()` as `Authorization: Bearer <token>`
- **Map / Charts:** Lightweight SVG/Canvas sparkline for the 6-hour PM2.5 + boundary-layer inversion curve (no heavy Google Maps/Mapbox bundle required for MVP unless coordinates visualization is added later)

---

## 2. Folder Layout

```text
frontend/
├── package.json
├── index.html
├── .env.example
└── src/
    ├── main.tsx
    ├── App.tsx                 # Auth gate + 2-tab shell (Choreograph / Weekly Budget)
    ├── lib/
    │   ├── firebase.ts         # Firebase app & auth initialization
    │   └── api.ts              # Typed fetch client for FastAPI backend
    ├── components/
    │   ├── AuthView.tsx        # Firebase sign-in (Email/Password + Google)
    │   ├── CommutePrompt.tsx   # Natural-language input + quick demo preset button + household chips
    │   ├── RoutineCards.tsx    # 3 side-by-side cards (Baseline, Low-Dose Swap, Low-Emission Swap)
    │   ├── InversionStrip.tsx  # Hourly PM2.5 & departure-shift window visual
    │   └── BudgetSummary.tsx   # Weekly ug avoided + CO2/PM2.5 tailpipe saved
    └── types/
        └── api.ts              # Mirrors backend Pydantic response schemas
```

---

## 3. Core User Flows (3 Screens / Views)

1. **Sign-In (`AuthView`)**
   - Firebase Auth (Google + Email/Password).
   - Once signed in, fetches `GET /api/me/household` to preload saved family profiles (e.g., child, grandma with asthma).

2. **Commute Choreographer (`CommutePrompt` → `RoutineCards` + `InversionStrip`)**
   - **Input:** Single text box (with a 1-click **"Load 30s Demo"** button: *"School drop 8:15 AM (5 km), then office 9:30 AM. Have a car, metro is 700m away, grandma has asthma."*) + optional origin/destination autocomplete or city selector.
   - **Output (3 Side-by-Side Routine Cards):**
     - **Card 1 — Baseline (What you'd normally do):** e.g., Open auto / solo car fresh-air at 8:00 AM → shows total $\mu\text{g}$ per family member + tailpipe $\text{CO}_2$.
     - **Card 2 — Lowest-Dose Swap (Health First):** e.g., Car AC on **recirculate** + shift office leg 25 min → highlights **% dose cut** per person.
     - **Card 3 — Cleanest Community Swap (Two-Way Impact):** e.g., Metro + 6-min N95 walk (or carpool) → highlights **% dose cut** + **grams $\text{CO}_2$ / $\text{PM}_{2.5}$ avoided**.
   - **Departure Shift Strip:** Visualizes hourly PM2.5 & morning inversion lifting over the next 4 hours so the user sees *why* shifting by 25–40 min works.
   - **"Choose This Routine" button:** Calls `POST /api/trips/commit` to save to weekly history.

3. **Weekly Clean Air Budget (`BudgetSummary`)**
   - Calls `GET /api/trips/summary`.
   - Displays total inhaled PM2.5 avoided ($\mu\text{g}$), tailpipe $\text{CO}_2$/$\text{PM}_{2.5}$ avoided, and recent committed routines.

---

## 4. State & Rules

- Keep all dose math, AQI lookups, and LLM calls on the backend; the frontend only displays verified backend numbers.
- No state-management library (React `useState` + `useEffect` is sufficient for MVP).
- Handle unauthenticated/expired tokens cleanly by refreshing `getIdToken(true)` once before redirecting to `AuthView`.
