import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { BudgetSummary } from "../components/BudgetSummary";
import { ConversationalCheckbox } from "../components/ConversationalCheckbox";
import { InversionStrip } from "../components/InversionStrip";
import { PlaceField } from "../components/PlaceField";
import { RouteOptionCard } from "../components/RouteOptionCard";
import { RoutineCards } from "../components/RoutineCards";
import type { CandidateRoute, HourlyPoint, RoutineCard } from "../types/api";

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

describe("RoutineCards and InversionStrip", () => {
  it("renders routine cards with dose reductions and triggers commit", () => {
    const cards: RoutineCard[] = [
      {
        id: "baseline",
        title: "Current Routine",
        summary: "Standard car drive",
        departure_time: "08:15",
        total_duration_min: 32,
        total_dose_ug: 100,
        dose_by_member: [{ member_name: "Child", dose_ug: 100 }],
        dose_reduction_pct: 0,
        tailpipe_co2_g: 2000,
        tailpipe_pm25_g: 0.3,
        co2_avoided_g: 0,
        pm25_avoided_g: 0,
        legs: [
          {
            label: "Leg 1",
            mode: "car_ac_fresh",
            mask: "none",
            duration_min: 32,
            distance_km: 8,
            corridor_pm25: 120,
            dose_by_member: [{ member_name: "Child", dose_ug: 100 }],
          },
        ],
        tags: [],
      },
      {
        id: "low_emission_swap",
        title: "Metro + Clean Swap",
        summary: "N95 walk + AC Metro",
        departure_time: "08:45",
        total_duration_min: 28,
        total_dose_ug: 20,
        dose_by_member: [{ member_name: "Child", dose_ug: 20 }],
        dose_reduction_pct: 80,
        tailpipe_co2_g: 250,
        tailpipe_pm25_g: 0,
        co2_avoided_g: 1750,
        pm25_avoided_g: 0.3,
        legs: [
          {
            label: "Metro",
            mode: "ac_metro",
            mask: "n95",
            duration_min: 28,
            distance_km: 8,
            corridor_pm25: 40,
            dose_by_member: [{ member_name: "Child", dose_ug: 20 }],
          },
        ],
        tags: [],
      },
    ];
    const onCommit = vi.fn();
    render(<RoutineCards cards={cards} committingId={null} committedId={null} onCommit={onCommit} />);

    expect(screen.getByText("-80% dust")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Choose This Routine/i }));
    expect(onCommit).toHaveBeenCalledWith(cards[1], 100);
  });

  it("renders hourly inversion strip window with departure marker", () => {
    const curve: HourlyPoint[] = Array.from({ length: 24 }, (_, hour) => ({
      hour,
      time_label: `${String(hour).padStart(2, "0")}:00`,
      pm25_ug_m3: hour < 9 ? 195 : 85,
      boundary_layer_m: hour < 9 ? 180 : 900,
      inversion_risk: hour < 9 ? "high" : "low",
    }));

    render(<InversionStrip curve={curve} departureHour={8} />);
    expect(screen.getByText("Your time")).toBeInTheDocument();
    expect(screen.getByText("08:00")).toBeInTheDocument();
  });
});

describe("PlaceField", () => {
  it("renders a clear button when text is present and clears value on click", () => {
    const onChange = vi.fn();
    render(
      <PlaceField
        id="opt-origin"
        label="Starting from"
        value="Howrah Junction, Kolkata"
        placeholder="Enter starting address"
        onChange={onChange}
        onPick={vi.fn()}
      />
    );

    const clearBtn = screen.getByRole("button", { name: /Clear Starting from/i });
    fireEvent.mouseDown(clearBtn);
    expect(onChange).toHaveBeenCalledWith("");
  });
});

