import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, KeyRound, Loader2, LockKeyhole, ShieldCheck, Sparkles, Zap } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { spring } from "@/lib/motion";
import type { RiskLevel } from "@/types";
import { FraudGauge } from "./FraudGauge";
import { Logo } from "./Logo";

// Illustrative examples only: they show what the gauge looks like, not live data.
const DEMO: { v: number; level: RiskLevel; label: string }[] = [
  { v: 6, level: "LOW", label: "₹450 · Food & Groceries · 1:20 PM" },
  { v: 41, level: "MEDIUM", label: "₹8,999 · Electronics · 9:05 PM" },
  { v: 93, level: "CRITICAL", label: "9 rapid attempts in 40s · Card Testing" },
];

const GUEST_CREDENTIALS = {
  id: "qwerty@example.com",
  password: "12345678",
} as const;

/** Precision Fintech Auth Screen with Login, Registration, and 1-Click Guest Demo Mode */
export function AuthScreen() {
  const { login, loginAsGuest, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demo, setDemo] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setDemo((d) => (d + 1) % DEMO.length), 3200);
    return () => clearInterval(id);
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "register") {
        if (password.length < 8) throw new ApiError(422, "Password must be at least 8 characters.");
        await register(username.trim(), email.trim(), password);
      }
      await login(username.trim(), password);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.status === 401
            ? "Incorrect username or password."
            : err.status === 429
            ? "Too many failed attempts. Try again in a few minutes."
            : err.status === 409
            ? "That username or email is already registered."
            : err.status === 503
            ? "Service temporarily unavailable. Please try again shortly."
            : err.detail
          : "An unexpected error occurred."
      );
    } finally {
      setBusy(false);
    }
  };

  const d = DEMO[demo]!;

  return (
    <div className="relative grid min-h-screen bg-void lg:grid-cols-[1.1fr_1fr]">
      {/* Left Column: Institutional Value & Live Model Demo */}
      <section className="relative hidden flex-col justify-between border-r border-border bg-card p-12 lg:flex">
        <div>
          <Logo />
          <div className="mt-2.5 inline-flex items-center gap-1.5 rounded-full border border-emerald/25 bg-emerald/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald" />
            Institutional Financial Telemetry
          </div>
        </div>

        <div className="my-auto py-8">
          <h1 className="max-w-md text-3xl font-extrabold leading-tight tracking-tight text-ink-1">
            Real-time fraud defense & financial intelligence.
          </h1>
          <p className="mt-3 max-w-md text-xs leading-relaxed text-ink-3">
            Bank-synced transactions are scored by a calibrated LightGBM model with TreeSHAP explanations, and
            flagged ones are pushed to your dashboard live. Bank data arrives through the RBI Account Aggregator framework.
          </p>

          <div className="glass mt-8 inline-flex max-w-sm flex-col items-center gap-3 bg-surface p-6">
            <AnimatePresence mode="wait">
              <motion.div
                key={demo}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                className="flex flex-col items-center gap-2"
              >
                <FraudGauge value={d.v} level={d.level} size={190} />
                <p className="num text-xs font-semibold text-ink-2">{d.label}</p>
              </motion.div>
            </AnimatePresence>
            <p className="text-[10px] uppercase tracking-wider text-ink-4">Illustrative model telemetry</p>
          </div>
        </div>

        <ul className="flex flex-wrap gap-5 border-t border-border pt-4 text-[11px] text-ink-3">
          <li className="flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald" />
            <span>Rotating refresh tokens</span>
          </li>
          <li className="flex items-center gap-1.5">
            <LockKeyhole className="h-3.5 w-3.5 text-emerald" />
            <span>AES-256-GCM bank consent</span>
          </li>
          <li className="flex items-center gap-1.5">
            <Zap className="h-3.5 w-3.5 text-emerald" />
            <span>Read-only SQL Guard AI</span>
          </li>
        </ul>
      </section>

      {/* Right Column: Authentication Card */}
      <section className="flex items-center justify-center p-6 sm:p-12">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={spring}
          className="glass-elevated w-full max-w-[400px] p-6 sm:p-7"
        >
          <div className="mb-6 lg:hidden">
            <Logo />
          </div>

          {/* Segmented Mode Selector with layoutId */}
          <div role="tablist" className="mb-6 grid grid-cols-2 rounded-full border border-border bg-surface p-1">
            {(["login", "register"] as const).map((m) => {
              const active = mode === m;
              return (
                <button
                  key={m}
                  role="tab"
                  aria-selected={active}
                  onClick={() => {
                    setMode(m);
                    setError(null);
                  }}
                  className={clsx(
                    "relative rounded-full py-1.5 text-xs font-semibold transition-colors duration-150",
                    active ? "text-white dark:text-void" : "text-ink-3 hover:text-ink-1"
                  )}
                >
                  {active && (
                    <motion.span
                      layoutId="auth-mode-indicator"
                      transition={spring}
                      className="absolute inset-0 rounded-full bg-forest dark:bg-ink-1"
                    />
                  )}
                  <span className="relative z-10">{m === "login" ? "Sign In" : "Create Account"}</span>
                </button>
              );
            })}
          </div>

          <form onSubmit={(e) => void submit(e)} className="space-y-3.5" noValidate>
            <div>
              <label htmlFor="u" className="label block mb-1.5">
                {mode === "login" ? "Username or Email" : "Username"}
              </label>
              <input
                id="u"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="field"
                placeholder="Enter username"
                required
              />
            </div>

            <AnimatePresence initial={false}>
              {mode === "register" && (
                <motion.div
                  key="email"
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden"
                >
                  <label htmlFor="e" className="label block mb-1.5">
                    Email Address
                  </label>
                  <input
                    id="e"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="field"
                    placeholder="name@example.com"
                    required
                  />
                </motion.div>
              )}
            </AnimatePresence>

            <div>
              <label htmlFor="p" className="label block mb-1.5">
                Password
              </label>
              <input
                id="p"
                type="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="field"
                placeholder="••••••••"
                required
              />
              {mode === "register" && <p className="mt-1 text-[11px] text-ink-4">Minimum 8 characters.</p>}
            </div>

            <AnimatePresence>
              {error && (
                <motion.p
                  role="alert"
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger"
                >
                  {error}
                </motion.p>
              )}
            </AnimatePresence>

            <button
              type="submit"
              disabled={busy || !username || !password}
              className="btn-forest mt-2 w-full py-2.5"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <LockKeyhole className="h-4 w-4" />}
              <span>{mode === "login" ? "Sign In" : "Create Account"}</span>
            </button>
          </form>

          {/* Divider */}
          <div className="my-5 flex items-center gap-3">
            <span className="h-px flex-1 bg-border" />
            <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-4">Or explore instantly</span>
            <span className="h-px flex-1 bg-border" />
          </div>

          {/* 1-Click Login as Guest (Demo Data) + Guest Access Guide */}
          <div className="rounded-xl border border-border bg-surface p-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-ink-1">
                <Sparkles className="h-3.5 w-3.5 text-emerald" />
                <span>Guest Access Guide</span>
              </div>
              <span className="rounded-full bg-mint-soft px-2 py-0.5 text-[10px] font-semibold text-forest">
                Demo
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-ink-3">
              Explore instantly with preloaded demo data, or sign in with the guest credentials below:
            </p>
            <button
              type="button"
              onClick={loginAsGuest}
              className="btn-primary mt-2.5 w-full py-2.5 text-xs"
            >
              <KeyRound className="h-3.5 w-3.5" />
              <span>Login as Guest (Demo Data)</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <dl className="mt-2.5 space-y-1 rounded-lg border border-border bg-card px-2.5 py-2 text-[11px]">
              <div className="flex items-center justify-between gap-3">
                <dt className="text-ink-4">Guest ID</dt>
                <dd className="num select-all font-medium text-ink-1">{GUEST_CREDENTIALS.id}</dd>
              </div>
              <div className="flex items-center justify-between gap-3 border-t border-border/60 pt-1">
                <dt className="text-ink-4">Password</dt>
                <dd className="num select-all font-medium text-ink-1">{GUEST_CREDENTIALS.password}</dd>
              </div>
            </dl>
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setUsername(GUEST_CREDENTIALS.id);
                setPassword(GUEST_CREDENTIALS.password);
                setError(null);
              }}
              className="btn-secondary mt-2 w-full py-1.5 text-[11px]"
            >
              Fill Guest Credentials
            </button>
          </div>
        </motion.div>
      </section>
    </div>
  );
}
