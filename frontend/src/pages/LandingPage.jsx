import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, Cpu, KeyRound, Shield, Terminal, Wallet } from "lucide-react";
import { Logo } from "../components/Logo";
import { useAuth } from "../hooks/useAuth";

export function LandingPage() {
  const { isDemoMode, demoLogin } = useAuth();
  const navigate = useNavigate();
  const [busyRole, setBusyRole] = useState("");
  const [error, setError] = useState("");

  const handleDemoEnter = async (role) => {
    setBusyRole(role);
    setError("");
    try {
      await demoLogin(role);
      navigate(role === "admin" ? "/admin" : "/participant");
    } catch (err) {
      setError(err.message || "Unable to start demo session.");
    } finally {
      setBusyRole("");
    }
  };

  return (
    <div className="min-h-screen bg-white text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="border-b border-slate-200 dark:border-slate-800">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <Logo className="h-8 w-8" />
            <span className="text-base font-semibold tracking-tight">QuotaForge</span>
          </div>
          <nav className="flex items-center gap-4 text-sm">
            <a href="#architecture" className="text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white">
              Architecture
            </a>
            <a href="#integration" className="text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white">
              API Example
            </a>
            <Link
              to="/login"
              className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-900"
            >
              Sign in
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300">
            Open-Source LLM Gateway &amp; Credit Ledger
          </div>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl">
            Give every participant AI access. Keep every request accountable.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-600 dark:text-slate-300 sm:text-lg">
            Distribute scoped API keys for hackathons, bootcamps, and internal workshops without
            exposing master provider credentials. Reserve budgets atomically before each model call
            and reconcile actual token costs in micro-dollars.
          </p>

          {error && (
            <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div className="mt-8 flex flex-wrap gap-3">
            {isDemoMode ? (
              <>
                <button
                  onClick={() => handleDemoEnter("admin")}
                  disabled={Boolean(busyRole)}
                  className="inline-flex items-center gap-2 rounded-md bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-60"
                >
                  {busyRole === "admin" ? "Starting..." : "Explore Admin Demo"}
                  <ArrowRight className="h-4 w-4" />
                </button>
                <button
                  onClick={() => handleDemoEnter("participant")}
                  disabled={Boolean(busyRole)}
                  className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"
                >
                  {busyRole === "participant" ? "Starting..." : "Explore Participant Demo"}
                </button>
              </>
            ) : (
              <Link
                to="/login"
                className="inline-flex items-center gap-2 rounded-md bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700"
              >
                Sign in to Console
                <ArrowRight className="h-4 w-4" />
              </Link>
            )}
            <a
              href="http://localhost:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-900"
            >
              API Docs (/docs)
            </a>
          </div>
        </div>

        <section className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              icon: KeyRound,
              title: "Scoped API Keys",
              desc: "HMAC-hashed participant keys with per-key model allowlists, rotation, expiry, and instant revocation.",
            },
            {
              icon: Wallet,
              title: "Atomic Reservations",
              desc: "Pre-flight integer micro-dollar reservations across organization, program, and participant ledgers.",
            },
            {
              icon: Shield,
              title: "Rate & Budget Guardrails",
              desc: "Shared RPM, TPM, and concurrency enforcement plus automatic program schedule expiration.",
            },
            {
              icon: Cpu,
              title: "Demo & Live Modes",
              desc: "Evaluate locally with deterministic simulated responses or connect official Gemini credentials via env.",
            },
          ].map((f) => {
            const Icon = f.icon;
            return (
              <div
                key={f.title}
                className="rounded-lg border border-slate-200 bg-slate-50/50 p-5 dark:border-slate-800 dark:bg-slate-900/60"
              >
                <Icon className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                <h2 className="mt-3 text-sm font-semibold">{f.title}</h2>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  {f.desc}
                </p>
              </div>
            );
          })}
        </section>

        <section id="architecture" className="mt-16 grid gap-8 lg:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold">How Request Accounting Works</h2>
            <ol className="mt-4 space-y-2.5 text-sm text-slate-600 dark:text-slate-300">
              {[
                "Authenticate Bearer key and verify participant, key, and program schedule.",
                "Enforce program/key model allowlist, max_tokens, and shared RPM/TPM limits.",
                "Reserve conservative upper-bound cost atomically across org, program, and participant accounts.",
                "Close DB transaction, call DemoProvider or GeminiProvider with explicit timeout.",
                "Settle actual token cost using versioned pricing and release unused reservation.",
              ].map((step, i) => (
                <li key={i} className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          </div>

          <div
            id="integration"
            className="rounded-lg border border-slate-200 bg-navy-900 p-6 text-slate-100 dark:border-slate-800"
          >
            <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-emerald-400">
              <Terminal className="h-4 w-4" />
              OpenAI-Compatible Gateway Endpoint
            </div>
            <pre className="mt-3 overflow-x-auto text-xs leading-relaxed text-slate-200">
{`curl -X POST http://localhost:8000/v1/chat/completions \\
  -H "Authorization: Bearer $QUOTAFORGE_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "demo-chat",
    "messages": [
      {"role": "user", "content": "Explain retrieval augmented generation."}
    ],
    "max_tokens": 200,
    "temperature": 0.7
  }'`}
            </pre>
          </div>
        </section>
      </main>
    </div>
  );
}
