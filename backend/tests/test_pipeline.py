from __future__ import annotations

from fastapi.testclient import TestClient

from app import pipeline as pipeline_mod
from app import providers
from app.auth import AuthUser, get_current_user
from app.main import app
from app.providers import (
    dedupe_grid_key,
    sample_route_coordinates,
)
from app.ratelimit import limiter
from app.schemas import (
    PlaceSuggestion,
)


def test_sampling_and_grid_deduplication() -> None:
    coords = [[round(77.20 + i * 0.001, 4), round(28.60 + i * 0.001, 4)] for i in range(20)]
    sampled = sample_route_coordinates(coords, n=4)
    assert len(sampled) == 4
    assert sampled[0] == (28.60, 77.20)
    assert sampled[-1] == (28.619, 77.219)
    assert dedupe_grid_key(28.6134, 77.2089) == (28.61, 77.21)


def test_tomtom_payload_and_open_meteo_batched_pipeline(monkeypatch) -> None:
    limiter.reset()
    pipeline_mod.route_pipeline.clear_cache()
    monkeypatch.setenv("TOMTOM_API_KEY", "test-tt-key")

    captured_urls: list[str] = []

    class FakeResp:
        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None, **kwargs):
            captured_urls.append(url)
            if "search/2/geocode" in url:
                pos = (28.6315, 77.2167) if "Connaught" in url else (28.5355, 77.3910)
                return FakeResp(
                    {"results": [{"id": "g1", "position": {"lat": pos[0], "lon": pos[1]}, "address": {"freeformAddress": "Delhi NCR"}}]}
                )
            if "calculateRoute" in url:
                return FakeResp(
                    {
                        "routes": [
                            {
                                "summary": {
                                    "lengthInMeters": 14500,
                                    "travelTimeInSeconds": 1800,
                                    "trafficDelayInSeconds": 480,
                                    "trafficLengthInMeters": 3200,
                                },
                                "legs": [
                                    {
                                        "points": [
                                            {"latitude": 28.63, "longitude": 77.21},
                                            {"latitude": 28.60, "longitude": 77.26},
                                            {"latitude": 28.56, "longitude": 77.33},
                                            {"latitude": 28.53, "longitude": 77.39},
                                        ]
                                    }
                                ],
                                "sections": [
                                    {
                                        "startPointIndex": 1,
                                        "endPointIndex": 2,
                                        "sectionType": "TRAFFIC",
                                        "simpleCategory": "JAM",
                                        "delayInSeconds": 360,
                                        "magnitudeOfDelay": 3,
                                        "effectiveSpeedInKmh": 12.0,
                                    }
                                ],
                                "guidance": {
                                    "instructions": [
                                        {
                                            "routeOffsetInMeters": 0,
                                            "travelTimeInSeconds": 300,
                                            "point": {"latitude": 28.63, "longitude": 77.21},
                                            "message": "Head east toward Barakhamba Rd",
                                            "street": "Barakhamba Rd",
                                        }
                                    ]
                                },
                            },
                            {
                                "summary": {
                                    "lengthInMeters": 16200,
                                    "travelTimeInSeconds": 1920,
                                    "trafficDelayInSeconds": 120,
                                    "trafficLengthInMeters": 600,
                                },
                                "legs": [
                                    {
                                        "points": [
                                            {"latitude": 28.63, "longitude": 77.21},
                                            {"latitude": 28.62, "longitude": 77.29},
                                            {"latitude": 28.57, "longitude": 77.35},
                                            {"latitude": 28.53, "longitude": 77.39},
                                        ]
                                    }
                                ],
                                "sections": [],
                                "guidance": {"instructions": []},
                            },
                        ]
                    }
                )
            if "air-quality-api.open-meteo.com" in url:
                lats = params["latitude"].split(",")
                # Return array of location objects matching batched unique coords
                return FakeResp(
                    [
                        {
                            "current": {"time": "2026-11-28T13:00", "us_aqi": 190 if i == 1 else 105, "pm2_5": 88 if i == 1 else 36},
                            "hourly": {
                                "time": ["2026-11-28T10:00", "2026-11-28T11:00", "2026-11-28T12:00", "2026-11-28T13:00", "2026-11-28T14:00"],
                                "us_aqi": [195, 192, 188, 190, 999] if i == 1 else [100, 104, 108, 105, 999],
                                "pm2_5": [90, 88, 86, 88, 999] if i == 1 else [34, 35, 37, 36, 999],
                                "pm10": [140, 138, 136, 135, 999],
                                "nitrogen_dioxide": [42, 40, 38, 39, 999],
                            },
                        }
                        for i, _ in enumerate(lats)
                    ]
                )
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(providers.httpx, "AsyncClient", FakeAsyncClient)

    async def fake_llm(messages, json_mode=False):
        return None, "deterministic"

    monkeypatch.setattr(pipeline_mod, "run_llm_chain", fake_llm)

    app.dependency_overrides[get_current_user] = lambda: AuthUser(uid="pipe-user")
    client = TestClient(app)
    try:
        resp = client.post(
            "/api/routes/optimize",
            json={
                "origin": "Connaught Place, Delhi",
                "destination": "Noida Sector 18",
                "travel_mode": "car",
                "past_days": 7,
                "members": [{"name": "Grandma", "age_group": "elderly", "asthma": True, "knee_pain": True, "max_walk_m": 250}],
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["routes"]) == 2
        assert body["routes"][0]["source"] == "tomtom"
        # Ensure Open-Meteo was batched into exactly ONE HTTP call across both routes
        assert sum(1 for u in captured_urls if "air-quality-api.open-meteo.com" in u) == 1
        # Route 2 avoids the heavy traffic jam + 190 AQI hotspot -> selected optimal
        assert body["optimal_route_id"] == "route-2"
        # Future hour (14:00 = 999) was properly excluded by current.time cutoff!
        assert body["routes"][0]["air"]["avg_us_aqi_past_n_days"] < 250
    finally:
        app.dependency_overrides.clear()


def test_autocomplete_endpoint_validation_and_fallback(monkeypatch) -> None:
    limiter.reset()
    monkeypatch.delenv("TOMTOM_API_KEY", raising=False)

    async def fake_auto(q: str):
        return [PlaceSuggestion(id="p1", label="Delhi Gate", address="Delhi Gate, New Delhi", lat=28.64, lon=77.24)]

    monkeypatch.setattr("app.main.autocomplete_places", fake_auto)
    app.dependency_overrides[get_current_user] = lambda: AuthUser(uid="auto-user")
    client = TestClient(app)
    try:
        assert client.get("/api/places/autocomplete?q=a").status_code == 422
        ok = client.get("/api/places/autocomplete?q=Delhi")
        assert ok.status_code == 200
        assert ok.json()[0]["label"] == "Delhi Gate"
    finally:
        app.dependency_overrides.clear()


def test_provider_parsers_handle_suggestions_and_osrm_steps() -> None:
    from app.provider_parsers import parse_osrm_routes, parse_tomtom_suggestions

    places = parse_tomtom_suggestions(
        [
            {"id": "1", "poi": {"name": "Jantar Mantar"}, "address": {"freeformAddress": "Jantar Mantar, Delhi"}, "position": {"lat": 28.627, "lon": 77.216}},
            {"id": "bad", "position": {}},
        ],
        "Jantar",
    )
    assert len(places) == 1
    assert places[0].label == "Jantar Mantar"

    routes = parse_osrm_routes(
        [
            {
                "distance": 1200,
                "duration": 180,
                "geometry": {"coordinates": [[77.21, 28.62], [77.22, 28.63]]},
                "legs": [
                    {
                        "steps": [
                            {"distance": 400, "duration": 60, "name": "Janpath", "maneuver": {"type": "turn", "modifier": "left", "location": [77.21, 28.62]}}
                        ]
                    }
                ],
            }
        ],
        28.62,
        77.21,
    )
    assert len(routes) == 1
    assert routes[0].instructions[0].message == "Turn left onto Janpath"


def test_city_aware_fallback_and_nominatim_parsing(monkeypatch) -> None:
    import asyncio

    import httpx

    from app.choreograph import choreograph_commute
    from app.provider_parsers import match_city_fallback, parse_nominatim_suggestions
    from app.schemas import ChoreographRequest

    lat_k, lon_k, lbl_k = match_city_fallback("Salt Lake, Kolkata")
    assert round(lat_k, 2) == 22.57 and round(lon_k, 2) == 88.36 and "Kolkata" in lbl_k

    lat_m, lon_m, _ = match_city_fallback("Bandra, Mumbai")
    assert round(lat_m, 2) == 19.08 and round(lon_m, 2) == 72.88

    nom = parse_nominatim_suggestions(
        [{"lat": "22.5731", "lon": "88.4030", "name": "Salt Lake", "display_name": "Salt Lake, Kolkata, India"}],
        "Salt Lake",
    )
    assert len(nom) == 1 and nom[0].label == "Salt Lake"

    seen_queries: list[str] = []

    async def fake_geo(q: str, bias_city: str | None = None):
        seen_queries.append(f"{q}|{bias_city}")
        return (22.57, 88.36, q)

    monkeypatch.setattr("app.choreograph.geocode_city_or_place", fake_geo)
    monkeypatch.setattr("app.choreograph.fetch_hourly_air_and_blh", lambda lat, lon: asyncio.sleep(0, result=providers._synthetic_hourly_fallback()))

    class _NoNet:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(providers.httpx, "AsyncClient", _NoNet)
    res = asyncio.run(
        choreograph_commute(
            ChoreographRequest(
                prompt="School drop 8:15 AM, then office 9:30 AM. Have a car.",
                city="Kolkata",
                origin="Salt Lake",
                destination="Park Street",
            )
        )
    )
    assert res.city == "Salt Lake" or "Kolkata" in "|".join(seen_queries)
    assert "Salt Lake|Kolkata" in seen_queries
    assert "Park Street|Kolkata" in seen_queries


