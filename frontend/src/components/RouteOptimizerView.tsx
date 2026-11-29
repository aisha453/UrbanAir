import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUpDown,
  Bike,
  Car,
  ChevronDown,
  ChevronUp,
  Footprints,
  Navigation,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { motion } from "motion/react";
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
import { RouteMapWidget } from "./RouteMapWidget";

interface Props {
  theme: "light" | "dark";
  household: HouseholdProfile | null;
  onCommitted: () => void;
}

function PlaceField({
  id,
  label,
  value,
  placeholder,
  onChange,
  onPick,
}: {
  id: string;
  label: string;
  value: string;
  placeholder: string;
  onChange: (text: string) => void;
  onPick: (place: PlaceSuggestion) => void;
}) {
  const [items, setItems] = useState<PlaceSuggestion[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const q = value.trim();
    if (!open || q.length < 3) {
      setItems([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .autocompletePlaces(q)
        .then((res) => setItems(res))
        .catch(() => setItems([]));
    }, 280);
    return () => clearTimeout(timer);
  }, [value, open]);

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
        {label}
      </label>
      <input
        id={id}
        type="text"
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 180)}
        placeholder={placeholder}
        className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
        style={{
          borderColor: "var(--ua-border-strong)",
          backgroundColor: "var(--ua-surface-raised)",
          color: "var(--ua-ink)",
        }}
      />
      {open && items.length > 0 && (
        <ul
          className="ua-card absolute left-0 right-0 z-20 mt-1 max-h-56 overflow-y-auto p-1"
          role="listbox"
        >
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  onPick(item);
                  setOpen(false);
                }}
                className="flex min-h-[44px] w-full flex-col items-start rounded-lg px-3 py-2 text-left text-sm hover:opacity-80"
                style={{ backgroundColor: "var(--ua-surface)" }}
              >
                <span className="font-semibold">{item.label}</span>
                <span className="text-xs" style={{ color: "var(--ua-ink-muted)" }}>
                  {item.address}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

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
        title: `${result.origin.label} → ${result.destination.label} (${route.label})`,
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
              <RotateCcw size={14} />
              <span>Demo Route</span>
            </button>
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
                <ArrowUpDown size={15} />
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

          <div className="mt-5">
            <div className="mb-2 text-sm font-semibold">How are you traveling?</div>
            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  ["car", "Car", Car],
                  ["pedestrian", "Walk", Footprints],
                  ["bicycle", "Cycle", Bike],
                ] as const
              ).map(([mode, label, Icon]) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setTravelMode(mode)}
                  className={`flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl text-sm font-semibold ${
                    travelMode === mode ? "ua-btn-primary" : "ua-btn-secondary"
                  }`}
                >
                  <Icon size={16} />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="mt-4">
            <div className="mb-2 text-sm font-semibold">Compare against past air history</div>
            <div className="grid grid-cols-3 gap-2">
              {[3, 5, 7].map((days) => (
                <button
                  key={days}
                  type="button"
                  onClick={() => setPastDays(days)}
                  className={`flex min-h-[44px] items-center justify-center rounded-xl text-sm font-semibold ${
                    pastDays === days ? "ua-btn-primary" : "ua-btn-secondary"
                  }`}
                >
                  Past {days} days
                </button>
              ))}
            </div>
          </div>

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
            <ArrowRight size={18} />
          </button>
        </form>

        {error && (
          <div role="alert" className="ua-card p-4 text-sm font-medium">
            {error}
          </div>
        )}

        {result && (
          <div className="space-y-3">
            <div className="ua-card p-4">
              <div className="mb-1 flex items-center justify-between text-xs" style={{ color: "var(--ua-ink-muted)" }}>
                <span>Our recommendation</span>
                <span>Assistant: {result.ai_provider_used}</span>
              </div>
              <p className="text-base leading-relaxed">{result.summary_text}</p>
            </div>

            {result.routes.map((r) => {
              const isSelected = selectedRouteId === r.route_id;
              const stepsOpen = stepsOpenId === r.route_id;
              const isSaved = committedRouteId === r.route_id;

              return (
                <div
                  key={r.route_id}
                  className={`ua-card p-4 ${isSelected ? "ua-card-selected" : ""}`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedRouteId(r.route_id)}
                    className="w-full text-left"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-display text-lg font-bold">{r.label}</span>
                      {r.is_optimal && (
                        <span className="ua-highlight text-sm">Healthiest Pick</span>
                      )}
                    </div>

                    <div className="mt-2.5 grid grid-cols-3 gap-2 text-sm">
                      <div>
                        <div style={{ color: "var(--ua-ink-muted)" }}>Time</div>
                        <div className="font-data font-bold">
                          {r.travel_time_min} min
                        </div>
                        <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
                          {r.traffic_delay_min > 0 ? `+${r.traffic_delay_min}m jam` : "Smooth"}
                        </div>
                      </div>
                      <div>
                        <div style={{ color: "var(--ua-ink-muted)" }}>Air now / {result.past_days}d avg</div>
                        <div className="font-data font-bold">
                          {r.air.current_us_aqi} / {r.air.avg_us_aqi_past_n_days} AQI
                        </div>
                        <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
                          Peak {r.air.max_sample_aqi} AQI
                        </div>
                      </div>
                      <div>
                        <div style={{ color: "var(--ua-ink-muted)" }}>Dust inhaled</div>
                        <div className="font-data font-bold">{r.inhaled_dose_ug} µg</div>
                        <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
                          {r.distance_km} km
                        </div>
                      </div>
                    </div>
                  </button>

                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t pt-3" style={{ borderColor: "var(--ua-border)" }}>
                    <button
                      type="button"
                      onClick={() => setStepsOpenId(stepsOpen ? null : r.route_id)}
                      className="ua-btn-secondary inline-flex min-h-[42px] items-center gap-1.5 rounded-xl px-3 text-sm font-medium"
                    >
                      <Navigation size={15} />
                      <span>Turn-by-turn ({r.instructions.length})</span>
                      {stepsOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                    </button>

                    <button
                      type="button"
                      disabled={committingId === r.route_id || isSaved}
                      onClick={() => handleSaveRoute(r)}
                      className="ua-btn-primary inline-flex min-h-[42px] flex-1 items-center justify-center gap-1.5 rounded-xl px-3 text-sm font-semibold"
                    >
                      {isSaved ? (
                        <>
                          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8">
                            <motion.path
                              d="M5 13l4 4L19 7"
                              initial={{ pathLength: 0 }}
                              animate={{ pathLength: 1 }}
                              transition={{ duration: 0.28 }}
                            />
                          </svg>
                          <span>Saved</span>
                        </>
                      ) : (
                        <>
                          <ShieldCheck size={15} />
                          <span>{committingId === r.route_id ? "Saving..." : "Save Route"}</span>
                        </>
                      )}
                    </button>
                  </div>

                  {stepsOpen && r.instructions.length > 0 && (
                    <ol className="mt-3 max-h-48 space-y-1.5 overflow-y-auto border-t pt-2.5 text-sm" style={{ borderColor: "var(--ua-border)", color: "var(--ua-ink-muted)" }}>
                      {r.instructions.map((st, idx) => (
                        <li key={idx}>
                          <span className="font-data font-semibold" style={{ color: "var(--ua-ink)" }}>
                            {idx + 1}.
                          </span>{" "}
                          {st.message}
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              );
            })}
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
