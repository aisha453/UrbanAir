import { ChevronDown, ChevronUp, Navigation, ShieldCheck } from "lucide-react";
import { motion } from "motion/react";
import type { CandidateRoute } from "../types/api";

interface Props {
  route: CandidateRoute;
  pastDays: number;
  isSelected: boolean;
  stepsOpen: boolean;
  isSaved: boolean;
  isSaving: boolean;
  onSelect: () => void;
  onToggleSteps: () => void;
  onSave: () => void;
}

export function RouteOptionCard({
  route,
  pastDays,
  isSelected,
  stepsOpen,
  isSaved,
  isSaving,
  onSelect,
  onToggleSteps,
  onSave,
}: Props) {
  const stepsListId = `steps-${route.route_id}`;

  return (
    <article className={`ua-card p-4 ${isSelected ? "ua-card-selected" : ""}`}>
      <button
        type="button"
        aria-pressed={isSelected}
        onClick={onSelect}
        className="w-full text-left"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-display text-lg font-bold">{route.label}</span>
          {route.is_optimal && <span className="ua-highlight text-sm">Healthiest Pick</span>}
        </div>

        <div className="mt-2.5 grid grid-cols-3 gap-2 text-sm">
          <div>
            <div style={{ color: "var(--ua-ink-muted)" }}>Time</div>
            <div className="font-data font-bold">{route.travel_time_min} min</div>
            <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
              {route.traffic_delay_min > 0 ? `+${route.traffic_delay_min}m jam` : "Smooth"}
            </div>
          </div>
          <div>
            <div style={{ color: "var(--ua-ink-muted)" }}>Air now / {pastDays}d avg</div>
            <div className="font-data font-bold">
              {route.air.current_us_aqi} / {route.air.avg_us_aqi_past_n_days} AQI
            </div>
            <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
              Peak {route.air.max_sample_aqi} AQI
            </div>
          </div>
          <div>
            <div style={{ color: "var(--ua-ink-muted)" }}>Dust inhaled</div>
            <div className="font-data font-bold">{route.inhaled_dose_ug} µg</div>
            <div className="text-xs" style={{ color: "var(--ua-ink-soft)" }}>
              {route.distance_km} km
            </div>
          </div>
        </div>
      </button>

      <div className="mt-3 flex flex-wrap items-center gap-2 border-t pt-3" style={{ borderColor: "var(--ua-border)" }}>
        <button
          type="button"
          aria-expanded={stepsOpen}
          aria-controls={stepsListId}
          onClick={onToggleSteps}
          className="ua-btn-secondary inline-flex min-h-[42px] items-center gap-1.5 rounded-xl px-3 text-sm font-medium"
        >
          <Navigation size={15} />
          <span>Turn-by-turn ({route.instructions.length})</span>
          {stepsOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>

        <button
          type="button"
          disabled={isSaving || isSaved}
          onClick={onSave}
          className="ua-btn-primary inline-flex min-h-[42px] flex-1 items-center justify-center gap-1.5 rounded-xl px-3 text-sm font-semibold"
        >
          {isSaved ? (
            <>
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" aria-hidden="true">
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
              <span>{isSaving ? "Saving..." : "Save Route"}</span>
            </>
          )}
        </button>
      </div>

      {stepsOpen && route.instructions.length > 0 && (
        <ol
          id={stepsListId}
          className="mt-3 max-h-48 space-y-1.5 overflow-y-auto border-t pt-2.5 text-sm"
          style={{ borderColor: "var(--ua-border)", color: "var(--ua-ink-muted)" }}
        >
          {route.instructions.map((st, idx) => (
            <li key={idx}>
              <span className="font-data font-semibold" style={{ color: "var(--ua-ink)" }}>
                {idx + 1}.
              </span>{" "}
              {st.message}
            </li>
          ))}
        </ol>
      )}
    </article>
  );
}
