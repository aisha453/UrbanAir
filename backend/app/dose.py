from __future__ import annotations

from .schemas import (
    AgeGroup,
    HourlyPoint,
    HouseholdMember,
    LegResult,
    MaskType,
    MemberDose,
    ParsedConstraints,
    RoutineCard,
    TransportMode,
)

# Mode infiltration / shelter factors (fraction of corridor PM2.5 reaching breathing zone)
MODE_INFILTRATION: dict[TransportMode, float] = {
    "walk": 1.00,
    "cycle": 1.00,
    "open_auto": 1.15,          # kerbside tailpipe wake at traffic signals
    "car_windows_open": 0.85,
    "car_ac_fresh": 0.55,
    "car_ac_recirculate": 0.25,
    "non_ac_bus": 0.85,
    "ac_metro": 0.20,
}

# Mask penetration multiplier
MASK_FACTOR: dict[MaskType, float] = {
    "none": 1.00,
    "surgical": 0.50,
    "n95": 0.15,
}

# Minute ventilation rates (m3/min) by age group and exertion
VENTILATION_M3_PER_MIN: dict[str, dict[AgeGroup, float]] = {
    "seated": {"adult": 0.010, "child": 0.007, "elderly": 0.009},
    "walk": {"adult": 0.024, "child": 0.016, "elderly": 0.020},
    "cycle": {"adult": 0.042, "child": 0.028, "elderly": 0.034},
}

# Average urban door-to-door speeds (km/h) used when routing legs by mode
MODE_SPEED_KMH: dict[TransportMode, float] = {
    "walk": 4.5,
    "cycle": 14.0,
    "open_auto": 19.0,
    "car_windows_open": 21.0,
    "car_ac_fresh": 21.0,
    "car_ac_recirculate": 21.0,
    "non_ac_bus": 17.0,
    "ac_metro": 32.0,
}

# Per-passenger tailpipe emissions (g/km): CO2 and direct local PM2.5
TAILPIPE_CO2_G_PER_KM: dict[TransportMode, float] = {
    "walk": 0.0,
    "cycle": 0.0,
    "open_auto": 95.0,
    "car_windows_open": 170.0,
    "car_ac_fresh": 170.0,
    "car_ac_recirculate": 175.0,
    "non_ac_bus": 45.0,
    "ac_metro": 28.0,  # grid-attributed; zero street-level tailpipe PM2.5
}

TAILPIPE_PM25_G_PER_KM: dict[TransportMode, float] = {
    "walk": 0.0,
    "cycle": 0.0,
    "open_auto": 0.040,
    "car_windows_open": 0.025,
    "car_ac_fresh": 0.025,
    "car_ac_recirculate": 0.025,
    "non_ac_bus": 0.012,
    "ac_metro": 0.0,
}


def _activity_for_mode(mode: TransportMode) -> str:
    if mode == "walk":
        return "walk"
    if mode == "cycle":
        return "cycle"
    return "seated"


def corridor_concentration(ambient_pm25: float, boundary_layer_m: float, hour: int, mode: TransportMode) -> float:
    """Adjust regional hourly PM2.5 for shallow boundary-layer trapping and rush-hour roadway spikes."""
    if boundary_layer_m < 180:
        blh_mult = 1.25
    elif boundary_layer_m < 320:
        blh_mult = 1.12
    else:
        blh_mult = 1.00

    rush_mult = 1.20 if hour in (8, 9, 18, 19, 20) and mode != "ac_metro" else 1.00
    return round(ambient_pm25 * blh_mult * rush_mult, 1)


def compute_leg_dose(
    label: str,
    mode: TransportMode,
    distance_km: float,
    hour_point: HourlyPoint,
    members: list[HouseholdMember],
    mask: MaskType = "none",
    duration_min: float | None = None,
) -> LegResult:
    speed = MODE_SPEED_KMH[mode]
    dur = duration_min if duration_min is not None else max(2.0, round((distance_km / speed) * 60.0, 1))
    corridor = corridor_concentration(hour_point.pm25_ug_m3, hour_point.boundary_layer_m, hour_point.hour, mode)
    activity = _activity_for_mode(mode)

    doses: list[MemberDose] = []
    for m in members:
        ve = VENTILATION_M3_PER_MIN[activity][m.age_group]
        dose = corridor * MODE_INFILTRATION[mode] * MASK_FACTOR[mask] * ve * dur
        doses.append(MemberDose(member_name=m.name, dose_ug=round(dose, 2)))

    return LegResult(
        label=label,
        mode=mode,
        mask=mask,
        duration_min=dur,
        distance_km=round(distance_km, 2),
        corridor_pm25=corridor,
        dose_by_member=doses,
    )


def _sum_legs(legs: list[LegResult], members: list[HouseholdMember]) -> tuple[float, list[MemberDose], float, float, float]:
    by_name = {m.name: 0.0 for m in members}
    total_dur = 0.0
    total_co2 = 0.0
    total_pm25 = 0.0

    for leg in legs:
        total_dur += leg.duration_min
        total_co2 += leg.distance_km * TAILPIPE_CO2_G_PER_KM[leg.mode]
        total_pm25 += leg.distance_km * TAILPIPE_PM25_G_PER_KM[leg.mode]
        for md in leg.dose_by_member:
            by_name[md.member_name] = round(by_name.get(md.member_name, 0.0) + md.dose_ug, 2)

    member_list = [MemberDose(member_name=m.name, dose_ug=by_name[m.name]) for m in members]
    total_dose = round(sum(m.dose_ug for m in member_list), 2)
    return round(total_dur, 1), member_list, total_dose, round(total_co2, 1), round(total_pm25, 3)


def _best_shift_hour(hourly_curve: list[HourlyPoint], start_hour: int, max_shift_hours: int = 2) -> HourlyPoint:
    candidates = [
        p for p in hourly_curve
        if start_hour <= p.hour <= min(23, start_hour + max_shift_hours)
    ]
    if not candidates:
        return hourly_curve[start_hour % len(hourly_curve)]
    # Pick lowest effective concentration accounting for boundary layer
    return min(
        candidates,
        key=lambda p: corridor_concentration(p.pm25_ug_m3, p.boundary_layer_m, p.hour, "car_ac_fresh"),
    )


def _format_time(hour: int, minute: int) -> str:
    return f"{hour:02d}:{minute:02d}"


def _pct_cut(baseline: float, value: float) -> float:
    if baseline <= 0:
        return 0.0
    return round(((baseline - value) / baseline) * 100.0, 1)


def _pick_shifted_point(
    constraints: ParsedConstraints,
    hourly_curve: list[HourlyPoint],
    dep_point: HourlyPoint,
) -> HourlyPoint:
    if not constraints.flexible_second_leg:
        return dep_point
    dep_h = constraints.departure_hour
    shifted = _best_shift_hour(hourly_curve, dep_h, max_shift_hours=2)
    if shifted.hour == dep_h:
        next_h = min(23, dep_h + 1)
        if hourly_curve[next_h].pm25_ug_m3 < dep_point.pm25_ug_m3:
            return hourly_curve[next_h]
    return shifted


def _build_baseline_card(
    constraints: ParsedConstraints,
    members: list[HouseholdMember],
    leg2_members: list[HouseholdMember],
    dep_point: HourlyPoint,
) -> RoutineCard:
    dep_time = _format_time(constraints.departure_hour, constraints.departure_minute)
    mode: TransportMode = "car_ac_fresh" if constraints.has_car else "open_auto"
    legs = [
        compute_leg_dose(
            label="Leg 1: Morning Drop / First Leg",
            mode=mode,
            distance_km=constraints.first_leg_km,
            hour_point=dep_point,
            members=members,
        )
    ]
    if constraints.second_leg_km > 0:
        legs.append(
            compute_leg_dose(
                label="Leg 2: Onward Office Commute",
                mode=mode,
                distance_km=constraints.second_leg_km,
                hour_point=dep_point,
                members=leg2_members,
            )
        )
    dur, by_member, total, co2, pm25 = _sum_legs(legs, members)
    has_vulnerable = any(m.asthma or m.age_group in ("child", "elderly") for m in members)
    tags = ["Baseline"]
    if mode == "open_auto" and has_vulnerable:
        tags.append("High kerbside spike")
    if dep_point.inversion_risk == "high":
        tags.append("Peak morning inversion")
    return RoutineCard(
        id="baseline",
        title="Current Routine (Baseline)",
        summary=f"{mode.replace('_', ' ').title()} at {dep_time}",
        departure_time=dep_time,
        total_duration_min=dur,
        total_dose_ug=total,
        dose_by_member=by_member,
        dose_reduction_pct=0.0,
        tailpipe_co2_g=co2,
        tailpipe_pm25_g=pm25,
        co2_avoided_g=0.0,
        pm25_avoided_g=0.0,
        legs=legs,
        tags=tags,
    )


def _build_low_dose_card(
    constraints: ParsedConstraints,
    members: list[HouseholdMember],
    leg2_members: list[HouseholdMember],
    dep_point: HourlyPoint,
    shifted_point: HourlyPoint,
    baseline: RoutineCard,
) -> RoutineCard:
    dep_h, dep_m = constraints.departure_hour, constraints.departure_minute
    dep_time = _format_time(dep_h, dep_m)
    mode: TransportMode = "car_ac_recirculate" if constraints.has_car else "open_auto"
    mask: MaskType = "none" if constraints.has_car else "n95"
    legs = [
        compute_leg_dose(
            label="Leg 1: Protected Cabin / Drop",
            mode=mode,
            mask=mask,
            distance_km=constraints.first_leg_km,
            hour_point=dep_point,
            members=members,
        )
    ]
    if constraints.second_leg_km > 0:
        shift_label = _format_time(shifted_point.hour, dep_m)
        legs.append(
            compute_leg_dose(
                label=f"Leg 2: Shifted Departure ({shift_label})",
                mode=mode,
                mask=mask,
                distance_km=constraints.second_leg_km,
                hour_point=shifted_point,
                members=leg2_members,
            )
        )
    dur, by_member, total, co2, pm25 = _sum_legs(legs, members)
    tags = ["Lowest effort swap", "AC Recirculate" if constraints.has_car else "N95 Protected"]
    if shifted_point.hour > dep_h:
        tags.append(f"Shift +{shifted_point.hour - dep_h}h")
    summary = (
        "Switch car AC to Recirculate + shift flexible leg"
        if constraints.has_car
        else "N95 seal + shift flexible leg past inversion peak"
    )
    return RoutineCard(
        id="low_dose_swap",
        title="Low-Dose Routine Swap",
        summary=summary,
        departure_time=dep_time,
        total_duration_min=dur,
        total_dose_ug=total,
        dose_by_member=by_member,
        dose_reduction_pct=_pct_cut(baseline.total_dose_ug, total),
        tailpipe_co2_g=co2,
        tailpipe_pm25_g=pm25,
        co2_avoided_g=max(0.0, round(baseline.tailpipe_co2_g - co2, 1)),
        pm25_avoided_g=max(0.0, round(baseline.tailpipe_pm25_g - pm25, 3)),
        legs=legs,
        tags=tags,
    )


def _build_low_emission_card(
    constraints: ParsedConstraints,
    members: list[HouseholdMember],
    leg2_members: list[HouseholdMember],
    dep_point: HourlyPoint,
    shifted_point: HourlyPoint,
    baseline: RoutineCard,
) -> RoutineCard:
    dep_time = _format_time(constraints.departure_hour, constraints.departure_minute)
    has_knee = any(m.knee_pain or m.max_walk_m < constraints.metro_walk_m for m in members)
    metro_walk_km = round(constraints.metro_walk_m / 1000.0, 2)
    feeder_mode: TransportMode = (
        "car_ac_recirculate"
        if (has_knee and constraints.has_car)
        else ("open_auto" if has_knee else "walk")
    )
    feeder_mask: MaskType = "n95" if feeder_mode in ("walk", "open_auto") else "none"
    metro_dist = max(1.0, round(constraints.first_leg_km - metro_walk_km, 2))
    access_tag = " (No Long Walk)" if has_knee else " (N95 Walk)"
    legs = [
        compute_leg_dose(
            label=f"Leg 1a: Station Access{access_tag}",
            mode=feeder_mode,
            mask=feeder_mask,
            distance_km=max(0.3, metro_walk_km),
            hour_point=dep_point,
            members=members,
        ),
        compute_leg_dose(
            label="Leg 1b: AC Metro Corridor",
            mode="ac_metro",
            mask="none",
            distance_km=metro_dist,
            hour_point=dep_point,
            members=members,
        ),
    ]
    if constraints.second_leg_km > 0:
        legs.extend(
            [
                compute_leg_dose(
                    label="Leg 2a: Metro to Office",
                    mode="ac_metro",
                    mask="none",
                    distance_km=max(1.0, round(constraints.second_leg_km - metro_walk_km, 2)),
                    hour_point=shifted_point,
                    members=leg2_members,
                ),
                compute_leg_dose(
                    label="Leg 2b: Last-Mile N95 Walk",
                    mode="walk",
                    mask="n95",
                    distance_km=max(0.3, metro_walk_km),
                    hour_point=shifted_point,
                    members=leg2_members,
                ),
            ]
        )
    dur, by_member, total, co2, pm25 = _sum_legs(legs, members)
    tags = ["Cleanest community option", "Metro", "Knee-safe access" if has_knee else "N95 last-mile"]
    summary = (
        "Short sheltered drop to Metro + N95 last-mile"
        if has_knee
        else "N95 walk + AC Metro to cut both dose & tailpipe emissions"
    )
    return RoutineCard(
        id="low_emission_swap",
        title="Metro + Clean Community Swap",
        summary=summary,
        departure_time=dep_time,
        total_duration_min=dur,
        total_dose_ug=total,
        dose_by_member=by_member,
        dose_reduction_pct=_pct_cut(baseline.total_dose_ug, total),
        tailpipe_co2_g=co2,
        tailpipe_pm25_g=pm25,
        co2_avoided_g=max(0.0, round(baseline.tailpipe_co2_g - co2, 1)),
        pm25_avoided_g=max(0.0, round(baseline.tailpipe_pm25_g - pm25, 3)),
        legs=legs,
        tags=tags,
    )


def build_routine_cards(
    constraints: ParsedConstraints,
    hourly_curve: list[HourlyPoint],
) -> list[RoutineCard]:
    """Build baseline, low-dose, and low-emission commute routine options for the household."""
    members = constraints.members or [HouseholdMember(name="Commuter", age_group="adult")]
    leg2_members = [m for m in members if m.age_group == "adult"] or members[:1]
    dep_point = hourly_curve[constraints.departure_hour]
    shifted_point = _pick_shifted_point(constraints, hourly_curve, dep_point)

    baseline = _build_baseline_card(constraints, members, leg2_members, dep_point)
    low_dose = _build_low_dose_card(
        constraints, members, leg2_members, dep_point, shifted_point, baseline
    )
    low_em = _build_low_emission_card(
        constraints, members, leg2_members, dep_point, shifted_point, baseline
    )
    return [baseline, low_dose, low_em]
