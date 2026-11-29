import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { BudgetSummary } from "../components/BudgetSummary";
import { ConversationalCheckbox } from "../components/ConversationalCheckbox";
import { RouteOptionCard } from "../components/RouteOptionCard";
import type { CandidateRoute } from "../types/api";

const SAMPLE_ROUTE: CandidateRoute = {
  route_id: "route-1",
  label: "Route 1",
  is_optimal: true,
  distance_km: 15.99,
  travel_time_min: 17.1,
  traffic_delay_min: 0,
  traffic_length_km: 0,
  departure_time: null,
  arrival_time: null,
  coordinates: [
    [77.21, 28.62],
    [77.32, 28.57],
  ],
  traffic_segments: [],
  instructions: [
    { offset_m: 0, travel_time_s: 60, lat: 28.62, lon: 77.21, message: "Head east on Janpath", street: "Janpath" },
  ],
  air: {
    current_us_aqi: 242,
    current_pm25: 190,
    avg_us_aqi_past_n_days: 203.3,
    avg_pm25_past_n_days: 150,
    avg_pm10_past_n_days: 220,
    avg_no2_past_n_days: 40,
    max_sample_aqi: 257,
    peak_lat: 28.6,
    peak_lon: 77.29,
    sampled_points: 4,
  },
  inhaled_dose_ug: 3.6,
  dose_by_member: [{ member_name: "Family Member", dose_ug: 3.6 }],
  health_traffic_score: 21.5,
  source: "tomtom",
};

describe("ConversationalCheckbox", () => {
  it("shows conversational feedback only when checked and invokes toggle handler", () => {
    const onCheckedChange = vi.fn();
    const { rerender } = render(
      <ConversationalCheckbox
        id="chk-n95"
        label="Wearing a fitted N95 mask"
        description="Protects against street soot."
        checkedReply="Factored in — reduces estimated dust inhaled by ~85%."
        checked={false}
        onCheckedChange={onCheckedChange}
      />
    );

    expect(screen.queryByText(/Factored in/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /Wearing a fitted N95 mask/i }));
    expect(onCheckedChange).toHaveBeenCalledWith(true);

    rerender(
      <ConversationalCheckbox
        id="chk-n95"
        label="Wearing a fitted N95 mask"
        description="Protects against street soot."
        checkedReply="Factored in — reduces estimated dust inhaled by ~85%."
        checked={true}
        onCheckedChange={onCheckedChange}
      />
    );
    expect(screen.getByText(/Factored in/)).toBeInTheDocument();
  });
});

describe("RouteOptionCard", () => {
  it("renders route air metrics, toggles turn-by-turn steps, and handles save", () => {
    const onSelect = vi.fn();
    const onToggleSteps = vi.fn();
    const onSave = vi.fn();

    render(
      <RouteOptionCard
        route={SAMPLE_ROUTE}
        pastDays={7}
        isSelected={true}
        stepsOpen={true}
        isSaved={false}
        isSaving={false}
        onSelect={onSelect}
        onToggleSteps={onToggleSteps}
        onSave={onSave}
      />
    );

    expect(screen.getByText("Healthiest Pick")).toBeInTheDocument();
    expect(screen.getByText("242 / 203.3 AQI")).toBeInTheDocument();
    expect(screen.getByText("Head east on Janpath")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Turn-by-turn/i }));
    expect(onToggleSteps).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Save Route/i }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });
});

describe("BudgetSummary", () => {
  it("renders empty state action and formatted savings metrics", () => {
    const onRefresh = vi.fn();
    const onGoPlan = vi.fn();

    const { rerender } = render(
      <BudgetSummary
        summary={{
          days: 7,
          trips_count: 0,
          total_dose_avoided_ug: 0,
          total_co2_avoided_g: 0,
          total_pm25_avoided_g: 0,
          recent_trips: [],
        }}
        loading={false}
        onRefresh={onRefresh}
        onGoPlan={onGoPlan}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Go to Plan Commute/i }));
    expect(onGoPlan).toHaveBeenCalledTimes(1);

    rerender(
      <BudgetSummary
        summary={{
          days: 7,
          trips_count: 2,
          total_dose_avoided_ug: 17257.33,
          total_co2_avoided_g: 441946.3,
          total_pm25_avoided_g: 77.8,
          recent_trips: [
            {
              id: 1,
              routine_id: "low_emission_swap",
              title: "Metro + Clean Community Swap",
              dose_avoided_ug: 17257.33,
              co2_avoided_g: 441946.3,
              pm25_avoided_g: 77.8,
              created_at: "2026-11-29T07:00:00Z",
            },
          ],
        }}
        loading={false}
        onRefresh={onRefresh}
        onGoPlan={onGoPlan}
      />
    );

    expect(screen.getByText("17257.33 µg")).toBeInTheDocument();
    expect(screen.getByText("441.95 kg")).toBeInTheDocument();
    expect(screen.getByText("Metro + Clean Community Swap")).toBeInTheDocument();
  });
});
