import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpDown, RotateCcw, Save } from "lucide-react";
import type { HouseholdMember, HouseholdProfile } from "../types/api";
import { ConversationalCheckbox } from "./ConversationalCheckbox";

const DEMO_PROMPT =
  "School drop 8:15 AM (5 km), then office 9:30 AM. Have a car, metro is 700m away, grandma has asthma.";

interface Props {
  household: HouseholdProfile | null;
  loading: boolean;
  savingFamily: boolean;
  onSubmit: (payload: {
    prompt: string;
    city: string;
    origin?: string;
    destination?: string;
    useSavedHousehold: boolean;
  }) => void;
  onSaveFamily: (profile: HouseholdProfile) => void;
}

export function CommutePrompt({
  household,
  loading,
  savingFamily,
  onSubmit,
  onSaveFamily,
}: Props) {
  const [prompt, setPrompt] = useState(DEMO_PROMPT);
  const [city, setCity] = useState(household?.city || "Delhi");
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");

  const [hasGrandma, setHasGrandma] = useState(true);
  const [hasChild, setHasChild] = useState(true);
  const [hasCar, setHasCar] = useState(true);
  const [hasN95, setHasN95] = useState(false);

  useEffect(() => {
    if (!household) return;
    setCity(household.city || "Delhi");
    setHasCar(household.has_car);
    setHasN95(household.has_n95);
    if (household.members.length > 0) {
      setHasGrandma(household.members.some((m) => m.age_group === "elderly"));
      setHasChild(household.members.some((m) => m.age_group === "child"));
    }
  }, [household]);

  const buildProfile = (): HouseholdProfile => {
    const members: HouseholdMember[] = [];
    if (hasChild) {
      members.push({
        name: "Child",
        age_group: "child",
        asthma: false,
        knee_pain: false,
        max_walk_m: 800,
      });
    }
    if (hasGrandma) {
      members.push({
        name: "Grandma",
        age_group: "elderly",
        asthma: true,
        knee_pain: true,
        max_walk_m: 250,
      });
    }
    members.push({
      name: "You",
      age_group: "adult",
      asthma: false,
      knee_pain: false,
      max_walk_m: 1500,
    });
    return {
      city: city.trim() || "Delhi",
      default_origin: origin.trim() || null,
      has_car: hasCar,
      has_n95: hasN95,
      members,
    };
  };

  const handleSwapPlaces = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    const contextNotes: string[] = [];
    if (!hasCar) contextNotes.push("no car");
    if (hasN95) contextNotes.push("wearing N95");
    const enrichedPrompt = contextNotes.length
      ? `${prompt.trim()} (${contextNotes.join(", ")})`
      : prompt.trim();

    onSubmit({
      prompt: enrichedPrompt,
      city: city.trim() || "Delhi",
      origin: origin.trim() || undefined,
      destination: destination.trim() || undefined,
      useSavedHousehold: true,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="ua-card p-6 sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-2xl font-bold sm:text-[28px]">
            Where are you heading today, and who is traveling?
          </h2>
          <p className="mt-1.5 text-base" style={{ color: "var(--ua-ink-muted)" }}>
            Write your plan in plain words—we compare{" "}
            <span className="ua-highlight">dust inhaled</span> and{" "}
            <span className="ua-highlight">tailpipe emissions</span> across 3 options.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setPrompt(DEMO_PROMPT)}
          className="ua-btn-secondary inline-flex min-h-[44px] items-center gap-2 rounded-xl px-3.5 text-sm font-medium"
        >
          <RotateCcw size={16} />
          <span>Load 30s Demo</span>
        </button>
      </div>

      <div className="mt-5">
        <label htmlFor="commute-prompt" className="mb-1.5 block text-sm font-semibold">
          Describe your trip
        </label>
        <textarea
          id="commute-prompt"
          rows={3}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Example: School drop 8:15 AM (5 km), then office 9:30 AM. Metro is 700m away."
          className="w-full rounded-xl border p-3.5 text-base leading-relaxed"
          style={{
            borderColor: "var(--ua-border-strong)",
            backgroundColor: "var(--ua-surface-raised)",
            color: "var(--ua-ink)",
          }}
        />
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto_1fr_160px] sm:items-end">
        <div>
          <label htmlFor="origin-input" className="mb-1 block text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
            Start place (optional)
          </label>
          <input
            id="origin-input"
            type="text"
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
            placeholder="e.g. Indirapuram"
            className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
            style={{
              borderColor: "var(--ua-border)",
              backgroundColor: "var(--ua-surface-raised)",
              color: "var(--ua-ink)",
            }}
          />
        </div>

        <button
          type="button"
          onClick={handleSwapPlaces}
          aria-label="Swap start and destination"
          className="ua-btn-secondary flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl px-3 text-sm font-medium"
        >
          <ArrowUpDown size={16} />
          <span className="sm:hidden">Swap Start & End</span>
        </button>

        <div>
          <label htmlFor="dest-input" className="mb-1 block text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
            Destination (optional)
          </label>
          <input
            id="dest-input"
            type="text"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            placeholder="e.g. Connaught Place"
            className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
            style={{
              borderColor: "var(--ua-border)",
              backgroundColor: "var(--ua-surface-raised)",
              color: "var(--ua-ink)",
            }}
          />
        </div>

        <div>
          <label htmlFor="city-input" className="mb-1 block text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
            City
          </label>
          <input
            id="city-input"
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
            style={{
              borderColor: "var(--ua-border)",
              backgroundColor: "var(--ua-surface-raised)",
              color: "var(--ua-ink)",
            }}
          />
        </div>
      </div>

      <div className="mt-6">
        <h3 className="font-display text-lg font-semibold">Who is traveling and what do you have?</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <ConversationalCheckbox
            id="chk-grandma"
            label="Elderly member (Asthma or knee pain)"
            description="Protects sensitive lungs and avoids tiring walks."
            checkedReply="Got it — we'll keep walks under 250 m and avoid open-air traffic."
            checked={hasGrandma}
            onCheckedChange={setHasGrandma}
          />
          <ConversationalCheckbox
            id="chk-child"
            label="Child on school run"
            description="Calculates their breathing rate separately."
            checkedReply="Tracked separately so you see your child's exact dust dose."
            checked={hasChild}
            onCheckedChange={setHasChild}
          />
          <ConversationalCheckbox
            id="chk-car"
            label="I have access to a car with AC"
            description="Lets us compare AC fresh-air vs. recirculate mode."
            checkedReply="Great — we'll test switching AC to Recirculate to block street dust."
            checked={hasCar}
            onCheckedChange={setHasCar}
          />
          <ConversationalCheckbox
            id="chk-n95"
            label="We have N95 masks handy"
            description="Useful for short walks to a metro stop or open rides."
            checkedReply="Noted — we'll factor in ~85% filtration for outdoor legs."
            checked={hasN95}
            onCheckedChange={setHasN95}
          />
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 pt-2">
        <button
          type="button"
          disabled={savingFamily}
          onClick={() => onSaveFamily(buildProfile())}
          className="ua-btn-secondary inline-flex min-h-[48px] items-center gap-2 rounded-xl px-4 text-sm font-semibold disabled:opacity-50"
        >
          <Save size={17} />
          <span>{savingFamily ? "Saving family..." : "Save Family Preferences"}</span>
        </button>

        <button
          type="submit"
          disabled={loading}
          className="ua-btn-primary inline-flex min-h-[50px] items-center gap-2 rounded-xl px-6 text-base font-semibold disabled:opacity-50"
        >
          <span>{loading ? "Checking air & routes..." : "Find Cleanest Routes"}</span>
          <ArrowRight size={18} />
        </button>
      </div>
    </form>
  );
}
