from __future__ import annotations

import json
import logging
import os
import re

import httpx

from .dose import build_routine_cards
from .providers import (
    CITY_COORDS,
    estimate_route,
    fetch_hourly_air_and_blh,
    geocode_city_or_place,
)
from .schemas import (
    ChoreographRequest,
    ChoreographResponse,
    HouseholdMember,
    HouseholdProfile,
    ParsedConstraints,
    RoutineCard,
)

logger = logging.getLogger("urbanair.choreograph")
_LLM_ERRORS = (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError)

_PREFERRED_GROQ_MODELS = (
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "llama-3.1-8b-instant",
)


async def _pick_groq_model(client: httpx.AsyncClient, headers: dict[str, str]) -> str | None:
    configured = os.getenv("GROQ_MODEL", "").strip()
    try:
        resp = await client.get("https://api.groq.com/openai/v1/models", headers=headers)
        resp.raise_for_status()
        available = [m.get("id") for m in resp.json().get("data", []) if m.get("id")]
    except _LLM_ERRORS as exc:
        logger.debug("Groq model list lookup fell back to default: %s", exc)
        return configured or _PREFERRED_GROQ_MODELS[0]

    if configured and configured in available:
        return configured
    for candidate in _PREFERRED_GROQ_MODELS:
        if candidate in available:
            return candidate
    return None


async def _call_groq(messages: list[dict[str, str]], json_mode: bool = False) -> tuple[str | None, str | None]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None, None
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            model = await _pick_groq_model(client, headers)
            if not model:
                return None, None
            payload: dict = {"model": model, "messages": messages, "temperature": 0.1}
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return content, f"groq:{model}"
    except _LLM_ERRORS as exc:
        logger.warning("Groq completion unavailable, trying next provider: %s", exc)
        return None, None


async def _pick_ollama_model(client: httpx.AsyncClient, base_url: str) -> str | None:
    configured = os.getenv("OLLAMA_MODEL", "").strip()
    try:
        resp = await client.get(f"{base_url}/api/tags")
        resp.raise_for_status()
        models = [m.get("name") for m in resp.json().get("models", []) if m.get("name")]
    except _LLM_ERRORS as exc:
        logger.debug("Ollama tags lookup failed: %s", exc)
        return None
    if not models:
        return None
    if configured and configured in models:
        return configured
    return models[0]


async def _call_ollama(messages: list[dict[str, str]], json_mode: bool = False) -> tuple[str | None, str | None]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=1.5)) as client:
            model = await _pick_ollama_model(client, base_url)
            if not model:
                return None, None
            payload: dict = {"model": model, "messages": messages, "stream": False}
            if json_mode:
                payload["format"] = "json"
            resp = await client.post(f"{base_url}/api/chat", json=payload)
            resp.raise_for_status()
            content = resp.json()["message"]["content"]
            return content, f"ollama:{model}"
    except _LLM_ERRORS as exc:
        logger.warning("Ollama completion unavailable, trying next provider: %s", exc)
        return None, None


async def _call_gemini(messages: list[dict[str, str]], json_mode: bool = False) -> tuple[str | None, str | None]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    prompt_text = "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
    gen_cfg: dict = {"temperature": 0.1}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt_text}]}],
                    "generationConfig": gen_cfg,
                },
            )
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return text, f"gemini:{model}"
    except _LLM_ERRORS as exc:
        logger.warning("Gemini completion unavailable, falling back to deterministic: %s", exc)
        return None, None


async def run_llm_chain(messages: list[dict[str, str]], json_mode: bool = False) -> tuple[str | None, str]:
    """Try Groq (primary) -> Ollama (local fallback) -> Gemini (last resort)."""
    for caller in (_call_groq, _call_ollama, _call_gemini):
        text, provider = await caller(messages, json_mode=json_mode)
        if text and provider:
            return text, provider
    return None, "deterministic"


def _extract_city(
    text: str,
    explicit_city: str | None,
    saved_household: HouseholdProfile | None,
) -> str:
    city = explicit_city or (saved_household.city if saved_household else None) or "Delhi"
    for known_city in CITY_COORDS:
        if known_city in text:
            return known_city.title()
    return city


def _extract_departure_time(text: str, explicit_hour: int | None) -> tuple[int, int]:
    if explicit_hour is not None:
        return explicit_hour, 15
    t_match = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?", text)
    if not t_match:
        return 8, 15
    h = int(t_match.group(1))
    m = int(t_match.group(2))
    ampm = t_match.group(3)
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    if 0 <= h <= 23 and 0 <= m <= 59:
        return h, m
    return 8, 15


def _extract_car_access(text: str, saved_household: HouseholdProfile | None) -> bool:
    if "no car" in text or "don't have a car" in text:
        return False
    if "have a car" in text or "car" in text:
        return True
    return saved_household.has_car if saved_household else ("auto" not in text)


def _extract_members(
    text: str,
    use_saved_household: bool,
    saved_household: HouseholdProfile | None,
) -> list[HouseholdMember]:
    if saved_household and saved_household.members and use_saved_household:
        return list(saved_household.members)
    members: list[HouseholdMember] = []
    if any(w in text for w in ("school", "kid", "child", "son", "daughter")):
        members.append(
            HouseholdMember(name="Child", age_group="child", asthma="kid asthma" in text)
        )
    if any(w in text for w in ("grandma", "grandpa", "elderly", "parent", "mom", "dad")):
        members.append(
            HouseholdMember(
                name="Grandma" if "grandma" in text else "Elderly Parent",
                age_group="elderly",
                asthma="asthma" in text,
                knee_pain="knee" in text,
                max_walk_m=250 if "knee" in text else 600,
            )
        )
    adult_asthma = "asthma" in text and not members
    members.append(HouseholdMember(name="Commuter", age_group="adult", asthma=adult_asthma))
    return members


def parse_constraints_deterministic(
    req: ChoreographRequest,
    saved_household: HouseholdProfile | None = None,
) -> ParsedConstraints:
    """Parse free-text commute constraints deterministically using regex and household context."""
    text = req.prompt.lower()
    km_matches = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*km", text)]
    first_leg_km = km_matches[0] if km_matches else 5.0
    has_second = "office" in text or "work" in text or "then" in text
    second_leg_km = km_matches[1] if len(km_matches) > 1 else (8.0 if has_second else 0.0)
    m_match = re.search(r"metro[^\d]{0,20}(\d+)\s*m\b", text)
    metro_walk_m = int(m_match.group(1)) if m_match else 700
    dep_hour, dep_min = _extract_departure_time(text, req.departure_hour)

    return ParsedConstraints(
        city=_extract_city(text, req.city, saved_household),
        first_leg_km=first_leg_km,
        second_leg_km=second_leg_km,
        departure_hour=dep_hour,
        departure_minute=dep_min,
        flexible_second_leg=("office" in text or "flexible" in text or second_leg_km > 0),
        has_car=_extract_car_access(text, saved_household),
        metro_walk_m=metro_walk_m,
        members=_extract_members(text, req.use_saved_household, saved_household),
    )


async def _parse_constraints(
    req: ChoreographRequest,
    saved_household: HouseholdProfile | None,
) -> tuple[ParsedConstraints, str]:
    fallback = parse_constraints_deterministic(req, saved_household)
    schema_hint = (
        '{"city":"Delhi","first_leg_km":5.0,"second_leg_km":8.0,'
        '"departure_hour":8,"departure_minute":15,"flexible_second_leg":true,'
        '"has_car":true,"metro_walk_m":700,'
        '"members":[{"name":"Child","age_group":"child","asthma":false,"knee_pain":false,"max_walk_m":800}]}'
    )
    messages = [
        {
            "role": "system",
            "content": (
                "Extract commute constraints into valid JSON matching this schema exactly. "
                f"Schema example: {schema_hint}. age_group must be adult, child, or elderly. "
                "If city is not mentioned, use 'Delhi'. Include all implied travelers (e.g. 'school drop' -> Child, 'office' -> Commuter)."
            ),
        },
        {"role": "user", "content": req.prompt},
    ]
    raw, provider = await run_llm_chain(messages, json_mode=True)
    if not raw:
        return fallback, "deterministic"

    try:
        parsed = ParsedConstraints.model_validate(json.loads(raw))
        prompt_city = _extract_city(req.prompt.lower(), None, None)
        if req.city and req.city.strip().lower() != "delhi":
            parsed.city = req.city
        elif prompt_city != "Delhi":
            parsed.city = prompt_city
        elif req.city:
            parsed.city = req.city
        elif parsed.city.strip().lower() in ("", "unknown", "n/a", "none", "null"):
            parsed.city = fallback.city
        if req.departure_hour is not None:
            parsed.departure_hour = req.departure_hour
        if not parsed.members:
            parsed.members = fallback.members
        return parsed, provider
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning("LLM constraint JSON invalid, using deterministic parser: %s", exc)
        return fallback, f"{provider}->deterministic_parse"


def _deterministic_explanation(cards: list[RoutineCard], constraints: ParsedConstraints) -> str:
    base, low_dose, low_em = cards[0], cards[1], cards[2]
    return (
        f"Baseline delivers {base.total_dose_ug} ug total PM2.5 across {len(constraints.members)} rider(s). "
        f"{low_dose.title} cuts inhaled dose by {low_dose.dose_reduction_pct}% (to {low_dose.total_dose_ug} ug), "
        f"while {low_em.title} cuts dose by {low_em.dose_reduction_pct}% and avoids {low_em.co2_avoided_g} g CO2."
    )


async def choreograph_commute(
    req: ChoreographRequest,
    saved_household: HouseholdProfile | None = None,
) -> ChoreographResponse:
    constraints, parse_provider = await _parse_constraints(req, saved_household)

    if req.lat is not None and req.lon is not None:
        lat, lon, city_label = req.lat, req.lon, constraints.city
    else:
        lat, lon, city_label = await geocode_city_or_place(constraints.city)

    if req.origin and req.destination:
        o_lat, o_lon, _ = await geocode_city_or_place(req.origin, bias_city=constraints.city)
        d_lat, d_lon, _ = await geocode_city_or_place(req.destination, bias_city=constraints.city)
        route = await estimate_route((o_lat, o_lon), (d_lat, d_lon))
        constraints.first_leg_km = min(3000.0, max(0.2, route.distance_km))

    hourly_curve = await fetch_hourly_air_and_blh(lat, lon)
    cards = build_routine_cards(constraints, hourly_curve)

    summary_payload = [
        {
            "id": c.id,
            "title": c.title,
            "total_dose_ug": c.total_dose_ug,
            "dose_reduction_pct": c.dose_reduction_pct,
            "co2_avoided_g": c.co2_avoided_g,
            "pm25_avoided_g": c.pm25_avoided_g,
            "dose_by_member": [m.model_dump() for m in c.dose_by_member],
        }
        for c in cards
    ]
    exp_messages = [
        {
            "role": "system",
            "content": (
                "You are CommuteDose. Explain the already-computed commute options in 2-3 crisp sentences. "
                "Never alter or invent any numbers; cite only the exact values in the JSON."
            ),
        },
        {"role": "user", "content": json.dumps({"prompt": req.prompt, "cards": summary_payload})},
    ]
    explanation, exp_provider = await run_llm_chain(exp_messages, json_mode=False)
    if not explanation:
        explanation = _deterministic_explanation(cards, constraints)

    return ChoreographResponse(
        city=city_label,
        parsed_constraints=constraints,
        llm_provider_used=exp_provider if exp_provider != "deterministic" else parse_provider,
        hourly_curve=hourly_curve,
        cards=cards,
        explanation=explanation.strip(),
    )
