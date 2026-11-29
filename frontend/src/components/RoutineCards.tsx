import { Check, Leaf, ShieldCheck } from "lucide-react";
import { motion } from "motion/react";
import type { RoutineCard } from "../types/api";

interface Props {
  cards: RoutineCard[];
  committingId: string | null;
  committedId: string | null;
  onCommit: (card: RoutineCard, baselineDose: number) => void;
}

export function RoutineCards({ cards, committingId, committedId, onCommit }: Props) {
  const baselineDose = cards[0]?.total_dose_ug ?? 0;

  return (
    <section aria-label="Recommended commute routines">
      <h2 className="font-display mb-4 text-2xl font-bold">Three Ways to Take This Trip</h2>
      <div className="grid gap-5 md:grid-cols-3">
        {cards.map((card) => {
          const isBaseline = card.id === "baseline";
          const isCommitted = committedId === card.id;
          const isBusy = committingId === card.id;

          return (
            <article
              key={card.id}
              className={`ua-card flex flex-col justify-between p-5 ${
                isCommitted || (!isBaseline && card.id === "low_emission_swap")
                  ? "ua-card-selected"
                  : ""
              }`}
            >
              <div>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-display text-xl font-bold leading-snug">{card.title}</h3>
                  {card.dose_reduction_pct > 0 && (
                    <span className="ua-highlight font-data text-sm">
                      -{card.dose_reduction_pct}% dust
                    </span>
                  )}
                </div>

                <p className="mt-1.5 text-sm leading-relaxed" style={{ color: "var(--ua-ink-muted)" }}>
                  {card.summary}
                </p>

                <div
                  className="mt-4 flex items-baseline justify-between border-y py-3.5"
                  style={{ borderColor: "var(--ua-border)" }}
                >
                  <div>
                    <div className="text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                      Total dust inhaled
                    </div>
                    <div className="font-data mt-0.5 text-[32px] font-bold leading-none">
                      {card.total_dose_ug}{" "}
                      <span className="text-base font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                        µg
                      </span>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                      Trip time
                    </div>
                    <div className="font-data mt-0.5 text-xl font-semibold">
                      {card.total_duration_min} min
                    </div>
                  </div>
                </div>

                <div className="mt-3.5 space-y-1.5">
                  {card.dose_by_member.map((m) => (
                    <div key={m.member_name} className="flex items-center justify-between text-sm">
                      <span style={{ color: "var(--ua-ink-muted)" }}>{m.member_name}</span>
                      <span className="font-data font-semibold">{m.dose_ug} µg</span>
                    </div>
                  ))}
                </div>

                {card.co2_avoided_g > 0 && (
                  <div
                    className="mt-4 flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium"
                    style={{ backgroundColor: "var(--ua-surface-muted)", color: "var(--ua-ink)" }}
                  >
                    <Leaf size={16} className="shrink-0" />
                    <span>
                      Avoids <span className="font-data font-bold">{card.co2_avoided_g} g CO₂</span>{" "}
                      &amp; <span className="font-data font-bold">{card.pm25_avoided_g} g</span>{" "}
                      tailpipe soot
                    </span>
                  </div>
                )}

                <div
                  className="mt-4 space-y-2 border-t pt-3.5"
                  style={{ borderColor: "var(--ua-border)" }}
                >
                  {card.legs.map((leg, i) => (
                    <div key={i} className="text-sm leading-snug" style={{ color: "var(--ua-ink-muted)" }}>
                      <span className="font-semibold" style={{ color: "var(--ua-ink)" }}>
                        {leg.label}:
                      </span>{" "}
                      {leg.mode.replaceAll("_", " ")}
                      {leg.mask !== "none" ? ` (${leg.mask.toUpperCase()})` : ""} ·{" "}
                      <span className="font-data">{leg.distance_km} km</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="mt-5">
                <button
                  type="button"
                  disabled={isBusy || isCommitted}
                  onClick={() => onCommit(card, baselineDose)}
                  className={`relative flex min-h-[48px] w-full items-center justify-center gap-2 overflow-hidden rounded-xl px-4 text-sm font-semibold transition-colors ${
                    isCommitted
                      ? "ua-btn-primary"
                      : isBaseline
                        ? "ua-btn-secondary"
                        : "ua-btn-primary"
                  }`}
                >
                  {isCommitted ? (
                    <>
                      <svg
                        width="16"
                        height="16"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.8"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <motion.path
                          d="M5 13l4 4L19 7"
                          initial={{ pathLength: 0, opacity: 0 }}
                          animate={{ pathLength: 1, opacity: 1 }}
                          transition={{ duration: 0.3, ease: [0, 0, 0.58, 1] }}
                        />
                      </svg>
                      <span>Saved to My Savings</span>
                    </>
                  ) : isBusy ? (
                    <span>Saving your choice...</span>
                  ) : isBaseline ? (
                    <>
                      <Check size={16} />
                      <span>Log Baseline</span>
                    </>
                  ) : (
                    <>
                      <ShieldCheck size={17} />
                      <span>Choose This Routine</span>
                    </>
                  )}
                </button>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
