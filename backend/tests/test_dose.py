from __future__ import annotations

from app.choreograph import parse_constraints_deterministic
from app.dose import build_routine_cards, compute_leg_dose, corridor_concentration
from app.providers import _synthetic_hourly_fallback
from app.schemas import (
    ChoreographRequest,
    HouseholdMember,
    HouseholdProfile,
    ParsedConstraints,
)


def test_mode_and_mask_dose_physics() -> None:
    curve = _synthetic_hourly_fallback()
    hour8 = curve[8]
    rider = [HouseholdMember(name="Adult", age_group="adult")]

    open_auto = compute_leg_dose("Auto", "open_auto", 5.0, hour8, rider, mask="none")
    ac_fresh = compute_leg_dose("Car Fresh", "car_ac_fresh", 5.0, hour8, rider, mask="none")
    ac_recirc = compute_leg_dose("Car Recirc", "car_ac_recirculate", 5.0, hour8, rider, mask="none")
    metro = compute_leg_dose("Metro", "ac_metro", 5.0, hour8, rider, mask="none")
    walk_unmasked = compute_leg_dose("Walk", "walk", 1.0, hour8, rider, mask="none")
    walk_surgical = compute_leg_dose("Walk Surgical", "walk", 1.0, hour8, rider, mask="surgical")
    walk_n95 = compute_leg_dose("Walk N95", "walk", 1.0, hour8, rider, mask="n95")

    assert open_auto.dose_by_member[0].dose_ug > ac_fresh.dose_by_member[0].dose_ug
    assert ac_fresh.dose_by_member[0].dose_ug > ac_recirc.dose_by_member[0].dose_ug
    assert ac_recirc.dose_by_member[0].dose_ug > metro.dose_by_member[0].dose_ug
    assert walk_n95.dose_by_member[0].dose_ug < walk_surgical.dose_by_member[0].dose_ug < walk_unmasked.dose_by_member[0].dose_ug
    assert walk_n95.dose_by_member[0].dose_ug < walk_unmasked.dose_by_member[0].dose_ug * 0.2


def test_boundary_layer_and_rush_hour_scaling() -> None:
    shallow = corridor_concentration(100.0, boundary_layer_m=150.0, hour=8, mode="open_auto")
    moderate = corridor_concentration(100.0, boundary_layer_m=250.0, hour=13, mode="open_auto")
    clear = corridor_concentration(100.0, boundary_layer_m=900.0, hour=13, mode="open_auto")
    metro_rush = corridor_concentration(100.0, boundary_layer_m=900.0, hour=8, mode="ac_metro")

    assert shallow > moderate > clear
    assert clear == 100.0
    assert metro_rush == 100.0  # underground/enclosed metro skips roadway rush-hour multiplier


def test_age_group_ventilation_differences() -> None:
    curve = _synthetic_hourly_fallback()
    members = [
        HouseholdMember(name="Child", age_group="child"),
        HouseholdMember(name="Elderly", age_group="elderly"),
        HouseholdMember(name="Adult", age_group="adult"),
    ]
    leg = compute_leg_dose("Walk", "walk", 1.0, curve[8], members, mask="none")
    by_name = {d.member_name: d.dose_ug for d in leg.dose_by_member}
    assert by_name["Child"] < by_name["Elderly"] < by_name["Adult"]


def test_build_routine_cards_demo_scenario_respects_knee_and_reduces_dose() -> None:
    curve = _synthetic_hourly_fallback()
    constraints = ParsedConstraints(
        city="Delhi",
        first_leg_km=5.0,
        second_leg_km=8.0,
        departure_hour=8,
        departure_minute=15,
        flexible_second_leg=True,
        has_car=True,
        metro_walk_m=700,
        members=[
            HouseholdMember(name="Child", age_group="child"),
            HouseholdMember(name="Grandma", age_group="elderly", asthma=True, knee_pain=True, max_walk_m=250),
            HouseholdMember(name="Commuter", age_group="adult"),
        ],
    )
    cards = build_routine_cards(constraints, curve)
    assert [c.id for c in cards] == ["baseline", "low_dose_swap", "low_emission_swap"]

    baseline, low_dose, low_em = cards
    assert low_dose.total_dose_ug < baseline.total_dose_ug
    assert low_dose.dose_reduction_pct > 50.0
    assert low_em.co2_avoided_g > 0
    assert low_em.pm25_avoided_g > 0
    assert low_em.legs[0].mode != "walk"


def test_build_routine_cards_no_car_single_leg() -> None:
    curve = _synthetic_hourly_fallback()
    constraints = ParsedConstraints(
        city="Mumbai",
        first_leg_km=6.0,
        second_leg_km=0.0,
        departure_hour=9,
        departure_minute=0,
        flexible_second_leg=False,
        has_car=False,
        metro_walk_m=500,
        members=[HouseholdMember(name="Commuter", age_group="adult")],
    )
    cards = build_routine_cards(constraints, curve)
    assert len(cards) == 3
    assert cards[0].legs[0].mode == "open_auto"
    assert cards[1].legs[0].mask == "n95"
    assert cards[2].co2_avoided_g > 0


def test_deterministic_parser_extracts_constraints_and_defaults() -> None:
    parsed = parse_constraints_deterministic(
        ChoreographRequest(
            prompt="Mumbai school drop 7:45 am (4.5 km), then office 11 km. No car, metro is 500m away, grandma has knee pain and asthma."
        )
    )
    assert parsed.city == "Mumbai"
    assert parsed.first_leg_km == 4.5
    assert parsed.second_leg_km == 11.0
    assert (parsed.departure_hour, parsed.departure_minute) == (7, 45)
    assert parsed.has_car is False
    assert parsed.metro_walk_m == 500
    assert any(m.age_group == "child" for m in parsed.members)
    assert any(m.age_group == "elderly" and m.knee_pain and m.asthma for m in parsed.members)

    minimal = parse_constraints_deterministic(
        ChoreographRequest(prompt="quick ride"),
        saved_household=HouseholdProfile(city="Pune", has_car=False),
    )
    assert minimal.city == "Pune"
    assert minimal.has_car is False
    assert len(minimal.members) == 1
