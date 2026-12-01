from __future__ import annotations

import asyncio
import logging
import os
from typing import Protocol
from urllib.parse import quote

import httpx

from .provider_parsers import (
    CITY_COORDS,
    PointAirMetrics,
    RawCandidateRoute,
    RouteEstimate,
    _inversion_risk,
    _parse_open_meteo_location,
    _synthetic_hourly_fallback,
    build_offline_route_fallback,
    dedupe_grid_key,
    haversine_km,
    match_city_fallback,
    parse_nominatim_suggestions,
    parse_osrm_routes,
    parse_photon_suggestions,
    parse_tomtom_routes,
    parse_tomtom_suggestions,
    sample_route_coordinates,
)
from .schemas import HourlyPoint, PlaceSuggestion, TravelMode

__all__ = [
    "CITY_COORDS",
    "PointAirMetrics",
    "RawCandidateRoute",
    "RouteEstimate",
    "_parse_open_meteo_location",
    "_synthetic_hourly_fallback",
    "autocomplete_places",
    "dedupe_grid_key",
    "estimate_route",
    "fetch_batched_air_quality",
    "fetch_candidate_routes",
    "fetch_hourly_air_and_blh",
    "geocode_address",
    "geocode_city_or_place",
    "sample_route_coordinates",
]

logger = logging.getLogger("urbanair.providers")

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPEN_METEO_WX_URL = "https://api.open-meteo.com/v1/forecast"
PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1"
TOMTOM_SEARCH_URL = "https://api.tomtom.com/search/2/search"
TOMTOM_GEOCODE_URL = "https://api.tomtom.com/search/2/geocode"
TOMTOM_ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute"
_HTTP_HEADERS = {"User-Agent": "UrbanAir-CommuteDose/1.0"}
_NETWORK_ERRORS = (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError)


class AirSensorVerifier(Protocol):
    """Interface for plugging in ground-sensor verification providers such as OpenAQ v3."""

    async def verify_point(self, lat: float, lon: float) -> dict | None:
        """Return station verification measurements near (lat, lon), or None when unavailable."""


async def geocode_city_or_place(query: str, bias_city: str | None = None) -> tuple[float, float, str]:
    """Resolve a city or landmark name via Photon + Nominatim with city-aware static fallback."""
    cleaned = query.strip()
    if cleaned.lower() in CITY_COORDS:
        lat, lon = CITY_COORDS[cleaned.lower()]
        return lat, lon, cleaned.title()

    search_query = cleaned
    if bias_city and bias_city.strip() and bias_city.strip().lower() not in cleaned.lower():
        search_query = f"{cleaned}, {bias_city.strip()}"

    try:
        async with httpx.AsyncClient(timeout=4.5, headers=_HTTP_HEADERS) as client:
            resp = await client.get(PHOTON_URL, params={"q": search_query, "limit": 1})
            resp.raise_for_status()
            features = resp.json().get("features") or []
            if features:
                lon, lat = features[0]["geometry"]["coordinates"]
                props = features[0].get("properties") or {}
                label = props.get("name") or props.get("city") or cleaned
                return float(lat), float(lon), str(label)
    except _NETWORK_ERRORS as exc:
        logger.warning("Photon geocoding fallback for %r: %s", search_query, exc)

    try:
        async with httpx.AsyncClient(timeout=4.5, headers=_HTTP_HEADERS) as client:
            resp = await client.get(
                NOMINATIM_URL,
                params={"q": search_query, "format": "jsonv2", "limit": 1},
            )
            resp.raise_for_status()
            items = resp.json() or []
            parsed = parse_nominatim_suggestions(items, cleaned)
            if parsed:
                return parsed[0].lat, parsed[0].lon, parsed[0].label
    except _NETWORK_ERRORS as exc:
        logger.warning("Nominatim geocoding fallback for %r: %s", search_query, exc)

    return match_city_fallback(search_query)


async def autocomplete_places(query: str) -> list[PlaceSuggestion]:
    """TomTom Fuzzy Search typeahead with Photon + Nominatim fallbacks."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    tomtom_key = os.getenv("TOMTOM_API_KEY", "").strip()
    if tomtom_key:
        url = f"{TOMTOM_SEARCH_URL}/{quote(cleaned, safe='')}.json"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url, params={"key": tomtom_key, "typeahead": "true", "limit": 5})
                resp.raise_for_status()
                suggestions = parse_tomtom_suggestions(resp.json().get("results") or [], cleaned)
                if suggestions:
                    return suggestions
        except _NETWORK_ERRORS as exc:
            logger.warning("TomTom autocomplete fallback for %r: %s", cleaned, exc)

    try:
        async with httpx.AsyncClient(timeout=4.5, headers=_HTTP_HEADERS) as client:
            resp = await client.get(PHOTON_URL, params={"q": cleaned, "limit": 5})
            resp.raise_for_status()
            out = parse_photon_suggestions(resp.json().get("features") or [], cleaned)
            if out:
                return out
    except _NETWORK_ERRORS as exc:
        logger.warning("Photon autocomplete fallback for %r: %s", cleaned, exc)

    try:
        async with httpx.AsyncClient(timeout=4.5, headers=_HTTP_HEADERS) as client:
            resp = await client.get(
                NOMINATIM_URL,
                params={"q": cleaned, "format": "jsonv2", "limit": 5},
            )
            resp.raise_for_status()
            out = parse_nominatim_suggestions(resp.json() or [], cleaned)
            if out:
                return out
    except _NETWORK_ERRORS as exc:
        logger.warning("Nominatim autocomplete fallback for %r: %s", cleaned, exc)

    lat, lon, label = await geocode_city_or_place(cleaned)
    return [PlaceSuggestion(id="city-0", label=label, address=label, lat=lat, lon=lon)]


async def geocode_address(address: str) -> PlaceSuggestion:
    """Geocode a street address via TomTom Geocoding API with Photon fallback."""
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
        except _NETWORK_ERRORS as exc:
            logger.warning("TomTom geocode fallback for %r: %s", cleaned, exc)

    lat, lon, label = await geocode_city_or_place(cleaned)
    return PlaceSuggestion(id="geo-fallback", label=label, address=label, lat=lat, lon=lon)


async def fetch_candidate_routes(
    origin: tuple[float, float],
    dest: tuple[float, float],
    travel_mode: TravelMode = "car",
) -> list[RawCandidateRoute]:
    """Fetch up to 4 candidate routes via TomTom Routing v1 with OSRM and geometric fallbacks."""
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
                parsed = parse_tomtom_routes(resp.json().get("routes") or [], o_lat, o_lon)
                if parsed:
                    return parsed
        except _NETWORK_ERRORS as exc:
            logger.warning("TomTom routing fallback: %s", exc)

    osrm_profile = {"car": "driving", "pedestrian": "foot", "bicycle": "bike"}[travel_mode]
    osrm_url = f"{OSRM_URL}/{osrm_profile}/{o_lon},{o_lat};{d_lon},{d_lat}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                osrm_url,
                params={"alternatives": "true", "overview": "full", "geometries": "geojson", "steps": "true"},
            )
            resp.raise_for_status()
            out = parse_osrm_routes(resp.json().get("routes") or [], o_lat, o_lon)
            if out:
                return out
    except _NETWORK_ERRORS as exc:
        logger.warning("OSRM multi-route fallback: %s", exc)

    return build_offline_route_fallback(origin, dest, travel_mode)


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
                for key, loc in zip(unique_keys, locations, strict=True)
            }
    except _NETWORK_ERRORS as exc:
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
    """Fetch 24h PM2.5 and planetary boundary-layer height from Open-Meteo with synthetic fallback."""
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
    except _NETWORK_ERRORS as exc:
        logger.warning("Open-Meteo fallback for (%.3f, %.3f): %s", lat, lon, exc)

    return _synthetic_hourly_fallback()


async def estimate_route(origin_coords: tuple[float, float], dest_coords: tuple[float, float]) -> RouteEstimate:
    """Estimate driving distance and duration via OSRM with haversine fallback."""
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
    except _NETWORK_ERRORS as exc:
        logger.warning("OSRM routing fallback: %s", exc)

    dist_km = max(1.0, round(haversine_km(origin_coords, dest_coords) * 1.35, 2))
    return RouteEstimate(dist_km, round((dist_km / 20.0) * 60.0, 1), "fallback")
