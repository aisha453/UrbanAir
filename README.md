# UrbanAir · CommuteDose

**Health & Traffic-Aware AI Route Optimizer and Family Commute Choreographer**

UrbanAir helps commuters choose routes and daily travel routines by **actual micrograms (`µg`) of PM2.5 inhaled** and **tailpipe CO₂ avoided**, rather than travel time alone.

- **Live Web App:** https://urban-air-phi.vercel.app
- **Frontend Stack:** React 19, TypeScript, Vite, Tailwind CSS v4, Radix UI, Motion, MapLibre GL JS, OpenFreeMap, Firebase Auth SDK
- **Backend Stack:** Python FastAPI, Pydantic v2, httpx, SQLite, Firebase Admin SDK
- **External Data & AI:** TomTom Search & Routing APIs (with Photon & OSRM fallbacks), Open-Meteo Air Quality & Forecast APIs, Groq / Ollama / Google Gemini (`gemini-2.5-flash`) with deterministic fallback

---

## Core Capabilities

1. **5-Stage Cleanest Route Pipeline (`POST /api/routes/optimize`)**
   - **Stage 1 — Geocoding & Autocomplete (`GET /api/places/autocomplete`):** Proxies TomTom Fuzzy Search (`typeahead=true`) with Photon fallback so API keys never reach the browser.
   - **Stage 2 — Candidate Routes & Traffic:** Fetches up to 4 candidate routes with live traffic delays, congested segments, and turn-by-turn guidance via TomTom Routing v1 (with OSRM fallback).
   - **Stage 3 — Batched Air Quality Sampling:** Samples 4 evenly spaced coordinates per candidate polyline, deduplicates onto a ~1.1 km (`0.01°`) spatial grid, and batches every unique coordinate into **one** Open-Meteo Air Quality call for current AQI/PM2.5 and a configurable 3–7 day rolling hourly average.
   - **Stage 4 — Personalized Inhalation Dosimetry:** Models PM2.5 inhaled (`µg`) using cabin infiltration factors (walk, cycle, AC fresh air, AC recirculate, metro), N95 filtration (`0.15` penetration), and age-specific minute ventilation rates (adult, child, elderly).
   - **Stage 5 — AI Decision Layer & MapLibre UI:** Blends a deterministic multi-factor scorer with an LLM decision chain (`Groq` → `Ollama` → `Gemini` → `deterministic`) and renders candidate routes, peak AQI hotspot pins, and turn-by-turn steps on MapLibre GL JS.

2. **Family Day Plan (`POST /api/choreograph`)**
   - Extracts natural-language trip and mobility constraints (school drops, elderly knee limits, asthma, car/N95 access) into validated JSON.
   - Pulls hourly PM2.5 and planetary boundary-layer height (BLH) from Open-Meteo Forecast to flag morning air-trapping inversions and generate 3 comparable routines.

3. **7-Day Clean Air Savings (`GET /api/me/trips/summary`, `POST /api/me/trips/commit`)**
   - Persists household profiles and committed trip savings per authenticated Firebase UID in SQLite (`urbanair.db`).

---

## Local Development Setup

### Prerequisites
- Python 3.11+ (`uv` recommended)
- Node.js 20+

### 1. Backend (`c:\UrbanAir\backend`)
```bash
cd backend
cp .env.example .env   # Add Firebase, optional TOMTOM_API_KEY, and LLM keys
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```bash
cd backend
uv run pytest -v
```

### 2. Frontend (`c:\UrbanAir\frontend`)
```bash
cd frontend
cp .env.example .env   # Add VITE_API_BASE_URL and Firebase web config
npm install
npm run dev
```

Build and verify frontend types & tests:
```bash
cd frontend
npm test
npm run build
```

---

## Security & Quota Protections
- **Auth:** Firebase ID token verification on every `/api/me/*`, `/api/choreograph`, and `/api/routes/optimize` endpoint with exponential auth-failure backoff.
- **Rate Limiting & Caching:** IP and per-UID rate limits (`ratelimit.py`) plus a 120-second in-memory TTL route cache (`pipeline.py`) to protect free-tier external quotas.
- **Validation & Headers:** Strict Pydantic v2 `extra="forbid"` schemas, CORS allowlisting, `X-Content-Type-Options: nosniff`, and `X-Frame-Options: DENY`.

---

## Attributions
- Map tiles & styling: [OpenFreeMap](https://openfreemap.org/) & OpenStreetMap contributors
- Air quality & boundary-layer data: [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api) (CC BY 4.0) & CAMS
