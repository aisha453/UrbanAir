import { useEffect, useState } from "react";
import { onAuthStateChanged, signOut, type User } from "firebase/auth";
import { BarChart3, Compass, LogOut, MapPin, Moon, Sun } from "lucide-react";
import { AuthView } from "./components/AuthView";
import { BudgetSummary } from "./components/BudgetSummary";
import { CommutePrompt } from "./components/CommutePrompt";
import { InversionStrip } from "./components/InversionStrip";
import { RouteOptimizerView } from "./components/RouteOptimizerView";
import { RoutineCards } from "./components/RoutineCards";
import { api } from "./lib/api";
import { auth } from "./lib/firebase";
import type {
  ChoreographResponse,
  HouseholdProfile,
  RoutineCard,
  TripSummaryResponse,
} from "./types/api";

export function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("urbanair-theme");
    return saved === "dark" ? "dark" : "light";
  });

  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(!auth);
  const [tab, setTab] = useState<"map" | "choreograph" | "budget">("map");

  const [household, setHousehold] = useState<HouseholdProfile | null>(null);
  const [result, setResult] = useState<ChoreographResponse | null>(null);
  const [summary, setSummary] = useState<TripSummaryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [savingFamily, setSavingFamily] = useState(false);
  const [committingId, setCommittingId] = useState<string | null>(null);
  const [committedId, setCommittedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("urbanair-theme", theme);
  }, [theme]);

  useEffect(() => {
    if (!auth) return;
    return onAuthStateChanged(auth, (u) => {
      setUser(u);
      setAuthReady(true);
    });
  }, []);

  useEffect(() => {
    if (!user) return;
    api.getHousehold().then(setHousehold).catch(() => {});
    api.getTripSummary().then(setSummary).catch(() => {});
  }, [user]);

  const toggleTheme = () => setTheme((t) => (t === "light" ? "dark" : "light"));

  if (!authReady) {
    return (
      <div className="p-10 text-center text-base" style={{ color: "var(--ua-ink-muted)" }}>
        Loading UrbanAir...
      </div>
    );
  }

  if (!user) {
    return <AuthView theme={theme} onToggleTheme={toggleTheme} />;
  }

  const handleChoreograph = async (payload: {
    prompt: string;
    city: string;
    origin?: string;
    destination?: string;
    useSavedHousehold: boolean;
  }) => {
    setError(null);
    setNotice(null);
    setLoading(true);
    setCommittedId(null);
    try {
      const resp = await api.choreograph({
        prompt: payload.prompt,
        city: payload.city,
        origin: payload.origin,
        destination: payload.destination,
        use_saved_household: payload.useSavedHousehold,
      });
      setResult(resp);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "We couldn't check routes right now. Please try again in a moment."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSaveFamily = async (profile: HouseholdProfile) => {
    setError(null);
    setNotice(null);
    setSavingFamily(true);
    try {
      const saved = await api.saveHousehold(profile);
      setHousehold(saved);
      setNotice("Family preferences saved for future commutes.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save family preferences.");
    } finally {
      setSavingFamily(false);
    }
  };

  const handleCommit = async (card: RoutineCard, baselineDose: number) => {
    setError(null);
    setCommittingId(card.id);
    try {
      await api.commitTrip({
        routine_id: card.id,
        title: card.title,
        baseline_dose_ug: baselineDose,
        chosen_dose_ug: card.total_dose_ug,
        co2_avoided_g: card.co2_avoided_g,
        pm25_avoided_g: card.pm25_avoided_g,
      });
      setCommittedId(card.id);
      const updated = await api.getTripSummary();
      setSummary(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save this routine.");
    } finally {
      setCommittingId(null);
    }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <header
        className="flex flex-wrap items-center justify-between gap-4 border-b pb-4"
        style={{ borderColor: "var(--ua-border)" }}
      >
        <div>
          <h1 className="font-display text-2xl font-bold">UrbanAir · CommuteDose</h1>
          <p className="text-sm" style={{ color: "var(--ua-ink-muted)" }}>
            Signed in as {user.email}
          </p>
        </div>

        <nav className="flex flex-wrap items-center gap-2" aria-label="Main navigation">
          <button
            type="button"
            aria-current={tab === "map" ? "page" : undefined}
            onClick={() => setTab("map")}
            className={`inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 text-sm font-semibold ${
              tab === "map" ? "ua-btn-primary" : "ua-btn-secondary"
            }`}
          >
            <MapPin size={17} aria-hidden="true" />
            <span>Map Route</span>
          </button>

          <button
            type="button"
            aria-current={tab === "choreograph" ? "page" : undefined}
            onClick={() => setTab("choreograph")}
            className={`inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 text-sm font-semibold ${
              tab === "choreograph" ? "ua-btn-primary" : "ua-btn-secondary"
            }`}
          >
            <Compass size={17} aria-hidden="true" />
            <span>Family Day Plan</span>
          </button>

          <button
            type="button"
            aria-current={tab === "budget" ? "page" : undefined}
            onClick={() => {
              setTab("budget");
              api.getTripSummary().then(setSummary).catch(() => {});
            }}
            className={`inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 text-sm font-semibold ${
              tab === "budget" ? "ua-btn-primary" : "ua-btn-secondary"
            }`}
          >
            <BarChart3 size={17} aria-hidden="true" />
            <span>My Savings</span>
          </button>

          <button
            type="button"
            aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
            onClick={toggleTheme}
            className="ua-btn-secondary inline-flex min-h-[46px] items-center gap-2 rounded-xl px-3.5 text-sm font-medium"
          >
            {theme === "light" ? <Moon size={17} aria-hidden="true" /> : <Sun size={17} aria-hidden="true" />}
            <span>{theme === "light" ? "Dark" : "Light"}</span>
          </button>

          <button
            type="button"
            onClick={() => auth && signOut(auth)}
            className="ua-btn-secondary inline-flex min-h-[46px] items-center gap-2 rounded-xl px-3.5 text-sm font-medium"
          >
            <LogOut size={17} aria-hidden="true" />
            <span>Sign Out</span>
          </button>
        </nav>
      </header>

      {error && (
        <div
          role="alert"
          className="ua-card mt-5 px-4 py-3 text-base font-medium"
          style={{ borderColor: "var(--ua-border-strong)" }}
        >
          {error}
        </div>
      )}

      {notice && !error && (
        <div
          role="status"
          className="ua-card mt-5 px-4 py-3 text-base font-medium"
          style={{ backgroundColor: "var(--ua-surface-raised)" }}
        >
          {notice}
        </div>
      )}

      <main className="mt-6 space-y-6">
        {tab === "map" ? (
          <RouteOptimizerView
            theme={theme}
            household={household}
            onCommitted={() => {
              api.getTripSummary().then(setSummary).catch(() => {});
            }}
          />
        ) : tab === "choreograph" ? (
          <>
            <CommutePrompt
              household={household}
              loading={loading}
              savingFamily={savingFamily}
              onSubmit={handleChoreograph}
              onSaveFamily={handleSaveFamily}
            />

            {loading && (
              <div className="space-y-4" aria-live="polite">
                <p className="text-base font-medium" style={{ color: "var(--ua-ink-muted)" }}>
                  Checking morning air trap and metro options…
                </p>
                <div className="grid gap-5 md:grid-cols-3">
                  {[0, 1, 2].map((i) => (
                    <div
                      key={i}
                      className="ua-card h-64 animate-pulse p-5"
                      style={{ backgroundColor: "var(--ua-surface-muted)" }}
                    />
                  ))}
                </div>
              </div>
            )}

            {!loading && result && (
              <>
                <div className="ua-card p-5">
                  <div
                    className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm font-medium"
                    style={{ color: "var(--ua-ink-muted)" }}
                  >
                    <span>Air forecast for {result.city}</span>
                    <span>Assistant: {result.llm_provider_used}</span>
                  </div>
                  <p className="text-base leading-relaxed">{result.explanation}</p>
                </div>

                <RoutineCards
                  cards={result.cards}
                  committingId={committingId}
                  committedId={committedId}
                  onCommit={handleCommit}
                />

                <InversionStrip
                  curve={result.hourly_curve}
                  departureHour={result.parsed_constraints.departure_hour}
                />
              </>
            )}
          </>
        ) : (
          <BudgetSummary
            summary={summary}
            loading={loading}
            onRefresh={() => api.getTripSummary().then(setSummary).catch(() => {})}
            onGoPlan={() => setTab("map")}
          />
        )}
      </main>
    </div>
  );
}

export default App;
