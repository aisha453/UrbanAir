import { Clock } from "lucide-react";
import type { HourlyPoint } from "../types/api";

interface Props {
  curve: HourlyPoint[];
  departureHour: number;
}

const RISK_LABEL: Record<HourlyPoint["inversion_risk"], string> = {
  high: "Trapped air",
  moderate: "Clearing",
  low: "Clearer air",
};

export function InversionStrip({ curve, departureHour }: Props) {
  const start = Math.max(0, departureHour - 1);
  const windowPoints = curve.slice(start, Math.min(24, start + 6));
  const maxPm = Math.max(1, ...windowPoints.map((p) => p.pm25_ug_m3));

  return (
    <section className="ua-card p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Clock size={18} />
          <h2 className="font-display text-xl font-bold">
            Should you leave 30 to 60 minutes later?
          </h2>
        </div>
        <p className="text-sm" style={{ color: "var(--ua-ink-muted)" }}>
          Morning pollution lifts as the sun warms the air
        </p>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-2.5 sm:grid-cols-6">
        {windowPoints.map((pt) => {
          const heightPct = Math.max(22, Math.round((pt.pm25_ug_m3 / maxPm) * 100));
          const isCurrent = pt.hour === departureHour;

          return (
            <div
              key={pt.hour}
              className={`flex flex-col items-center rounded-xl border px-2 py-3 ${
                isCurrent ? "ua-card-selected" : ""
              }`}
              style={{
                borderColor: isCurrent ? "var(--ua-ink)" : "var(--ua-border)",
                backgroundColor: isCurrent ? "var(--ua-surface-raised)" : "var(--ua-bg)",
              }}
              title={`Boundary layer height: ${Math.round(pt.boundary_layer_m)} m`}
            >
              <div className="flex h-16 w-full items-end justify-center">
                <div
                  className="w-7 rounded-t-md transition-all"
                  style={{
                    height: `${heightPct}%`,
                    backgroundColor: "var(--ua-ink)",
                    opacity: pt.inversion_risk === "high" ? 0.92 : pt.inversion_risk === "moderate" ? 0.58 : 0.32,
                  }}
                />
              </div>
              <div className="font-data mt-2 text-sm font-bold">
                {Math.round(pt.pm25_ug_m3)}{" "}
                <span className="text-xs font-normal" style={{ color: "var(--ua-ink-muted)" }}>
                  µg/m³
                </span>
              </div>
              <div className="font-data text-sm font-semibold">{pt.time_label}</div>
              <div className="text-xs" style={{ color: "var(--ua-ink-muted)" }}>
                {isCurrent ? "Your time" : RISK_LABEL[pt.inversion_risk]}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
