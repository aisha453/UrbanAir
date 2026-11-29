# Backend Architecture — UrbanAir / CommuteDose

> **Development order:** Build and test `backend/` first. Do not touch `frontend/` until all backend endpoints and physics/choreography tests pass.

## 1. Tech Stack (Minimal, Single-Service)

- **Runtime:** Python 3.14 (`uv` for dependencies & venv)
- **Framework:** FastAPI + Pydantic v2 + `httpx`
- **Auth:** `firebase-admin` (verifies Firebase ID tokens from `Authorization: Bearer <token>`)
- **Database:** Python stdlib `sqlite3` (`backend/urbanair.db`) for user household profiles and saved trip/dose logs
  - *Shortcut:* Single-file SQLite avoids external DB setup in MVP; swap to Firestore/Postgres only if deploying multi-instance.
- **LLM Chain (Primary → Fallbacks):**
  1. **Groq (Primary):** Fast OpenAI-compatible inference (`https://api.groq.com/openai/v1/chat/completions`, e.g. `llama-3.3-70b-versatile` or `llama-3.1-8b-instant`) when `GROQ_API_KEY` is set and model is available.
  2. **Ollama (Local Fallback):** Local OpenAI/Ollama REST call (`OLLAMA_BASE_URL`, default `http://localhost:11434`, e.g. `llama3.1:8b` / `qwen2.5:7b`) when Groq is unavailable or errors.
  3. **Gemini API (Last Resort Cloud Fallback):** Direct REST via `httpx` (`GEMINI_API_KEY`) if neither Groq nor Ollama is available.
  4. **Deterministic Rule Fallback:** Regex/keyword parser + template summary if no LLM responds, so the endpoint never crashes.
  - *Strict boundary:* LLMs only parse free-text constraints into JSON and explain **already-computed** physics outputs; Python (`dose.py`) owns all $\mu\text{g}$ and $\text{CO}_2$ math.

---

## 2. Folder Layout

```text
backend/
├── pyproject.toml
├── .env.example
├── app/
│   ├── main.py          # FastAPI app, CORS, router registration, /health
│   ├── auth.py          # Firebase ID token verification dependency
│   ├── db.py            # SQLite schema & CRUD (profiles, household members, trip logs)
│   ├── dose.py          # Deterministic PM2.5 inhaled dose (ug) + CO2/PM2.5 tailpipe math
│   ├── providers.py     # TomTom Search/Routing v1, batched Open-Meteo (current + 3-7d avg), Photon/OSRM fallbacks
│   ├── pipeline.py      # RoutePipelineService orchestrator (geocode -> routes -> air batch -> scorer -> AI)
│   ├── choreograph.py   # LLM chain (Groq -> Ollama -> Gemini -> deterministic) & NL constraint parser
│   └── schemas.py       # Pydantic request/response models
└── tests/
    ├── test_dose.py     # Unit tests for inhalation physics, masks, AC recirculate, inversions
    └── test_api.py      # FastAPI TestClient tests (mocked auth & external providers)
```

---

## 3. Core Domain Physics (`dose.py`)

Deterministic calculation per leg $i$ and household member $m$:

$$\text{Dose}_{m,i}\ (\mu\text{g}) = C_{\text{corridor}}(t_i) \times F_{\text{mode}} \times F_{\text{mask}} \times V_E(m, \text{mode}) \times \Delta t_i$$

- **$C_{\text{corridor}}(t_i)$** ($\mu\text{g/m}^3$): Hourly ambient PM2.5 from Open-Meteo (optionally calibrated against nearest OpenAQ/WAQI station) adjusted by morning/evening **boundary-layer height** (`boundary_layer_height` < 300 m amplifies kerbside trap) and congestion idling factor.
- **$F_{\text{mode}}$ (Infiltration / Shelter Factor)**:
  - `walk` / `cycle` / `open_auto`: `1.00` (with `open_auto` getting a kerbside tailpipe multiplier `1.20` during signal congestion)
  - `car_windows_open` / `non_ac_bus`: `0.85`
  - `car_ac_fresh`: `0.55`
  - `car_ac_recirculate`: `0.25`
  - `ac_metro`: `0.20`
- **$F_{\text{mask}}$**: `1.0` (none), `0.50` (surgical/cloth), `0.15` (fitted N95)
- **$V_E$ (Minute Ventilation Rate, $\text{m}^3/\text{min}$)**:
  - Seated (`car`, `auto`, `metro`, `bus`): adult `0.010`, child `0.007`, elderly `0.009`
  - Walking: adult `0.024`, child `0.016`, elderly `0.020`
  - Cycling: adult `0.042`
- **Two-Way Tailpipe Emissions Avoided**:
  - `solo_car` ($\approx 170\text{ g CO}_2/\text{km}$ + $\approx 0.025\text{ g PM}_{2.5}/\text{km}$), `auto_rickshaw` ($\approx 95\text{ g CO}_2/\text{km}$ + $\approx 0.040\text{ g PM}_{2.5}/\text{km}$), `metro` ($\approx 30\text{ g CO}_2/\text{km}$ indirect, `0` local tailpipe $\text{PM}_{2.5}$), `walk`/`cycle` (`0`).

---

## 4. API Endpoints (MVP Contract)

All `/api/*` routes (except `/health`) require `Authorization: Bearer <firebase_id_token>`.

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness + configured provider status (no auth) |
| `GET` | `/api/me/household` | Fetch user's saved household members & default commute constraints |
| `PUT` | `/api/me/household` | Upsert household members (age group, asthma/knee flags, max walk m, has car, N95) |
| `POST` | `/api/choreograph` | **Core endpoint:** takes free-text prompt or structured origin/dest/stops + departure time; returns 3 ranked routine cards (`baseline`, `low_dose_swap`, `low_emission_swap`), per-member $\mu\text{g}$ breakdown, $\text{CO}_2$/$\text{PM}_{2.5}$ avoided, hourly inversion curve, and GenAI explanation |
| `POST` | `/api/trips/commit` | Logs chosen routine to SQLite for weekly Clean Air Budget |
| `GET` | `/api/trips/summary` | Returns 7-day inhaled $\mu\text{g}$ avoided and tailpipe emissions saved |

---

## 5. Auth Flow (`auth.py`)

1. Frontend signs user in via Firebase Auth and attaches `Authorization: Bearer <idToken>`.
2. Backend verifies token using `firebase_admin.auth.verify_id_token(token)` and extracts `uid` + `email`.
3. For local unit tests only (`APP_ENV=test`), a dependency override injects a test `uid` — never enabled in dev/prod unless explicitly set in test harness.

---

## 6. Build & Verification Gate (Before Frontend)

Backend is complete when:
1. `uv run pytest` passes all dose-physics and API contract tests.
2. Live `POST /api/choreograph` works against Open-Meteo (and Gemini when key is set) via `curl` / `/docs` Swagger UI, returning the 3 side-by-side routine cards for the demo scenario (*school drop 8:15 AM + office 9:30 AM + grandma with asthma*).
