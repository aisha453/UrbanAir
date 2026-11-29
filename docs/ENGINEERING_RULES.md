# Engineering & Security Rules — UrbanAir

> Single source of truth for security, reliability, and product-readiness across `backend/` and `frontend/`. Refer to this alongside [BACKEND_ARCHITECTURE.md](./BACKEND_ARCHITECTURE.md), [FRONTEND_ARCHITECTURE.md](./FRONTEND_ARCHITECTURE.md), and [APIS_AND_KEYS.md](./APIS_AND_KEYS.md).

---

## 1. Rate Limiting (Configurable, Tiered)

Implemented in [backend/app/ratelimit.py](../backend/app/ratelimit.py) and wired into [auth.py](../backend/app/auth.py) and [main.py](../backend/app/main.py). All limits are configurable via environment variables in `backend/.env`:

| Tier | Scope | Env Variables & Defaults | Behavior |
| :--- | :--- | :--- | :--- |
| **Auth failure backoff** | Per-IP + per-token prefix | `RATE_LIMIT_AUTH_FAIL_FREE=3`, `RATE_LIMIT_AUTH_FAIL_BASE_SEC=2`, `RATE_LIMIT_AUTH_FAIL_MAX_SEC=300` | Exponential backoff (`2s, 4s, 8s...` capped at `300s`) instead of permanent lockout; returns `429` with `Retry-After` and resets on valid auth. *(Firebase Auth enforces login/signup/password-reset limits on the identity provider side.)* |
| **Public endpoints** | `/health` (per-IP) | `RATE_LIMIT_PUBLIC_MAX=60` per `RATE_LIMIT_WINDOW_SEC=60` | Moderate sliding-window cap; returns `429` with `Retry-After`. |
| **Authenticated user routes** | `/api/*` (per `uid` + IP) | `RATE_LIMIT_AUTH_MAX=30` per `RATE_LIMIT_WINDOW_SEC=60` | Looser sliding-window limit per signed-in user. |

> *MVP note:* Currently uses an in-memory per-process store; upgrade `RateLimiter` to Redis when running multiple Uvicorn workers.

---

## 2. Strict Input Validation (Reject, Don't Sanitize)

Implemented in [backend/app/schemas.py](../backend/app/schemas.py) and [main.py](../backend/app/main.py):

- **Reject unknown fields:** All incoming request schemas (`HouseholdMember`, `HouseholdProfile`, `ChoreographRequest`, `CommitTripRequest`) set `ConfigDict(extra="forbid")` so unexpected fields fail with `422 Unprocessable Entity`.
- **Type, length, format & bounds:**
  - `prompt`: non-empty, 3–2000 chars, control bytes / `\x00` rejected.
  - `city` & member `name`: validated against `^[\w\s,.'-]{1,80}$` (rejects HTML/script/control characters).
  - `members`: capped at `max_length=15`; `max_walk_m` (`0..10000`), `lat` (`-90..90`), `lon` (`-180..180`), `departure_hour` (`0..23`), numeric trip values bounded.
  - `/api/trips/summary?days=...`: strictly enforced via `Query(default=7, ge=1, le=90)` (rejects out-of-range values with `422` instead of silently clamping).

---

## 3. Secrets & Repo Hygiene

- **No hardcoded secrets:** Source scan across `backend/app/` and `frontend/src/` confirmed zero embedded API keys, private keys, or tokens.
- **Server vs. Client boundary:** `GROQ_API_KEY`, `GEMINI_API_KEY`, and Firebase service account JSON stay strictly in `backend/.env` and are never exposed to `frontend/`. Only Firebase public Web SDK identifiers (`VITE_FIREBASE_*`) live in `frontend/.env`.
- **Git hygiene:** [.gitignore](../.gitignore) strictly excludes `.env`, `.env.*` (except `!.env.example`), `*firebase-adminsdk*.json`, `firebase-service-account.json`, `serviceAccountKey.json`, `*.pem`, `*.key`, `*.p12`, `.venv/`, `node_modules/`, `dist/`, and `*.db`.

---

## 4. Dependency Vulnerability Audits

- **Backend (`uv run --with pip-audit pip-audit`):** `0` known vulnerabilities found across `backend/.venv`.
- **Frontend (`npm audit`):** Initially reported 4 high-severity advisories on `@grpc/grpc-js <=1.13.5` (transitive via `firebase@11.x` Firestore compat). Upgraded [frontend/package.json](../frontend/package.json) to `firebase@^13.4.0` with `@grpc/grpc-js@^1.14.7` override → `npm audit` now reports **`found 0 vulnerabilities`** across 203 packages.
- **Ongoing rule:** Re-run `uv run --with pip-audit pip-audit` and `npm audit` before any release or dependency bump.

---

## 5. Error Handling & Information Leakage

- **No internal details in HTTP responses:**
  - [auth.py](../backend/app/auth.py) returns generic client messages (`"Authentication service is unavailable."` for `503`, `"Authentication required."` / `"Invalid or expired credentials."` for `401`) and never leaks `FIREBASE_SERVICE_ACCOUNT_PATH` or raw Firebase exceptions.
  - [main.py](../backend/app/main.py) catches unhandled exceptions in middleware, logs full tracebacks server-side via `logging`, and returns `{"detail": "Internal server error."}` (`500`).
- **Server-side observability:** Provider fallbacks (`providers.py`) and auth failures log structured warnings server-side instead of silently swallowing errors.

---

## 6. File Upload Safety

- **Current status:** UrbanAir currently exposes **zero** file-upload endpoints.
- **Mandatory rules if file uploads are added later:**
  1. Validate **magic bytes / file signature** and parsed content (never trust file extension or `Content-Type` header alone).
  2. Enforce strict **max byte size** before buffering/writing.
  3. Store uploads in **isolated object storage or outside the web root** with randomized UUID filenames (never user-supplied paths).
  4. Serve/store as non-executable (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`).

---

## 7. Additional Product-Ready Guardrails

- **Security headers:** Middleware in [main.py](../backend/app/main.py) sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- **Tight CORS:** Restricted to configured `CORS_ORIGINS`, explicit methods (`GET`, `POST`, `PUT`, `OPTIONS`), and headers (`Authorization`, `Content-Type`).
- **Deterministic physics boundary:** LLMs (`Groq -> Ollama -> Gemini`) only parse NL constraints and write explanations; Python ([dose.py](../backend/app/dose.py)) owns all $\mu\text{g}$ PM2.5 and $\text{CO}_2$ calculations.
