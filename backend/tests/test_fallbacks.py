from __future__ import annotations

import asyncio

import httpx

from app import choreograph as choreograph_mod
from app import providers
from app.schemas import ChoreographRequest


class _MockResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            req = httpx.Request("GET", "https://mock.local")
            raise httpx.HTTPStatusError("mock error", request=req, response=httpx.Response(self.status_code, request=req))

    def json(self) -> dict:
        return self._payload


def test_llm_chain_prefers_groq_when_available(monkeypatch) -> None:
    calls: list[str] = []

    async def groq_ok(messages, json_mode=False):
        calls.append("groq")
        return '{"ok": true}', "groq:llama-3.3-70b-versatile"

    async def ollama_unused(messages, json_mode=False):
        calls.append("ollama")
        return "unused", "ollama:qwen3-vl:2b"

    async def gemini_unused(messages, json_mode=False):
        calls.append("gemini")
        return "unused", "gemini:gemini-2.5-flash"

    monkeypatch.setattr(choreograph_mod, "_call_groq", groq_ok)
    monkeypatch.setattr(choreograph_mod, "_call_ollama", ollama_unused)
    monkeypatch.setattr(choreograph_mod, "_call_gemini", gemini_unused)

    text, provider = asyncio.run(choreograph_mod.run_llm_chain([{"role": "user", "content": "hi"}]))
    assert provider == "groq:llama-3.3-70b-versatile"
    assert text == '{"ok": true}'
    assert calls == ["groq"]


def test_llm_chain_falls_back_groq_to_ollama_to_gemini_to_deterministic(monkeypatch) -> None:
    async def fail(*args, **kwargs):
        return None, None

    async def ollama_ok(*args, **kwargs):
        return "from ollama", "ollama:qwen3-vl:2b"

    async def gemini_ok(*args, **kwargs):
        return "from gemini", "gemini:gemini-2.5-flash"

    # 1. Groq fails -> Ollama succeeds
    monkeypatch.setattr(choreograph_mod, "_call_groq", fail)
    monkeypatch.setattr(choreograph_mod, "_call_ollama", ollama_ok)
    monkeypatch.setattr(choreograph_mod, "_call_gemini", gemini_ok)
    text, provider = asyncio.run(choreograph_mod.run_llm_chain([{"role": "user", "content": "hi"}]))
    assert (text, provider) == ("from ollama", "ollama:qwen3-vl:2b")

    # 2. Groq & Ollama fail -> Gemini succeeds
    monkeypatch.setattr(choreograph_mod, "_call_ollama", fail)
    text, provider = asyncio.run(choreograph_mod.run_llm_chain([{"role": "user", "content": "hi"}]))
    assert (text, provider) == ("from gemini", "gemini:gemini-2.5-flash")

    # 3. All 3 fail -> deterministic
    monkeypatch.setattr(choreograph_mod, "_call_gemini", fail)
    text, provider = asyncio.run(choreograph_mod.run_llm_chain([{"role": "user", "content": "hi"}]))
    assert (text, provider) == (None, "deterministic")


def test_malformed_llm_json_falls_back_to_deterministic_parser(monkeypatch) -> None:
    async def bad_json_chain(messages, json_mode=False):
        if json_mode:
            return "{not valid json", "groq:llama-3.3-70b-versatile"
        return "Clean explanation", "groq:llama-3.3-70b-versatile"

    monkeypatch.setattr(choreograph_mod, "run_llm_chain", bad_json_chain)
    monkeypatch.setattr(choreograph_mod, "fetch_hourly_air_and_blh", lambda lat, lon: asyncio.sleep(0, result=providers._synthetic_hourly_fallback()))

    resp = asyncio.run(
        choreograph_mod.choreograph_commute(
            ChoreographRequest(prompt="School drop 8:15 AM (5 km), office 9:30 AM, Delhi")
        )
    )
    assert resp.city == "Delhi"
    assert len(resp.cards) == 3
    assert resp.explanation == "Clean explanation"


def test_ollama_http_fallback_and_model_selection(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            return _MockResponse({"models": [{"name": "qwen3-vl:2b"}]})

        async def post(self, url, **kwargs):
            assert kwargs["json"]["model"] == "qwen3-vl:2b"
            return _MockResponse({"message": {"content": '{"ok":true}'}})

    monkeypatch.setattr(choreograph_mod.httpx, "AsyncClient", FakeClient)
    text, provider = asyncio.run(choreograph_mod._call_ollama([{"role": "user", "content": "hi"}], json_mode=True))
    assert provider == "ollama:qwen3-vl:2b"
    assert text == '{"ok":true}'


def test_external_providers_fall_back_gracefully_on_network_errors(monkeypatch) -> None:
    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(providers.httpx, "AsyncClient", FailingClient)

    lat, lon, label = asyncio.run(providers.geocode_city_or_place("UnknownTownXYZ"))
    assert (lat, lon) == providers.CITY_COORDS["delhi"]
    assert label == "UnknownTownXYZ"

    curve = asyncio.run(providers.fetch_hourly_air_and_blh(28.6, 77.2))
    assert len(curve) == 24
    assert curve[8].inversion_risk == "high"

    route = asyncio.run(providers.estimate_route((28.61, 77.20), (28.53, 77.39)))
    assert route.source == "fallback"
    assert route.distance_km > 0
    assert route.duration_min > 0
