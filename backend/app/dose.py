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


def build_routine_cards(
    constraints: ParsedConstraints,
    hourly_curve: list[HourlyPoint],
) -> list[RoutineCard]:
    members = constraints.members or [HouseholdMember(name="Commuter", age_group="adult")]
    dep_h = constraints.departure_hour
    dep_m = constraints.departure_minute
    dep_point = hourly_curve[dep_h]

    has_knee_constraint = any(m.knee_pain or m.max_walk_m < constraints.metro_walk_m for m in members)
    has_vulnerable = any(m.asthma or m.age_group in ("child", "elderly") for m in members)
    metro_walk_km = round(constraints.metro_walk_m / 1000.0, 2)

    # 1. Baseline: typical rushed routine (fresh-air car if available, else open auto-rickshaw)
    baseline_mode: TransportMode = "car_ac_fresh" if constraints.has_car else "open_auto"
    baseline_legs = [
        compute_leg_dose(
            label="Leg 1: Morning Drop / First Leg",
            mode=baseline_mode,
            distance_km=constraints.first_leg_km,
            hour_point=dep_point,
            members=members,
        )
    ]
    if constraints.second_leg_km > 0:
        leg2_members = [m for m in members if m.age_group == "adult"] or members[:1]
        baseline_legs.append(
            compute_leg_dose(
                label="Leg 2: Onward Office Commute",
                mode=baseline_mode,
                distance_km=constraints.second_leg_km,
                hour_point=dep_point,
                members=leg2_members,
            )
        )
    b_dur, b_by_member, b_total, b_co2, b_pm25 = _sum_legs(baseline_legs, members)

    # 2. Low-Dose Swap: AC recirculate (or N95 in auto) + shift flexible leg after inversion lift
    shifted_point = _best_shift_hour(hourly_curve, dep_h, max_shift_hours=2) if constraints.flexible_second_leg else dep_point
    shift_min_label = dep_m
    if shifted_point.hour == dep_h and constraints.flexible_second_leg:
        # Even within the same hour, a +25m shift reduces idling; if next hour improves, pick next hour
        next_h = min(23, dep_h + 1)
        if hourly_curve[next_h].pm25_ug_m3 < dep_point.pm25_ug_m3:
            shifted_point = hourly_curve[next_h]

    low_dose_mode: TransportMode = "car_ac_recirculate" if constraints.has_car else "open_auto"
    low_dose_mask: MaskType = "none" if constraints.has_car else "n95"
    low_dose_legs = [
        compute_leg_dose(
            label="Leg 1: Protected Cabin / Drop",
            mode=low_dose_mode,
            mask=low_dose_mask,
            distance_km=constraints.first_leg_km,
            hour_point=dep_point,
            members=members,
        )
    ]
    if constraints.second_leg_km > 0:
        leg2_members = [m for m in members if m.age_group == "adult"] or members[:1]
        low_dose_legs.append(
            compute_leg_dose(
                label=f"Leg 2: Shifted Departure ({_format_time(shifted_point.hour, shift_min_label)})",
                mode=low_dose_mode,
                mask=low_dose_mask,
                distance_km=constraints.second_leg_km,
                hour_point=shifted_point,
                members=leg2_members,
            )
        )
    ld_dur, ld_by_member, ld_total, ld_co2, ld_pm25 = _sum_legs(low_dose_legs, members)

    # 3. Low-Emission Community Swap: Metro + short feeder/masked walk respecting knee pain
    feeder_mode: TransportMode = "car_ac_recirculate" if (has_knee_constraint and constraints.has_car) else ("open_auto" if has_knee_constraint else "walk")
    feeder_mask: MaskType = "n95" if feeder_mode in ("walk", "open_auto") else "none"
    metro_dist = max(1.0, round(constraints.first_leg_km - metro_walk_km, 2))
    low_em_legs = [
        compute_leg_dose(
            label="Leg 1a: Station Access" + (" (No Long Walk)" if has_knee_constraint else " (N95 Walk)"),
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
        leg2_members = [m for m in members if m.age_group == "adult"] or members[:1]
        low_em_legs.extend(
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
    le_dur, le_by_member, le_total, le_co2, le_pm25 = _sum_legs(low_em_legs, members)

    def _pct_cut(val: float) -> float:
        if b_total <= 0:
            return 0.0
        return round(((b_total - val) / b_total) * 100.0, 1)

    baseline_tags = ["Baseline"]
    if baseline_mode == "open_auto" and has_vulnerable:
        baseline_tags.append("High kerbside spike")
    if dep_point.inversion_risk == "high":
        baseline_tags.append("Peak morning inversion")

    low_dose_tags = ["Lowest effort swap"]
    if constraints.has_car:
        low_dose_tags.append("AC Recirculate")
    else:
        low_dose_tags.append("N95 Protected")
    if shifted_point.hour > dep_h:
        low_dose_tags.append(f"Shift +{shifted_point.hour - dep_h}h")

    low_em_tags = ["Cleanest community option", "Metro"]
    if has_knee_constraint:
        low_em_tags.append("Knee-safe access")
    else:
        low_em_tags.append("N95 last-mile")

    return [
        RoutineCard(
            id="baseline",
            title="Current Routine (Baseline)",
            summary=f"{baseline_mode.replace('_', ' ').title()} at {_format_time(dep_h, dep_m)}",
            departure_time=_format_time(dep_h, dep_m),
            total_duration_min=b_dur,
            total_dose_ug=b_total,
            dose_by_member=b_by_member,
            dose_reduction_pct=0.0,
            tailpipe_co2_g=b_co2,
            tailpipe_pm25_g=b_pm25,
            co2_avoided_g=0.0,
            pm25_avoided_g=0.0,
            legs=baseline_legs,
            tags=baseline_tags,
        ),
        RoutineCard(
            id="low_dose_swap",
            title="Low-Dose Routine Swap",
            summary=(
                "Switch car AC to Recirculate + shift flexible leg"
                if constraints.has_car
                else "N95 seal + shift flexible leg past inversion peak"
            ),
            departure_time=_format_time(dep_h, dep_m),
            total_duration_min=ld_dur,
            total_dose_ug=ld_total,
            dose_by_member=ld_by_member,
            dose_reduction_pct=_pct_cut(ld_total),
            tailpipe_co2_g=ld_co2,
            tailpipe_pm25_g=ld_pm25,
            co2_avoided_g=max(0.0, round(b_co2 - ld_co2, 1)),
            pm25_avoided_g=max(0.0, round(b_pm25 - ld_pm25, 3)),
            legs=low_dose_legs,
            tags=low_dose_tags,
        ),
        RoutineCard(
            id="low_emission_swap",
            title="Metro + Clean Community Swap",
            summary=(
                "Short sheltered drop to Metro + N95 last-mile"
                if has_knee_constraint
                else "N95 walk + AC Metro to cut both dose & tailpipe emissions"
            ),
            departure_time=_format_time(dep_h, dep_m),
            total_duration_min=le_dur,
            total_dose_ug=le_total,
            dose_by_member=le_by_member,
            dose_reduction_pct=_pct_cut(le_total),
            tailpipe_co2_g=le_co2,
            tailpipe_pm25_g=le_pm25,
            co2_avoided_g=max(0.0, round(b_co2 - le_co2, 1)),
            pm25_avoided_g=max(0.0, round(b_pm25 - le_pm25, 3)),
            legs=low_em_legs,
            tags=low_em_tags,
        ),
    ]
