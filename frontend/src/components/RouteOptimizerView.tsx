import { useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpDown, Bike, Car, Footprints, RotateCcw } from "lucide-react";
import { api } from "../lib/api";
import type {
  CandidateRoute,
  HouseholdMember,
  HouseholdProfile,
  OptimizeRouteResponse,
  PlaceSuggestion,
  RouteTravelMode,
} from "../types/api";
import { ConversationalCheckbox } from "./ConversationalCheckbox";
import { PlaceField } from "./PlaceField";
import { RouteMapWidget } from "./RouteMapWidget";
import { RouteOptionCard } from "./RouteOptionCard";

interface Props {
  theme: "light" | "dark";
  household: HouseholdProfile | null;
  onCommitted: () => void;
}

const TRAVEL_MODES = [
  ["car", "Car", Car],
  ["pedestrian", "Walk", Footprints],
  ["bicycle", "Cycle", Bike],
] as const;

const CITY_PRESETS = [
  { label: "Delhi", origin: "Connaught Place, Delhi", dest: "Noida Sector 18" },
  { label: "Kolkata", origin: "Howrah Junction, Kolkata", dest: "Salt Lake, Kolkata" },
  { label: "Mumbai", origin: "Bandra, Mumbai", dest: "Andheri, Mumbai" },
  { label: "Bengaluru", origin: "Indiranagar, Bengaluru", dest: "Koramangala, Bengaluru" },
] as const;

export function RouteOptimizerView({ theme, household, onCommitted }: Props) {
  const [originText, setOriginText] = useState("Connaught Place, Delhi");
  const [destText, setDestText] = useState("Noida Sector 18");
  const [originPicked, setOriginPicked] = useState<PlaceSuggestion | null>(null);
  const [destPicked, setDestPicked] = useState<PlaceSuggestion | null>(null);

  const [travelMode, setTravelMode] = useState<RouteTravelMode>("car");
  const [pastDays, setPastDays] = useState<number>(7);
  const [sensitiveLungs, setSensitiveLungs] = useState<boolean>(true);
  const [acRecirculate, setAcRecirculate] = useState<boolean>(true);
  const [hasN95, setHasN95] = useState<boolean>(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<OptimizeRouteResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [stepsOpenId, setStepsOpenId] = useState<string | null>(null);
  const [committedRouteId, setCommittedRouteId] = useState<string | null>(null);
  const [committingId, setCommittingId] = useState<string | null>(null);

  const handleSwap = () => {
    setOriginText(destText);
    setDestText(originText);
    setOriginPicked(destPicked);
    setDestPicked(originPicked);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!originText.trim() || !destText.trim()) return;
    setError(null);
    setLoading(true);
    setCommittedRouteId(null);

    const members: HouseholdMember[] =
      household?.members && household.members.length > 0
        ? household.members
        : [
            {
              name: sensitiveLungs ? "Family Member" : "You",
              age_group: sensitiveLungs ? "elderly" : "adult",
              asthma: sensitiveLungs,
              knee_pain: false,
              max_walk_m: 1000,
            },
          ];

    try {
      const resp = await api.optimizeRoute({
        origin: originText.trim(),
        destination: destText.trim(),
        origin_lat: originPicked?.lat,
        origin_lon: originPicked?.lon,
        dest_lat: destPicked?.lat,
        dest_lon: destPicked?.lon,
        travel_mode: travelMode,
        past_days: pastDays,
        has_n95: hasN95,
        ac_recirculate: acRecirculate,
        use_saved_household: false,
        members,
      });
      setResult(resp);
      setSelectedRouteId(resp.optimal_route_id);
      setStepsOpenId(resp.optimal_route_id);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not find routes right now. Please check both places and try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSaveRoute = async (route: CandidateRoute) => {
    if (!result) return;
    const worstDose = Math.max(...result.routes.map((r) => r.inhaled_dose_ug));
    setCommittingId(route.route_id);
    setError(null);
    try {
      await api.commitTrip({
        routine_id: route.is_optimal ? "low_dose_swap" : "baseline",
        title: `${result.origin.label} → ${result.destination.label} (${route.label})`.slice(0, 195),
        baseline_dose_ug: worstDose,
        chosen_dose_ug: route.inhaled_dose_ug,
        co2_avoided_g: travelMode === "car" ? 0 : Math.round(route.distance_km * 140),
        pm25_avoided_g: travelMode === "car" ? 0 : Number((route.distance_km * 0.025).toFixed(3)),
      });
      setCommittedRouteId(route.route_id);
      onCommitted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save this route.");
    } finally {
      setCommittingId(null);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[430px_1fr] lg:items-start">
      <div className="space-y-5">
        <form onSubmit={handleSubmit} className="ua-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-2xl font-bold">Find a Healthier Route</h2>
            <button
              type="button"
              onClick={() => {
                setOriginText("Connaught Place, Delhi");
                setDestText("Noida Sector 18");
                setOriginPicked(null);
                setDestPicked(null);
              }}
              className="ua-btn-secondary inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3 text-xs font-medium"
            >
              <RotateCcw size={14} aria-hidden="true" />
              <span>Demo Route</span>
            </button>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-medium" style={{ color: "var(--ua-ink-muted)" }}>
              Quick city:
            </span>
            {CITY_PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setOriginText(preset.origin);
                  setDestText(preset.dest);
                  setOriginPicked(null);
                  setDestPicked(null);
                }}
                className="ua-btn-secondary rounded-lg px-2.5 py-1 text-xs font-medium"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="mt-4 space-y-3">
            <PlaceField
              id="opt-origin"
              label="Starting from"
              value={originText}
              placeholder="Enter starting address"
              onChange={(text) => {
                setOriginText(text);
                setOriginPicked(null);
              }}
              onPick={(place) => {
                setOriginText(place.address);
                setOriginPicked(place);
              }}
            />

            <div className="flex justify-end">
              <button
                type="button"
                onClick={handleSwap}
                className="ua-btn-secondary inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3 text-sm font-medium"
              >
                <ArrowUpDown size={15} aria-hidden="true" />
                <span>Swap Places</span>
              </button>
            </div>

            <PlaceField
              id="opt-dest"
              label="Going to"
              value={destText}
              placeholder="Enter destination"
              onChange={(text) => {
                setDestText(text);
                setDestPicked(null);
              }}
              onPick={(place) => {
                setDestText(place.address);
                setDestPicked(place);
              }}
            />
          </div>

          <fieldset className="mt-5">
            <legend className="mb-2 text-sm font-semibold">How are you traveling?</legend>
            <div className="grid grid-cols-3 gap-2">
              {TRAVEL_MODES.map(([mode, label, Icon]) => (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={travelMode === mode}
                  onClick={() => setTravelMode(mode)}
                  className={`flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl text-sm font-semibold ${
                    travelMode === mode ? "ua-btn-primary" : "ua-btn-secondary"
                  }`}
                >
                  <Icon size={16} aria-hidden="true" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset className="mt-4">
            <legend className="mb-2 text-sm font-semibold">Compare against past air history</legend>
            <div className="grid grid-cols-3 gap-2">
              {[3, 5, 7].map((days) => (
                <button
                  key={days}
                  type="button"
                  aria-pressed={pastDays === days}
                  onClick={() => setPastDays(days)}
                  className={`flex min-h-[44px] items-center justify-center rounded-xl text-sm font-semibold ${
                    pastDays === days ? "ua-btn-primary" : "ua-btn-secondary"
                  }`}
                >
                  Past {days} days
                </button>
              ))}
            </div>
          </fieldset>

          <div className="mt-4 space-y-2.5">
            <ConversationalCheckbox
              id="opt-asthma"
              label="Someone has asthma or sensitive lungs"
              description="Gives cleaner roads higher priority over saving 2 minutes."
              checkedReply="Got it — we'll rank cleaner air higher than a tiny time saving."
              checked={sensitiveLungs}
              onCheckedChange={setSensitiveLungs}
            />
            {travelMode === "car" && (
              <ConversationalCheckbox
                id="opt-recirc"
                label="Keep car AC on Recirculate"
                description="Blocks outside exhaust from entering the cabin."
                checkedReply="Good choice — cuts inside dust by about half compared to fresh air."
                checked={acRecirculate}
                onCheckedChange={setAcRecirculate}
              />
            )}
            <ConversationalCheckbox
              id="opt-n95"
              label="Wearing a fitted N95 mask"
              description="Protects against street soot on walks or rides."
              checkedReply="Factored in — reduces estimated dust inhaled by ~85%."
              checked={hasN95}
              onCheckedChange={setHasN95}
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="ua-btn-primary mt-5 flex min-h-[50px] w-full items-center justify-center gap-2 rounded-xl px-5 text-base font-semibold disabled:opacity-50"
          >
            <span>{loading ? "Checking live traffic & air..." : "Find Cleanest Route"}</span>
            <ArrowRight size={18} aria-hidden="true" />
          </button>
        </form>

        {error && (
          <div role="alert" className="ua-card p-4 text-sm font-medium">
            {error}
          </div>
        )}

        {result && (
          <div className="space-y-3" aria-live="polite">
            <div className="ua-card p-4">
              <div className="mb-1 flex items-center justify-between text-xs" style={{ color: "var(--ua-ink-muted)" }}>
                <span>Our recommendation</span>
                <span>Assistant: {result.ai_provider_used}</span>
              </div>
              <p className="text-base leading-relaxed">{result.summary_text}</p>
            </div>

            {result.routes.map((r) => (
              <RouteOptionCard
                key={r.route_id}
                route={r}
                pastDays={result.past_days}
                isSelected={selectedRouteId === r.route_id}
                stepsOpen={stepsOpenId === r.route_id}
                isSaved={committedRouteId === r.route_id}
                isSaving={committingId === r.route_id}
                onSelect={() => setSelectedRouteId(r.route_id)}
                onToggleSteps={() => setStepsOpenId(stepsOpenId === r.route_id ? null : r.route_id)}
                onSave={() => handleSaveRoute(r)}
              />
            ))}
          </div>
        )}
      </div>

      <div className="lg:sticky lg:top-6">
        <RouteMapWidget
          theme={theme}
          origin={result?.origin}
          destination={result?.destination}
          routes={result?.routes || []}
          selectedRouteId={selectedRouteId}
          onSelectRoute={setSelectedRouteId}
        />
      </div>
    </div>
  );
}
