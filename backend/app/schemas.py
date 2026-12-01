from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AgeGroup = Literal["adult", "child", "elderly"]
TransportMode = Literal[
    "walk",
    "cycle",
    "open_auto",
    "car_windows_open",
    "car_ac_fresh",
    "car_ac_recirculate",
    "non_ac_bus",
    "ac_metro",
]
MaskType = Literal["none", "surgical", "n95"]

_SAFE_LABEL_RE = re.compile(r"^[\w\s,.'-]{1,80}$")


def _check_no_control_chars(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty.")
    if "\x00" in cleaned or any(ord(ch) < 32 and ch not in ("\n", "\t") for ch in cleaned):
        raise ValueError("Invalid control characters.")
    return cleaned


class HouseholdMember(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    age_group: AgeGroup = "adult"
    asthma: bool = False
    knee_pain: bool = False
    max_walk_m: int = Field(default=1000, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = _check_no_control_chars(v)
        if not _SAFE_LABEL_RE.fullmatch(cleaned):
            raise ValueError("Name contains unsupported characters.")
        return cleaned


class HouseholdProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(default="Delhi", min_length=1, max_length=80)
    default_origin: str | None = Field(default=None, max_length=120)
    has_car: bool = True
    has_n95: bool = False
    members: list[HouseholdMember] = Field(default_factory=list, max_length=15)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        cleaned = _check_no_control_chars(v)
        if not _SAFE_LABEL_RE.fullmatch(cleaned):
            raise ValueError("City contains unsupported characters.")
        return cleaned

    @field_validator("default_origin")
    @classmethod
    def validate_origin(cls, v: str | None) -> str | None:
        return None if v is None else _check_no_control_chars(v)


class ChoreographRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=3, max_length=2000)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    origin: str | None = Field(default=None, min_length=1, max_length=120)
    destination: str | None = Field(default=None, min_length=1, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    departure_hour: int | None = Field(default=None, ge=0, le=23)
    use_saved_household: bool = True

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, v: str) -> str:
        cleaned = _check_no_control_chars(v)
        if len(cleaned) < 3:
            raise ValueError("Prompt must be at least 3 characters.")
        return cleaned

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _check_no_control_chars(v)
        if not _SAFE_LABEL_RE.fullmatch(cleaned):
            raise ValueError("City contains unsupported characters.")
        return cleaned

    @field_validator("origin", "destination")
    @classmethod
    def validate_place(cls, v: str | None) -> str | None:
        return None if v is None else _check_no_control_chars(v)


class ParsedConstraints(BaseModel):
    city: str = "Delhi"
    first_leg_km: float = Field(default=5.0, gt=0.1, le=3000)
    second_leg_km: float = Field(default=8.0, ge=0, le=3000)
    departure_hour: int = Field(default=8, ge=0, le=23)
    departure_minute: int = Field(default=15, ge=0, le=59)
    flexible_second_leg: bool = True
    has_car: bool = True
    metro_walk_m: int = Field(default=700, ge=0, le=5000)
    members: list[HouseholdMember] = Field(default_factory=list)


class MemberDose(BaseModel):
    member_name: str
    dose_ug: float


class LegResult(BaseModel):
    label: str
    mode: TransportMode
    mask: MaskType = "none"
    duration_min: float
    distance_km: float
    corridor_pm25: float
    dose_by_member: list[MemberDose]


class RoutineCard(BaseModel):
    id: Literal["baseline", "low_dose_swap", "low_emission_swap"]
    title: str
    summary: str
    departure_time: str
    total_duration_min: float
    total_dose_ug: float
    dose_by_member: list[MemberDose]
    dose_reduction_pct: float
    tailpipe_co2_g: float
    tailpipe_pm25_g: float
    co2_avoided_g: float
    pm25_avoided_g: float
    legs: list[LegResult]
    tags: list[str] = Field(default_factory=list)


class HourlyPoint(BaseModel):
    hour: int
    time_label: str
    pm25_ug_m3: float
    boundary_layer_m: float
    inversion_risk: Literal["high", "moderate", "low"]


class ChoreographResponse(BaseModel):
    city: str
    parsed_constraints: ParsedConstraints
    llm_provider_used: str
    hourly_curve: list[HourlyPoint]
    cards: list[RoutineCard]
    explanation: str


class CommitTripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    routine_id: Literal["baseline", "low_dose_swap", "low_emission_swap"]
    title: str = Field(min_length=1, max_length=200)
    baseline_dose_ug: float = Field(ge=0, le=500000)
    chosen_dose_ug: float = Field(ge=0, le=500000)
    co2_avoided_g: float = Field(ge=0, le=2000000)
    pm25_avoided_g: float = Field(ge=0, le=10000)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _check_no_control_chars(v)


class TripLogItem(BaseModel):
    id: int
    routine_id: str
    title: str
    dose_avoided_ug: float
    co2_avoided_g: float
    pm25_avoided_g: float
    created_at: str


class TripSummaryResponse(BaseModel):
    days: int = 7
    trips_count: int
    total_dose_avoided_ug: float
    total_co2_avoided_g: float
    total_pm25_avoided_g: float
    recent_trips: list[TripLogItem]


TravelMode = Literal["car", "pedestrian", "bicycle"]


class PlaceSuggestion(BaseModel):
    id: str
    label: str
    address: str
    lat: float
    lon: float


class OptimizeRouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: str = Field(min_length=2, max_length=160)
    destination: str = Field(min_length=2, max_length=160)
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    dest_lat: float | None = Field(default=None, ge=-90, le=90)
    dest_lon: float | None = Field(default=None, ge=-180, le=180)
    travel_mode: TravelMode = "car"
    past_days: int = Field(default=7, ge=3, le=7)
    has_n95: bool = False
    ac_recirculate: bool = False
    use_saved_household: bool = True
    members: list[HouseholdMember] = Field(default_factory=list, max_length=15)

    @field_validator("origin", "destination")
    @classmethod
    def validate_places(cls, v: str) -> str:
        cleaned = _check_no_control_chars(v)
        if len(cleaned) < 2:
            raise ValueError("Location must be at least 2 characters.")
        return cleaned


class TrafficSegment(BaseModel):
    start_index: int
    end_index: int
    delay_seconds: int
    magnitude: int
    category: str
    effective_speed_kmh: float | None = None


class GuidanceStep(BaseModel):
    offset_m: int
    travel_time_s: int
    lat: float
    lon: float
    message: str
    street: str | None = None


class RouteAirStats(BaseModel):
    current_us_aqi: float
    current_pm25: float
    avg_us_aqi_past_n_days: float
    avg_pm25_past_n_days: float
    avg_pm10_past_n_days: float
    avg_no2_past_n_days: float
    max_sample_aqi: float
    peak_lat: float
    peak_lon: float
    sampled_points: int


class CandidateRoute(BaseModel):
    route_id: str
    label: str
    is_optimal: bool = False
    distance_km: float
    travel_time_min: float
    traffic_delay_min: float
    traffic_length_km: float
    departure_time: str | None = None
    arrival_time: str | None = None
    coordinates: list[list[float]]
    traffic_segments: list[TrafficSegment] = Field(default_factory=list)
    instructions: list[GuidanceStep] = Field(default_factory=list)
    air: RouteAirStats
    inhaled_dose_ug: float
    dose_by_member: list[MemberDose] = Field(default_factory=list)
    health_traffic_score: float
    source: Literal["tomtom", "osrm_fallback"]


class OptimizeRouteResponse(BaseModel):
    origin: PlaceSuggestion
    destination: PlaceSuggestion
    travel_mode: TravelMode
    past_days: int
    optimal_route_id: str
    ai_provider_used: str
    summary_text: str
    routes: list[CandidateRoute]
