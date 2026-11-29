# APIs, URLs & Credentials Tracker — UrbanAir

> Reference this file during both backend and frontend phases. **Backend works with free keyless defaults for air quality & routing**, while **Firebase** (for Auth) and **Groq / Ollama / Gemini** (for natural-language constraint parsing & explanation, tried in that order) handle auth and LLM fallback.

## 1. Required for Backend Phase

| Service | Purpose | Env Variable / File | How to Get / Notes |
| :--- | :--- | :--- | :--- |
| **Firebase Auth (Admin)** | Verify user Firebase ID tokens on every `/api/*` request | `FIREBASE_CREDENTIALS_JSON` (inline JSON) or `FIREBASE_SERVICE_ACCOUNT_PATH` (path to JSON), plus `FIREBASE_PROJECT_ID` | Firebase Console → Project Settings → Service Accounts → Generate new private key |
| **Groq API (Primary LLM)** | Fast constraint parsing & routine trade-off explanations | `GROQ_API_KEY`, optional `GROQ_MODEL` (default `llama-3.3-70b-versatile`) | `https://console.groq.com/keys` — used first whenever key & required model are available |
| **Ollama (Local Fallback LLM)** | Offline/local fallback when Groq is unavailable | `OLLAMA_BASE_URL` (default `http://localhost:11434`), `OLLAMA_MODEL` | Local Ollama daemon (`ollama serve`) with a pulled model (e.g., `llama3.1:8b` or `qwen2.5:7b`) |
| **Gemini API (Last-Resort LLM)** | Cloud fallback only if both Groq and Ollama are unavailable | `GEMINI_API_KEY`, optional `GEMINI_MODEL` | Google AI Studio (`https://aistudio.google.com/apikey`). *Final safety net:* deterministic parser runs if all 3 are unavailable |

## 2. Free Keyless Defaults (Already Ready, No Key Needed)

| Service | Endpoint URL | Purpose |
| :--- | :--- | :--- |
| **Open-Meteo Air Quality** | `https://air-quality-api.open-meteo.com/v1/air-quality` | Hourly `pm2_5`, `pm10`, `nitrogen_dioxide` forecast |
| **Open-Meteo Weather** | `https://api.open-meteo.com/v1/forecast` | Hourly `boundary_layer_height` (morning inversion) + wind speed |
| **Photon (Komoot / OSM)** | `https://photon.komoot.io/api/` | Geocoding place names to lat/lon |
| **OSRM Public Demo** | `https://router.project-osrm.org/route/v1/` | Road & walking distance/duration estimation |

## 3. Optional Upgrades (Provide Later if Desired)

| Service | Purpose | Env Variable |
| :--- | :--- | :--- |
| **OpenAQ v3 API** | Real-time ground station PM2.5 calibration | `OPENAQ_API_KEY` |
| **WAQI / AQICN API** | Live station AQI lookup | `WAQI_TOKEN` |
| **TomTom Search & Routing v1** | Autocomplete, geocoding, alternative routes, live traffic delays, turn-by-turn steps | `TOMTOM_API_KEY` | `https://developer.tomtom.com/` (free tier, proxied via backend only; falls back to Photon/OSRM when unset) |

## 4. Required Later for Frontend Phase (Phase 2)

| Service | Purpose | Env Variables (`frontend/.env`) |
| :--- | :--- | :--- |
| **Firebase Web SDK** | User sign-in (`Google` / `Email+Password`) | `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID` |
| **Backend URL** | FastAPI base URL | `VITE_API_BASE_URL` (default `http://localhost:8000`) |
