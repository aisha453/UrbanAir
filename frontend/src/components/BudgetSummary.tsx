import { ArrowLeft, RefreshCw } from "lucide-react";
import type { TripSummaryResponse } from "../types/api";

interface Props {
  summary: TripSummaryResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onGoPlan: () => void;
}

export function BudgetSummary({ summary, loading, onRefresh, onGoPlan }: Props) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-2xl font-bold">My 7-Day Clean Air Savings</h2>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="ua-btn-secondary inline-flex min-h-[44px] items-center gap-2 rounded-xl px-4 text-sm font-semibold disabled:opacity-50"
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          <span>{loading ? "Refreshing..." : "Refresh"}</span>
        </button>
      </div>

      {summary && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="ua-card p-5">
              <div className="text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                Dust kept out of lungs
              </div>
              <div className="font-data mt-2 text-3xl font-bold">
                {summary.total_dose_avoided_ug} µg
              </div>
            </div>
            <div className="ua-card p-5">
              <div className="text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                Tailpipe CO₂ avoided
              </div>
              <div className="font-data mt-2 text-3xl font-bold">
                {(summary.total_co2_avoided_g / 1000).toFixed(2)} kg
              </div>
            </div>
            <div className="ua-card p-5">
              <div className="text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                Routines saved this week
              </div>
              <div className="font-data mt-2 text-3xl font-bold">{summary.trips_count}</div>
            </div>
          </div>

          <div className="ua-card p-5 sm:p-6">
            <h3 className="font-display text-xl font-bold">Saved Commute History</h3>
            {summary.recent_trips.length === 0 ? (
              <div className="mt-3 space-y-3">
                <p className="text-base" style={{ color: "var(--ua-ink-muted)" }}>
                  You haven&apos;t saved a commute routine yet. Plan a trip and click{" "}
                  <span className="ua-highlight">Choose This Routine</span> to track your savings.
                </p>
                <button
                  type="button"
                  onClick={onGoPlan}
                  className="ua-btn-primary inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 text-sm font-semibold"
                >
                  <ArrowLeft size={16} />
                  <span>Go to Plan Commute</span>
                </button>
              </div>
            ) : (
              <div className="mt-4 divide-y" style={{ borderColor: "var(--ua-border)" }}>
                {summary.recent_trips.map((t) => (
                  <div
                    key={t.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
                    style={{ borderColor: "var(--ua-border)" }}
                  >
                    <div>
                      <div className="font-semibold">{t.title}</div>
                      <div style={{ color: "var(--ua-ink-muted)" }}>
                        {new Date(t.created_at).toLocaleString()}
                      </div>
                    </div>
                    <div className="font-data text-right font-semibold">
                      <div>-{t.dose_avoided_ug} µg dust</div>
                      <div style={{ color: "var(--ua-ink-muted)" }}>
                        -{t.co2_avoided_g} g CO₂
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
