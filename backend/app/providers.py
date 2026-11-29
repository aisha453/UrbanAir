from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from math import atan2, cos, radians, sin, sqrt
from urllib.parse import quote
import httpx

from .schemas import GuidanceStep, HourlyPoint, PlaceSuggestion, TrafficSegment, TravelMode

logger = logging.getLogger("urbanair.providers")

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPEN_METEO_WX_URL = "https://api.open-meteo.com/v1/forecast"
PHOTON_URL = "https://photon.komoot.io/api/"
OSRM_URL = "https://router.project-osrm.org/route/v1"
TOMTOM_SEARCH_URL = "https://api.tomtom.com/search/2/search"
TOMTOM_GEOCODE_URL = "https://api.tomtom.com/search/2/geocode"
TOMTOM_ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute"
_HTTP_HEADERS = {"User-Agent": "UrbanAir-CommuteDose/1.0"}

CITY_COORDS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "gurugram": (28.4595, 77.0266),
    "noida": (28.5355, 77.3910),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "kolkata": (22.5726, 88.3639),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "bhubaneswar": (20.2961, 85.8245),
}


@dataclass(frozen=True)
class RouteEstimate:
    distance_km: float
    duration_min: float
    source: str


@dataclass
class RawCandidateRoute:
    route_id: str
    distance_m: int
    travel_time_s: int
    traffic_delay_s: int
    traffic_length_m: int
    departure_time: str | None
    arrival_time: str | None
    coordinates: list[list[float]]  # [[lon, lat], ...]
    traffic_segments: list[TrafficSegment] = field(default_factory=list)
    instructions: list[GuidanceStep] = field(default_factory=list)
    source: str = "tomtom"


@dataclass(frozen=True)
class PointAirMetrics:
    lat: float
    lon: float
    current_us_aqi: float
    current_pm25: float
    avg_us_aqi_past_n_days: float
    avg_pm25_past_n_days: float
    avg_pm10_past_n_days: float
    avg_no2_past_n_days: float


class OpenAQAdapter:
    """Placeholder interface for future OpenAQ v3 ground-sensor verification."""

    async def verify_point(self, lat: float, lon: float) -> dict | None:  # pragma: no cover - stub
        return None


def _inversion_risk(blh_m: float) -> str:
    if blh_m < 300:
        return "high"
    if blh_m < 650:
        return "moderate"
    return "low"


def _synthetic_hourly_fallback() -> list[HourlyPoint]:
    profile = {
        6: (165.0, 140.0), 7: (190.0, 160.0), 8: (205.0, 210.0), 9: (155.0, 380.0),
        10: (110.0, 680.0), 11: (88.0, 950.0), 12: (76.0, 1180.0), 13: (72.0, 1250.0),
        14: (70.0, 1280.0), 15: (74.0, 1150.0), 16: (85.0, 880.0), 17: (115.0, 520.0),
        18: (150.0, 310.0), 19: (178.0, 220.0), 20: (190.0, 180.0), 21: (185.0, 165.0),
        22: (175.0, 150.0),
    }
    return [
        HourlyPoint(
            hour=h,
            time_label=f"{h:02d}:00",
            pm25_ug_m3=profile.get(h, (145.0, 170.0))[0],
            boundary_layer_m=profile.get(h, (145.0, 170.0))[1],
            inversion_risk=_inversion_risk(profile.get(h, (145.0, 170.0))[1]),
        )
        for h in range(24)
    ]


async def geocode_city_or_place(query: str) -> tuple[float, float, str]:
    cleaned = query.strip()
    if cleaned.lower() in CITY_COORDS:
        lat, lon = CITY_COORDS[cleaned.lower()]
        return lat, lon, cleaned.title()

    try:
        async with httpx.AsyncClient(timeout=6.0, headers=_HTTP_HEADERS) as client:
            resp = await client.get(PHOTON_URL, params={"q": cleaned, "limit": 1})
            resp.raise_for_status()
            features = resp.json().get("features") or []
            if features:
                lon, lat = features[0]["geometry"]["coordinates"]
                props = features[0].get("properties", {})
                label = props.get("city") or props.get("name") or cleaned
                return float(lat), float(lon), str(label)
    except Exception as exc:
        logger.warning("Photon geocoding fallback for %r: %s", cleaned, exc)

    return (*CITY_COORDS["delhi"], cleaned or "Delhi")


async def autocomplete_places(query: str) -> list[PlaceSuggestion]:
    """TomTom Fuzzy Search typeahead with Photon fallback when TOMTOM_API_KEY is absent."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    tomtom_key = os.getenv("TOMTOM_API_KEY", "").strip()
    if tomtom_key:
        url = f"{TOMTOM_SEARCH_URL}/{quote(cleaned, safe='')}.json"
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    url,
                    params={"key": tomtom_key, "typeahead": "true", "limit": 5},
                )
                resp.raise_for_status()
                results = resp.json().get("results") or []
                suggestions: list[PlaceSuggestion] = []
                for idx, item in enumerate(results):
                    pos = item.get("position") or {}
                    addr = (item.get("address") or {}).get("freeformAddress") or cleaned
                    poi_name = (item.get("poi") or {}).get("name")
                    if "lat" in pos and "lon" in pos:
                        suggestions.append(
                            PlaceSuggestion(
                                id=str(item.get("id") or f"tt-{idx}"),
                                label=poi_name or addr,
                                address=addr,
                                lat=float(pos["lat"]),
                                lon=float(pos["lon"]),
                            )
                        )
                if suggestions:
                    return suggestions
        except Exception as exc:
            logger.warning("TomTom autocomplete fallback for %r: %s", cleaned, exc)

    try:
        async with httpx.AsyncClient(timeout=6.0, headers=_HTTP_HEADERS) as client:
            resp = await client.get(PHOTON_URL, params={"q": cleaned, "limit": 5})
            resp.raise_for_status()
            features = resp.json().get("features") or []
            out: list[PlaceSuggestion] = []
            for idx, feat in enumerate(features):
                lon, lat = feat["geometry"]["coordinates"]
                props = feat.get("properties") or {}
                parts = [p for p in (props.get("name"), props.get("city"), props.get("country")) if p]
                addr = ", ".join(dict.fromkeys(parts)) or cleaned
                out.append(
                    PlaceSuggestion(
                        id=f"ph-{idx}",
                        label=props.get("name") or addr,
                        address=addr,
                        lat=float(lat),
                        lon=float(lon),
                    )
                )
            if out:
                return out
    except Exception as exc:
        logger.warning("Photon autocomplete fallback for %r: %s", cleaned, exc)

    lat, lon, label = await geocode_city_or_place(cleaned)
    return [PlaceSuggestion(id="city-0", label=label, address=label, lat=lat, lon=lon)]


async def geocode_address(address: str) -> PlaceSuggestion:
    cleaned = address.strip()
    tomtom_key = os.getenv("TOMTOM_API_KEY", "").strip()
    if tomtom_key:
        url = f"{TOMTOM_GEOCODE_URL}/{quote(cleaned, safe='')}.json"
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(url, params={"key": tomtom_key, "limit": 1})
                resp.raise_for_status()
                results = resp.json().get("results") or []
                if results:
                    pos = results[0]["position"]
                    freeform = (results[0].get("address") or {}).get("freeformAddress") or cleaned
                    return PlaceSuggestion(
                        id=str(results[0].get("id") or "tt-geo"),
                        label=freeform,
                        address=freeform,
                        lat=float(pos["lat"]),
                        lon=float(pos["lon"]),
                    )
        except Exception as exc:
            logger.warning("TomTom geocode fallback for %r: %s", cleaned, exc)

    lat, lon, label = await geocode_city_or_place(cleaned)
    return PlaceSuggestion(id="geo-fallback", label=label, address=label, lat=lat, lon=lon)


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    dlat = radians(b[0] - a[0])
    dlon = radians(b[1] - a[1])
    x = sin(dlat / 2) ** 2 + cos(radians(a[0])) * cos(radians(b[0])) * sin(dlon / 2) ** 2
    return r * 2 * atan2(sqrt(x), sqrt(1 - x))


async def fetch_candidate_routes(
    origin: tuple[float, float],
    dest: tuple[float, float],
    travel_mode: TravelMode = "car",
) -> list[RawCandidateRoute]:
    """TomTom Routing v1 (up to 4 routes with live traffic + guidance), with OSRM fallback."""
    o_lat, o_lon = origin
    d_lat, d_lon = dest
    tomtom_key = os.getenv("TOMTOM_API_KEY", "").strip()

    if tomtom_key:
        url = f"{TOMTOM_ROUTE_URL}/{o_lat},{o_lon}:{d_lat},{d_lon}/json"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    url,
                    params={
                        "key": tomtom_key,
                        "maxAlternatives": 3,
                        "traffic": "true",
                        "computeTravelTimeFor": "all",
                        "sectionType": "traffic",
                        "instructionsType": "text",
                        "routeType": "fastest",
                        "travelMode": travel_mode,
                    },
                )
                resp.raise_for_status()
                raw_routes = resp.json().get("routes") or []
                parsed: list[RawCandidateRoute] = []
                for idx, route in enumerate(raw_routes):
                    summary = route.get("summary") or {}
                    points = (route.get("legs") or [{}])[0].get("points") or []
                    coords = [[float(p["longitude"]), float(p["latitude"])] for p in points]
                    if len(coords) < 2:
                        continue
                    traffic_secs = [
                        TrafficSegment(
                            start_index=int(s.get("startPointIndex", 0)),
                            end_index=int(s.get("endPointIndex", 0)),
                            delay_seconds=int(s.get("delayInSeconds", 0)),
                            magnitude=int(s.get("magnitudeOfDelay", 0)),
                            category=str(s.get("simpleCategory") or "OTHER"),
                            effective_speed_kmh=s.get("effectiveSpeedInKmh"),
                        )
                        for s in (route.get("sections") or [])
                        if s.get("sectionType") == "TRAFFIC"
                    ]
                    steps = [
                        GuidanceStep(
                            offset_m=int(st.get("routeOffsetInMeters", 0)),
                            travel_time_s=int(st.get("travelTimeInSeconds", 0)),
                            lat=float((st.get("point") or {}).get("latitude", o_lat)),
                            lon=float((st.get("point") or {}).get("longitude", o_lon)),
                            message=str(st.get("message") or st.get("combinedMessage") or "Continue"),
                            street=st.get("street"),
                        )
                        for st in ((route.get("guidance") or {}).get("instructions") or [])
                    ]
                    parsed.append(
                        RawCandidateRoute(
                            route_id=f"route-{idx + 1}",
                            distance_m=int(summary.get("lengthInMeters", 0)),
                            travel_time_s=int(summary.get("travelTimeInSeconds", 0)),
                            traffic_delay_s=int(summary.get("trafficDelayInSeconds", 0)),
                            traffic_length_m=int(summary.get("trafficLengthInMeters", 0)),
                            departure_time=summary.get("departureTime"),
                            arrival_time=summary.get("arrivalTime"),
                            coordinates=coords,
                            traffic_segments=traffic_secs,
                            instructions=steps,
                            source="tomtom",
                        )
                    )
                if parsed:
                    return parsed
        except Exception as exc:
            logger.warning("TomTom routing fallback: %s", exc)

    # OSRM fallback (car/foot/bike) when TOMTOM_API_KEY is unset or unavailable
    osrm_profile = {"car": "driving", "pedestrian": "foot", "bicycle": "bike"}[travel_mode]
    osrm_url = f"{OSRM_URL}/{osrm_profile}/{o_lon},{o_lat};{d_lon},{d_lat}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                osrm_url,
                params={"alternatives": "true", "overview": "full", "geometries": "geojson", "steps": "true"},
            )
            resp.raise_for_status()
            routes = resp.json().get("routes") or []
            out: list[RawCandidateRoute] = []
            for idx, r in enumerate(routes[:4]):
                coords = r["geometry"]["coordinates"]
                steps: list[GuidanceStep] = []
                offset = 0
                for step in (r.get("legs") or [{}])[0].get("steps", []):
                    man = step.get("maneuver") or {}
                    loc = man.get("location") or [o_lon, o_lat]
                    road = step.get("name") or ""
                    action = f"{man.get('type', 'continue').replace('_', ' ').title()}"
                    if man.get("modifier"):
                        action += f" {man['modifier']}"
                    msg = f"{action} onto {road}" if road else action
                    steps.append(
                        GuidanceStep(
                            offset_m=offset,
                            travel_time_s=int(step.get("duration", 0)),
                            lat=float(loc[1]),
                            lon=float(loc[0]),
                            message=msg,
                            street=road or None,
                        )
                    )
                    offset += int(step.get("distance", 0))
                out.append(
                    RawCandidateRoute(
                        route_id=f"route-{idx + 1}",
                        distance_m=int(r.get("distance", 0)),
                        travel_time_s=int(r.get("duration", 0)),
                        traffic_delay_s=0,
                        traffic_length_m=0,
                        departure_time=None,
                        arrival_time=None,
                        coordinates=coords,
                        traffic_segments=[],
                        instructions=steps,
                        source="osrm_fallback",
                    )
                )
            if out:
                return out
    except Exception as exc:
        logger.warning("OSRM multi-route fallback: %s", exc)

    # Final geometric fallback if offline
    dist_km = max(1.0, _haversine_km(origin, dest) * 1.3)
    speed_kmh = {"car": 22.0, "pedestrian": 4.5, "bicycle": 14.0}[travel_mode]
    dur_s = int((dist_km / speed_kmh) * 3600)
    mid_lat = round((o_lat + d_lat) / 2, 5)
    mid_lon = round((o_lon + d_lon) / 2, 5)
    return [
        RawCandidateRoute(
            route_id="route-1",
            distance_m=int(dist_km * 1000),
            travel_time_s=dur_s,
            traffic_delay_s=0,
            traffic_length_m=0,
            departure_time=None,
            arrival_time=None,
            coordinates=[[o_lon, o_lat], [mid_lon, mid_lat], [d_lon, d_lat]],
            instructions=[
                GuidanceStep(offset_m=0, travel_time_s=dur_s, lat=o_lat, lon=o_lon, message="Head toward destination")
            ],
            source="osrm_fallback",
        )
    ]


def sample_route_coordinates(coords: list[list[float]], n: int = 4) -> list[tuple[float, float]]:
    """Sample N evenly spaced (lat, lon) points along a GeoJSON [lon, lat] polyline."""
    if not coords:
        return []
    if len(coords) <= n:
        return [(c[1], c[0]) for c in coords]
    indices = sorted({round(i * (len(coords) - 1) / (n - 1)) for i in range(n)})
    return [(coords[i][1], coords[i][0]) for i in indices]


def dedupe_grid_key(lat: float, lon: float) -> tuple[float, float]:
    return (round(lat, 2), round(lon, 2))


def _mean_valid(values: list) -> float:
    nums = [float(v) for v in values if v is not None]
    return round(sum(nums) / len(nums), 1) if nums else 0.0


def _parse_open_meteo_location(obj: dict, lat: float, lon: float, past_days: int) -> PointAirMetrics:
    current = obj.get("current") or {}
    hourly = obj.get("hourly") or {}
    times = hourly.get("time") or []
    cur_time = str(current.get("time") or "")

    # Slice hourly arrays strictly up to the current timestamp to isolate the past N-day rolling window
    cutoff_idx = len(times)
    if cur_time and times:
        for i, ts in enumerate(times):
            if str(ts) > cur_time:
                cutoff_idx = i
                break
    else:
        cutoff_idx = min(len(times), past_days * 24)

    start_idx = max(0, cutoff_idx - (past_days * 24))
    aqi_slice = (hourly.get("us_aqi") or [])[start_idx:cutoff_idx]
    pm25_slice = (hourly.get("pm2_5") or [])[start_idx:cutoff_idx]
    pm10_slice = (hourly.get("pm10") or [])[start_idx:cutoff_idx]
    no2_slice = (hourly.get("nitrogen_dioxide") or [])[start_idx:cutoff_idx]

    cur_aqi = float(current.get("us_aqi") if current.get("us_aqi") is not None else (_mean_valid(aqi_slice[-3:]) or 95.0))
    cur_pm25 = float(current.get("pm2_5") if current.get("pm2_5") is not None else (_mean_valid(pm25_slice[-3:]) or 35.0))

    return PointAirMetrics(
        lat=lat,
        lon=lon,
        current_us_aqi=round(cur_aqi, 1),
        current_pm25=round(cur_pm25, 1),
        avg_us_aqi_past_n_days=_mean_valid(aqi_slice) or round(cur_aqi, 1),
        avg_pm25_past_n_days=_mean_valid(pm25_slice) or round(cur_pm25, 1),
        avg_pm10_past_n_days=_mean_valid(pm10_slice),
        avg_no2_past_n_days=_mean_valid(no2_slice),
    )


async def fetch_batched_air_quality(
    points: list[tuple[float, float]],
    past_days: int = 7,
) -> dict[tuple[float, float], PointAirMetrics]:
    """Batch deduplicated sample coordinates across all candidate routes into ONE Open-Meteo call."""
    unique_keys: list[tuple[float, float]] = list(dict.fromkeys(dedupe_grid_key(lat, lon) for lat, lon in points))
    if not unique_keys:
        return {}

    lat_csv = ",".join(str(k[0]) for k in unique_keys)
    lon_csv = ",".join(str(k[1]) for k in unique_keys)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                OPEN_METEO_AQ_URL,
                params={
                    "latitude": lat_csv,
                    "longitude": lon_csv,
                    "hourly": "us_aqi,pm2_5,pm10,nitrogen_dioxide,ozone",
                    "current": "us_aqi,pm2_5,pm10,nitrogen_dioxide",
                    "past_days": past_days,
                    "forecast_days": 1,
                    "timezone": "auto",
                },
            )
            resp.raise_for_status()
            payload = resp.json()

        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) == len(unique_keys):
            return {
                key: _parse_open_meteo_location(loc, key[0], key[1], past_days)
                for key, loc in zip(unique_keys, locations)
            }
    except Exception as exc:
        logger.warning("Open-Meteo batched air fallback (%d pts): %s", len(unique_keys), exc)

    return {
        key: PointAirMetrics(
            lat=key[0],
            lon=key[1],
            current_us_aqi=115.0,
            current_pm25=42.0,
            avg_us_aqi_past_n_days=108.0,
            avg_pm25_past_n_days=39.0,
            avg_pm10_past_n_days=78.0,
            avg_no2_past_n_days=24.0,
        )
        for key in unique_keys
    }


async def fetch_hourly_air_and_blh(lat: float, lon: float) -> list[HourlyPoint]:
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            aq_req = client.get(
                OPEN_METEO_AQ_URL,
                params={"latitude": lat, "longitude": lon, "hourly": "pm2_5", "forecast_days": 1, "timezone": "auto"},
            )
            wx_req = client.get(
                OPEN_METEO_WX_URL,
                params={"latitude": lat, "longitude": lon, "hourly": "boundary_layer_height", "forecast_days": 1, "timezone": "auto"},
            )
            aq_resp, wx_resp = await asyncio.gather(aq_req, wx_req)
            aq_resp.raise_for_status()
            wx_resp.raise_for_status()

        pm_vals = aq_resp.json().get("hourly", {}).get("pm2_5") or []
        blh_vals = wx_resp.json().get("hourly", {}).get("boundary_layer_height") or []
        if len(pm_vals) >= 24 and len(blh_vals) >= 24:
            return [
                HourlyPoint(
                    hour=h,
                    time_label=f"{h:02d}:00",
                    pm25_ug_m3=round(float(pm_vals[h] if pm_vals[h] is not None else 85.0), 1),
                    boundary_layer_m=round(float(blh_vals[h] if blh_vals[h] is not None else 500.0), 0),
                    inversion_risk=_inversion_risk(float(blh_vals[h] if blh_vals[h] is not None else 500.0)),
                )
                for h in range(24)
            ]
    except Exception as exc:
        logger.warning("Open-Meteo fallback for (%.3f, %.3f): %s", lat, lon, exc)

    return _synthetic_hourly_fallback()


async def estimate_route(origin_coords: tuple[float, float], dest_coords: tuple[float, float]) -> RouteEstimate:
    o_lat, o_lon = origin_coords
    d_lat, d_lon = dest_coords
    url = f"{OSRM_URL}/driving/{o_lon},{o_lat};{d_lon},{d_lat}"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(url, params={"overview": "false"})
            resp.raise_for_status()
            routes = resp.json().get("routes") or []
            if routes:
                return RouteEstimate(
                    max(0.5, round(routes[0]["distance"] / 1000.0, 2)),
                    max(3.0, round(routes[0]["duration"] / 60.0, 1)),
                    "osrm",
                )
    except Exception as exc:
        logger.warning("OSRM routing fallback: %s", exc)

    dist_km = max(1.0, round(_haversine_km(origin_coords, dest_coords) * 1.35, 2))
    return RouteEstimate(dist_km, round((dist_km / 20.0) * 60.0, 1), "fallback")
