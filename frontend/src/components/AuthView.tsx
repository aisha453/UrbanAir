import { useState, type FormEvent } from "react";
import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
} from "firebase/auth";
import { LogIn, Moon, Sun, UserPlus } from "lucide-react";
import { auth, googleProvider, isFirebaseConfigured } from "../lib/firebase";

interface Props {
  theme: "light" | "dark";
  onToggleTheme: () => void;
}

export function AuthView({ theme, onToggleTheme }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isSignUp, setIsSignUp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const themeToggle = (
    <button
      type="button"
      onClick={onToggleTheme}
      className="ua-btn-secondary inline-flex min-h-[44px] items-center gap-2 rounded-xl px-3.5 text-sm font-medium"
    >
      {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
      <span>{theme === "light" ? "Obsidian Dark" : "Porcelain Light"}</span>
    </button>
  );

  if (!isFirebaseConfigured || !auth) {
    return (
      <div className="mx-auto max-w-lg px-4 py-12">
        <div className="mb-6 flex justify-end">{themeToggle}</div>
        <div className="ua-card p-6">
          <h1 className="font-display text-2xl font-bold">UrbanAir — CommuteDose</h1>
          <p className="mt-2 text-base" style={{ color: "var(--ua-ink-muted)" }}>
            Sign-in is waiting on Firebase configuration in{" "}
            <code className="font-data rounded px-1.5 py-0.5 text-sm" style={{ backgroundColor: "var(--ua-surface-muted)" }}>
              frontend/.env
            </code>
            :
          </p>
          <pre
            className="font-data mt-4 overflow-x-auto rounded-xl p-4 text-sm"
            style={{ backgroundColor: "var(--ua-surface-muted)", color: "var(--ua-ink)" }}
          >
{`VITE_API_BASE_URL=http://localhost:8000
VITE_FIREBASE_API_KEY=...
VITE_FIREBASE_AUTH_DOMAIN=...
VITE_FIREBASE_PROJECT_ID=...
VITE_FIREBASE_APP_ID=...`}
          </pre>
        </div>
      </div>
    );
  }

  const handleEmailSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!auth) return;
    setError(null);
    setBusy(true);
    try {
      if (isSignUp) {
        await createUserWithEmailAndPassword(auth, email, password);
      } else {
        await signInWithEmailAndPassword(auth, email, password);
      }
    } catch {
      setError("We could not sign you in with that email and password. Please double-check and try again.");
    } finally {
      setBusy(false);
    }
  };

  const handleGoogle = async () => {
    if (!auth) return;
    setError(null);
    setBusy(true);
    try {
      await signInWithPopup(auth, googleProvider);
    } catch {
      setError("Google sign-in did not complete. Please allow popups and try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="mb-6 flex justify-end">{themeToggle}</div>
      <div className="ua-card p-7">
        <h1 className="font-display text-3xl font-bold">CommuteDose</h1>
        <p className="mt-2 text-base" style={{ color: "var(--ua-ink-muted)" }}>
          Compare daily travel options by{" "}
          <span className="ua-highlight">actual dust inhaled</span> and emissions saved.
        </p>

        <button
          type="button"
          disabled={busy}
          onClick={handleGoogle}
          className="ua-btn-primary mt-6 flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl px-4 text-base font-semibold disabled:opacity-50"
        >
          <LogIn size={18} />
          <span>Continue with Google</span>
        </button>

        <div className="my-6 flex items-center gap-3 text-sm" style={{ color: "var(--ua-ink-soft)" }}>
          <div className="h-px flex-1" style={{ backgroundColor: "var(--ua-border)" }} />
          <span>or sign in with email</span>
          <div className="h-px flex-1" style={{ backgroundColor: "var(--ua-border)" }} />
        </div>

        <form onSubmit={handleEmailSubmit} className="space-y-4">
          <div>
            <label htmlFor="auth-email" className="mb-1.5 block text-sm font-medium">
              Email address
            </label>
            <input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
              style={{
                borderColor: "var(--ua-border-strong)",
                backgroundColor: "var(--ua-surface-raised)",
                color: "var(--ua-ink)",
              }}
            />
          </div>
          <div>
            <label htmlFor="auth-password" className="mb-1.5 block text-sm font-medium">
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              className="min-h-[48px] w-full rounded-xl border px-3.5 text-base"
              style={{
                borderColor: "var(--ua-border-strong)",
                backgroundColor: "var(--ua-surface-raised)",
                color: "var(--ua-ink)",
              }}
            />
          </div>
          {error && (
            <p
              role="alert"
              className="rounded-xl border px-3.5 py-2.5 text-sm font-medium"
              style={{
                borderColor: "var(--ua-border-strong)",
                backgroundColor: "var(--ua-surface-muted)",
                color: "var(--ua-ink)",
              }}
            >
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="ua-btn-secondary flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl px-4 text-base font-semibold disabled:opacity-50"
          >
            {isSignUp ? <UserPlus size={18} /> : <LogIn size={18} />}
            <span>{isSignUp ? "Create Account" : "Sign In"}</span>
          </button>
        </form>

        <button
          type="button"
          onClick={() => setIsSignUp((v) => !v)}
          className="mt-5 flex min-h-[44px] w-full items-center justify-center text-sm font-medium underline underline-offset-4"
          style={{ color: "var(--ua-ink-muted)" }}
        >
          {isSignUp ? "Already have an account? Sign in instead" : "New here? Create an account"}
        </button>
      </div>
    </div>
  );
}
