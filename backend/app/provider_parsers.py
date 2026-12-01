from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, cos, radians, sin, sqrt
from typing import Literal

from .schemas import (
    GuidanceStep,
    HourlyPoint,
    PlaceSuggestion,
    TrafficSegment,
    TravelMode,
)

CITY_COORDS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "gurugram": (28.4595, 77.0266),
    "noida": (28.5355, 77.3910),
    "mumbai": (19.0760, 72.8777),
    "navi mumbai": (19.0330, 73.0297),
    "thane": (19.2183, 72.9781),
    "pune": (18.5204, 73.8567),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "kolkata": (22.5726, 88.3639),
    "howrah": (22.5958, 88.2636),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "bhubaneswar": (20.2961, 85.8245),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
    "lucknow": (26.8467, 80.9462),
    "patna": (25.5941, 85.1376),
    "chandigarh": (30.7333, 76.7794),
    "kochi": (9.9312, 76.2673),
    "indore": (22.7196, 75.8577),
    "bhopal": (23.2599, 77.4126),
    "nagpur": (21.1458, 79.0882),
    "guwahati": (26.1445, 91.7362),
    "surat": (21.1702, 72.8311),
}


def match_city_fallback(query: str) -> tuple[float, float, str]:
    """Match an exact or embedded known city name before defaulting to Delhi."""
    cleaned = query.strip()
    lowered = cleaned.lower()
    if lowered in CITY_COORDS:
        lat, lon = CITY_COORDS[lowered]
        return lat, lon, cleaned.title()
    for city_name, coords in CITY_COORDS.items():
        if city_name in lowered:
            return coords[0], coords[1], cleaned or city_name.title()
    return (*CITY_COORDS["delhi"], cleaned or "Delhi")


@dataclass(frozen=True)
class RouteEstimate:
    """Point-to-point distance and duration estimate."""

    distance_km: float
    duration_min: float
    source: str


@dataclass
class RawCandidateRoute:
    """Normalized candidate route polyline, traffic segments, and guidance steps."""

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
    """Current and rolling N-day air quality summary for a sampled coordinate."""

    lat: float
    lon: float
    current_us_aqi: float
    current_pm25: float
    avg_us_aqi_past_n_days: float
    avg_pm25_past_n_days: float
    avg_pm10_past_n_days: float
    avg_no2_past_n_days: float


def _inversion_risk(blh_m: float) -> Literal["high", "moderate", "low"]:
    if blh_m < 300:
        return "high"
    if blh_m < 650:
        return "moderate"
    return "low"


def _synthetic_hourly_fallback() -> list[HourlyPoint]:
    """Deterministic 24h urban PM2.5 + boundary-layer profile used when live weather/AQ calls fail."""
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


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Compute great-circle distance in kilometers between two (lat, lon) pairs."""
    r = 6371.0
    dlat = radians(b[0] - a[0])
    dlon = radians(b[1] - a[1])
    x = sin(dlat / 2) ** 2 + cos(radians(a[0])) * cos(radians(b[0])) * sin(dlon / 2) ** 2
    return r * 2 * atan2(sqrt(x), sqrt(1 - x))


def sample_route_coordinates(coords: list[list[float]], n: int = 4) -> list[tuple[float, float]]:
    """Sample N evenly spaced (lat, lon) points along a GeoJSON [lon, lat] polyline."""
    if not coords:
        return []
    if len(coords) <= n:
        return [(c[1], c[0]) for c in coords]
    indices = sorted({round(i * (len(coords) - 1) / (n - 1)) for i in range(n)})
    return [(coords[i][1], coords[i][0]) for i in indices]


def dedupe_grid_key(lat: float, lon: float) -> tuple[float, float]:
    """Snap coordinates to a ~1.1 km (0.01 deg) grid key for batched air quality queries."""
    return (round(lat, 2), round(lon, 2))


def _mean_valid(values: list) -> float:
    nums = [float(v) for v in values if v is not None]
    return round(sum(nums) / len(nums), 1) if nums else 0.0


def parse_tomtom_suggestions(results: list[dict], cleaned: str) -> list[PlaceSuggestion]:
    """Parse TomTom Fuzzy Search results into normalized place suggestions."""
    suggestions: list[PlaceSuggestion] = []
    for idx, item in enumerate(results):
        pos = item.get("position") or {}
        if "lat" not in pos or "lon" not in pos:
            continue
        addr = (item.get("address") or {}).get("freeformAddress") or cleaned
        poi_name = (item.get("poi") or {}).get("name")
        suggestions.append(
            PlaceSuggestion(
                id=str(item.get("id") or f"tt-{idx}"),
                label=poi_name or addr,
                address=addr,
                lat=float(pos["lat"]),
                lon=float(pos["lon"]),
            )
        )
    return suggestions


def parse_photon_suggestions(features: list[dict], cleaned: str) -> list[PlaceSuggestion]:
    """Parse Photon GeoJSON features into normalized place suggestions."""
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
    return out


def parse_nominatim_suggestions(items: list[dict], cleaned: str) -> list[PlaceSuggestion]:
    """Parse OpenStreetMap Nominatim search results into normalized place suggestions."""
    out: list[PlaceSuggestion] = []
    for idx, item in enumerate(items):
        if "lat" not in item or "lon" not in item:
            continue
        display = str(item.get("display_name") or cleaned)
        short_label = str(item.get("name") or display.split(",")[0]).strip() or cleaned
        out.append(
            PlaceSuggestion(
                id=f"nom-{idx}",
                label=short_label,
                address=display,
                lat=float(item["lat"]),
                lon=float(item["lon"]),
            )
        )
    return out


def parse_tomtom_routes(raw_routes: list[dict], o_lat: float, o_lon: float) -> list[RawCandidateRoute]:
    """Extract polylines, traffic sections, and turn-by-turn steps from TomTom Routing v1."""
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
    return parsed


def parse_osrm_routes(routes: list[dict], o_lat: float, o_lon: float) -> list[RawCandidateRoute]:
    """Extract GeoJSON polylines and turn-by-turn maneuvers from OSRM fallback responses."""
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
    return out


def build_offline_route_fallback(
    origin: tuple[float, float],
    dest: tuple[float, float],
    travel_mode: TravelMode,
) -> list[RawCandidateRoute]:
    """Create a synthetic straight-line route when both TomTom and OSRM are unreachable."""
    o_lat, o_lon = origin
    d_lat, d_lon = dest
    dist_km = max(1.0, haversine_km(origin, dest) * 1.3)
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


def _parse_open_meteo_location(obj: dict, lat: float, lon: float, past_days: int) -> PointAirMetrics:
    """Slice Open-Meteo hourly arrays up to current timestamp to isolate the past N-day rolling window."""
    current = obj.get("current") or {}
    hourly = obj.get("hourly") or {}
    times = hourly.get("time") or []
    cur_time = str(current.get("time") or "")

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

    raw_aqi = current.get("us_aqi")
    raw_pm25 = current.get("pm2_5")
    cur_aqi = float(raw_aqi) if raw_aqi is not None else (_mean_valid(aqi_slice[-3:]) or 95.0)
    cur_pm25 = float(raw_pm25) if raw_pm25 is not None else (_mean_valid(pm25_slice[-3:]) or 35.0)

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
