from __future__ import annotations

import logging
import os
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .auth import AuthUser, get_current_user, is_firebase_configured
from .choreograph import choreograph_commute
from .db import get_household, get_weekly_summary, log_trip, upsert_household
from .pipeline import route_pipeline
from .providers import autocomplete_places
from .ratelimit import limit_public
from .schemas import (
    ChoreographRequest,
    ChoreographResponse,
    CommitTripRequest,
    HouseholdProfile,
    OptimizeRouteRequest,
    OptimizeRouteResponse,
    PlaceSuggestion,
    TripLogItem,
    TripSummaryResponse,
)

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("urbanair.api")

app = FastAPI(title="UrbanAir CommuteDose API", version="0.1.0")

_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        response = JSONResponse(status_code=500, content={"detail": "Internal server error."})
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/health", dependencies=[Depends(limit_public)])
def health() -> dict:
    return {
        "ok": True,
        "firebase_configured": is_firebase_configured(),
        "tomtom_configured": bool(os.getenv("TOMTOM_API_KEY", "").strip()),
        "llm_keys": {
            "groq": bool(os.getenv("GROQ_API_KEY", "").strip()),
            "ollama_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            "gemini": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        },
    }


@app.get("/api/me/household", response_model=HouseholdProfile)
def read_household(user: AuthUser = Depends(get_current_user)) -> HouseholdProfile:
    saved = get_household(user.uid)
    return saved or HouseholdProfile()


@app.put("/api/me/household", response_model=HouseholdProfile)
def save_household(
    profile: HouseholdProfile,
    user: AuthUser = Depends(get_current_user),
) -> HouseholdProfile:
    return upsert_household(user.uid, profile)


@app.post("/api/choreograph", response_model=ChoreographResponse)
async def choreograph(
    req: ChoreographRequest,
    user: AuthUser = Depends(get_current_user),
) -> ChoreographResponse:
    saved = get_household(user.uid) if req.use_saved_household else None
    return await choreograph_commute(req, saved_household=saved)


@app.post("/api/trips/commit", response_model=TripLogItem)
def commit_trip(
    req: CommitTripRequest,
    user: AuthUser = Depends(get_current_user),
) -> TripLogItem:
    return log_trip(user.uid, req)


@app.get("/api/trips/summary", response_model=TripSummaryResponse)
def trip_summary(
    days: int = Query(default=7, ge=1, le=90),
    user: AuthUser = Depends(get_current_user),
) -> TripSummaryResponse:
    return get_weekly_summary(user.uid, days=days)


@app.get("/api/places/autocomplete", response_model=list[PlaceSuggestion])
async def places_autocomplete(
    q: str = Query(min_length=2, max_length=120),
    user: AuthUser = Depends(get_current_user),
) -> list[PlaceSuggestion]:
    return await autocomplete_places(q)


@app.post("/api/routes/optimize", response_model=OptimizeRouteResponse)
async def optimize_route(
    req: OptimizeRouteRequest,
    user: AuthUser = Depends(get_current_user),
) -> OptimizeRouteResponse:
    saved = get_household(user.uid) if req.use_saved_household else None
    return await route_pipeline.optimize(req, saved_household=saved)
