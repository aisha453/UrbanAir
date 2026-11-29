from __future__ import annotations

import json
import logging
import time
from threading import Lock

from .choreograph import run_llm_chain
from .dose import MASK_FACTOR, MODE_INFILTRATION, VENTILATION_M3_PER_MIN
from .providers import (
    RawCandidateRoute,
    dedupe_grid_key,
    fetch_batched_air_quality,
    fetch_candidate_routes,
    geocode_address,
    sample_route_coordinates,
)
from .schemas import (
    CandidateRoute,
    HouseholdMember,
    HouseholdProfile,
    MemberDose,
    OptimizeRouteRequest,
    OptimizeRouteResponse,
    PlaceSuggestion,
    RouteAirStats,
    TransportMode,
)

logger = logging.getLogger("urbanair.pipeline")


def _dose_mode_for_request(req: OptimizeRouteRequest) -> TransportMode:
    if req.travel_mode == "pedestrian":
        return "walk"
    if req.travel_mode == "bicycle":
        return "cycle"
    return "car_ac_recirculate" if req.ac_recirculate else "car_ac_fresh"


def _activity_for_mode(mode: TransportMode) -> str:
    if mode == "walk":
        return "walk"
    if mode == "cycle":
        return "cycle"
    return "seated"


def _deterministic_score(
    travel_time_min: float,
    traffic_delay_min: float,
    dose_ug: float,
    avg_aqi: float,
    max_aqi: float,
    health_priority: float,
    max_time: float,
    max_dose: float,
    max_avg_aqi: float,
) -> float:
    """Lower is better (0..100 weighted blend of health exposure + travel time/delay)."""
    norm_time = travel_time_min / max(1.0, max_time)
    norm_delay = min(1.0, traffic_delay_min / max(5.0, travel_time_min))
    norm_dose = dose_ug / max(1.0, max_dose)
    norm_hist = avg_aqi / max(1.0, max_avg_aqi)
    norm_peak = min(1.0, max_aqi / 300.0)

    time_score = 0.7 * norm_time + 0.3 * norm_delay
    health_score = 0.5 * norm_dose + 0.3 * norm_hist + 0.2 * norm_peak
    return round(((1.0 - health_priority) * time_score + health_priority * health_score) * 100.0, 2)


async def _resolve_place(
    query: str,
    lat: float | None,
    lon: float | None,
    picked_id: str,
) -> PlaceSuggestion:
    """Return picked autocomplete coordinates directly, or geocode the raw query."""
    if lat is not None and lon is not None:
        return PlaceSuggestion(
            id=picked_id,
            label=query,
            address=query,
            lat=float(lat),
            lon=float(lon),
        )
    return await geocode_address(query)


class RoutePipelineService:
    """Orchestrates geocoding, routing, batched air sampling, dosimetry, and AI selection."""

    def __init__(self, cache_ttl_sec: int = 120) -> None:
        """Initialize the pipeline with an in-memory TTL cache to protect free-tier quotas."""
        self._ttl = cache_ttl_sec
        self._lock = Lock()
        self._cache: dict[str, tuple[float, OptimizeRouteResponse]] = {}

    def clear_cache(self) -> None:
        """Clear all cached route optimization responses."""
        with self._lock:
            self._cache.clear()

    async def optimize(
        self,
        req: OptimizeRouteRequest,
        saved_household: HouseholdProfile | None = None,
    ) -> OptimizeRouteResponse:
        members = req.members or (saved_household.members if (req.use_saved_household and saved_household) else [])
        if not members:
            members = [HouseholdMember(name="You", age_group="adult")]

        cache_key = json.dumps(
            {
                "o": req.origin.lower(),
                "d": req.destination.lower(),
                "olat": req.origin_lat,
                "olon": req.origin_lon,
                "dlat": req.dest_lat,
                "dlon": req.dest_lon,
                "m": req.travel_mode,
                "p": req.past_days,
                "n95": req.has_n95,
                "recirc": req.ac_recirculate,
                "mem": [m.model_dump() for m in members],
            },
            sort_keys=True,
        )
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(cache_key)
            if hit and now - hit[0] < self._ttl:
                return hit[1]

        # Stage 1: Geocode origin & destination (if coordinates weren't picked from autocomplete)
        origin_place = await _resolve_place(req.origin, req.origin_lat, req.origin_lon, "picked-origin")
        dest_place = await _resolve_place(req.destination, req.dest_lat, req.dest_lon, "picked-dest")

        # Stage 2: Fetch candidate routes with live traffic & turn-by-turn guidance
        raw_routes: list[RawCandidateRoute] = await fetch_candidate_routes(
            (origin_place.lat, origin_place.lon),
            (dest_place.lat, dest_place.lon),
            travel_mode=req.travel_mode,
        )

        # Stage 3: Sample N=4 points per route, deduplicate on ~1.1km grid, batch 1 Open-Meteo call
        route_samples: list[list[tuple[float, float]]] = [
            sample_route_coordinates(r.coordinates, n=4) for r in raw_routes
        ]
        all_points = [pt for sample in route_samples for pt in sample]
        air_map = await fetch_batched_air_quality(all_points, past_days=req.past_days)

        # Stage 4: Merge route metrics, historical averages, and inhaled PM2.5 dose
        dose_mode = _dose_mode_for_request(req)
        activity = _activity_for_mode(dose_mode)
        mask_factor = MASK_FACTOR["n95" if req.has_n95 else "none"]
        infiltration = MODE_INFILTRATION[dose_mode]

        has_vulnerable = any(m.asthma or m.age_group in ("child", "elderly") for m in members)
        health_priority = 0.68 if (has_vulnerable or req.travel_mode != "car") else 0.52

        staged: list[dict] = []
        for idx, (r, pts) in enumerate(zip(raw_routes, route_samples)):
            metrics = [air_map[dedupe_grid_key(lat, lon)] for lat, lon in pts]
            cur_aqi = round(sum(m.current_us_aqi for m in metrics) / len(metrics), 1)
            cur_pm25 = round(sum(m.current_pm25 for m in metrics) / len(metrics), 1)
            avg_aqi = round(sum(m.avg_us_aqi_past_n_days for m in metrics) / len(metrics), 1)
            avg_pm25 = round(sum(m.avg_pm25_past_n_days for m in metrics) / len(metrics), 1)
            avg_pm10 = round(sum(m.avg_pm10_past_n_days for m in metrics) / len(metrics), 1)
            avg_no2 = round(sum(m.avg_no2_past_n_days for m in metrics) / len(metrics), 1)
            peak_pt = max(metrics, key=lambda m: m.current_us_aqi)

            dur_min = max(1.0, round(r.travel_time_s / 60.0, 1))
            delay_min = round(r.traffic_delay_s / 60.0, 1)
            dose_list = [
                MemberDose(
                    member_name=m.name,
                    dose_ug=round(cur_pm25 * infiltration * mask_factor * VENTILATION_M3_PER_MIN[activity][m.age_group] * dur_min, 2),
                )
                for m in members
            ]
            total_dose = round(sum(d.dose_ug for d in dose_list), 2)

            staged.append(
                {
                    "raw": r,
                    "label": f"Route {idx + 1}",
                    "distance_km": round(r.distance_m / 1000.0, 2),
                    "travel_time_min": dur_min,
                    "traffic_delay_min": delay_min,
                    "traffic_length_km": round(r.traffic_length_m / 1000.0, 2),
                    "air": RouteAirStats(
                        current_us_aqi=cur_aqi,
                        current_pm25=cur_pm25,
                        avg_us_aqi_past_n_days=avg_aqi,
                        avg_pm25_past_n_days=avg_pm25,
                        avg_pm10_past_n_days=avg_pm10,
                        avg_no2_past_n_days=avg_no2,
                        max_sample_aqi=peak_pt.current_us_aqi,
                        peak_lat=peak_pt.lat,
                        peak_lon=peak_pt.lon,
                        sampled_points=len(pts),
                    ),
                    "dose_list": dose_list,
                    "total_dose": total_dose,
                }
            )

        max_time = max(s["travel_time_min"] for s in staged)
        max_dose = max(s["total_dose"] for s in staged)
        max_hist = max(s["air"].avg_us_aqi_past_n_days for s in staged)

        for s in staged:
            s["score"] = _deterministic_score(
                s["travel_time_min"],
                s["traffic_delay_min"],
                s["total_dose"],
                s["air"].avg_us_aqi_past_n_days,
                s["air"].max_sample_aqi,
                health_priority,
                max_time,
                max_dose,
                max_hist,
            )

        # Deterministic best route as baseline & fallback
        det_best = min(staged, key=lambda s: s["score"])
        optimal_id = det_best["raw"].route_id

        # Stage 5: AI Decision Layer (Groq -> Ollama -> Gemini -> deterministic) in simple everyday English
        ai_candidates = [
            {
                "route_id": s["raw"].route_id,
                "label": s["label"],
                "distance_km": s["distance_km"],
                "travel_time_min": s["travel_time_min"],
                "traffic_delay_min": s["traffic_delay_min"],
                "current_us_aqi": s["air"].current_us_aqi,
                "avg_us_aqi_past_n_days": s["air"].avg_us_aqi_past_n_days,
                "max_sample_aqi": s["air"].max_sample_aqi,
                "inhaled_dose_ug": s["total_dose"],
                "mathematical_score_lower_is_better": s["score"],
            }
            for s in staged
        ]
        ai_messages = [
            {
                "role": "system",
                "content": (
                    "You help everyday people pick the healthiest, practical route. "
                    "Given candidate routes and traveler health needs, return JSON with keys: "
                    '{"optimal_route_id": "<route_id>", "summary": "<2 short sentences in simple everyday English>"}. '
                    "Use plain words anyone can understand—never use technical jargon like 'micro-exposure' or 'boundary layer'. "
                    "Only cite exact numbers from the input."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "travel_mode": req.travel_mode,
                        "past_days": req.past_days,
                        "travelers": [m.model_dump() for m in members],
                        "routes": ai_candidates,
                    }
                ),
            },
        ]
        raw_ai, ai_provider = await run_llm_chain(ai_messages, json_mode=True)
        summary_text = ""
        valid_ids = {s["raw"].route_id for s in staged}
        if raw_ai:
            try:
                parsed_ai = json.loads(raw_ai)
                picked = str(parsed_ai.get("optimal_route_id") or "")
                if picked in valid_ids:
                    optimal_id = picked
                summary_text = str(parsed_ai.get("summary") or "").strip()
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                logger.warning("AI route decision parse fallback to deterministic: %s", exc)
                ai_provider = "deterministic"

        if not summary_text:
            chosen = next(s for s in staged if s["raw"].route_id == optimal_id)
            summary_text = (
                f"{chosen['label']} is your best pick: it takes {chosen['travel_time_min']} minutes "
                f"({chosen['traffic_delay_min']} min traffic delay) with a {req.past_days}-day average "
                f"air score of {chosen['air'].avg_us_aqi_past_n_days} AQI and {chosen['total_dose']} ug of dust inhaled."
            )

        routes_out = [
            CandidateRoute(
                route_id=s["raw"].route_id,
                label=s["label"],
                is_optimal=(s["raw"].route_id == optimal_id),
                distance_km=s["distance_km"],
                travel_time_min=s["travel_time_min"],
                traffic_delay_min=s["traffic_delay_min"],
                traffic_length_km=s["traffic_length_km"],
                departure_time=s["raw"].departure_time,
                arrival_time=s["raw"].arrival_time,
                coordinates=s["raw"].coordinates,
                traffic_segments=s["raw"].traffic_segments,
                instructions=s["raw"].instructions,
                air=s["air"],
                inhaled_dose_ug=s["total_dose"],
                dose_by_member=s["dose_list"],
                health_traffic_score=s["score"],
                source="tomtom" if s["raw"].source == "tomtom" else "osrm_fallback",
            )
            for s in staged
        ]

        response = OptimizeRouteResponse(
            origin=origin_place,
            destination=dest_place,
            travel_mode=req.travel_mode,
            past_days=req.past_days,
            optimal_route_id=optimal_id,
            ai_provider_used=ai_provider,
            summary_text=summary_text,
            routes=routes_out,
        )
        with self._lock:
            self._cache[cache_key] = (now, response)
        return response


route_pipeline = RoutePipelineService()
