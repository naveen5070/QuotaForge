import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Calculator,
  CheckCircle2,
  Cpu,
  Github,
  KeyRound,
  Shield,
  Terminal,
  Users,
  Wallet,
} from "lucide-react";
import { Logo } from "../components/Logo";
import { useAuth } from "../hooks/useAuth";

const FAQS = [
  {
    q: "Does QuotaForge include free AI provider credits?",
    a: "No. QuotaForge is open-source gateway and credit-management software. Organizations connect their own AI provider credentials (such as Google Gemini) for live traffic, or use the built-in deterministic simulated provider for local evaluation.",
  },
  {
    q: "Are organizations isolated from one another?",
    a: "Yes. Every registered organization has isolated programs, participants, API keys, budgets, request logs, encrypted provider credentials, and analytics enforced on the server.",
  },
  {
    q: "How do participants join an organization?",
    a: "Administrators issue single-use, time-limited participant invitations or bulk CSV imports. Participants accept their invitation, set a password, and generate scoped qf_live_ API keys.",
  },
  {
    q: "How are overspends prevented under concurrent load?",
    a: "Before calling a provider, QuotaForge atomically reserves a conservative upper-bound cost in micro-dollars across organization, program, and participant ledgers, then reconciles actual usage afterward.",
  },
];

export function LandingPage() {
  const { isDemoMode, allowSelfRegistration, demoLogin } = useAuth();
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
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-2 px-3 sm:px-6">
          <div className="flex min-w-0 items-center gap-2">
            <Logo className="h-7 w-7 shrink-0 sm:h-8 sm:w-8" />
            <div className="min-w-0">
              <span className="text-sm font-semibold tracking-tight sm:text-base">QuotaForge</span>
              <span className="hidden lg:inline-block ml-2 text-xs text-slate-500 dark:text-slate-400">
                Distribute AI access. Control spending. Understand usage.
              </span>
            </div>
          </div>
          <nav className="flex shrink-0 items-center gap-2 text-xs sm:gap-3 sm:text-sm">
            <a
              href="#how-it-works"
              className="hidden md:inline text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              How it works
            </a>
            <a
              href="#integration"
              className="hidden md:inline text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              API Example
            </a>
            <a
              href="#faq"
              className="hidden sm:inline text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              FAQ
            </a>
            <a
              href="https://github.com/naveen5070/QuotaForge"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              <Github className="h-4 w-4" />
              <span className="hidden sm:inline">GitHub</span>
            </a>
            <Link
              to="/login"
              className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-900"
            >
              Sign in
            </Link>
            {allowSelfRegistration && (
              <Link
                to="/register"
                className="rounded-md bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
              >
                Get Started Free
              </Link>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300">
            Open-Source LLM API Gateway &amp; Credit Management Platform
          </div>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl">
            Give every participant AI access. Keep every request accountable.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-600 dark:text-slate-300 sm:text-lg">
            Distribute scoped API keys for hackathons, bootcamps, and internal AI teams without
            exposing master provider credentials. Organizations connect their own AI provider
            credentials—or evaluate locally in deterministic simulated mode—while QuotaForge
            enforces participant budgets and tracks usage in micro-dollars.
          </p>

          {error && (
            <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div className="mt-8 flex flex-wrap gap-3">
            {allowSelfRegistration && (
              <Link
                to="/register"
                className="inline-flex items-center gap-2 rounded-md bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700"
              >
                Get Started Free
                <ArrowRight className="h-4 w-4" />
              </Link>
            )}
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              Sign In
            </Link>
            {isDemoMode && (
              <>
                <button
                  onClick={() => handleDemoEnter("admin")}
                  disabled={Boolean(busyRole)}
                  className="inline-flex items-center gap-2 rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-60 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                >
                  {busyRole === "admin" ? "Starting..." : "Explore Admin Demo"}
                </button>
                <button
                  onClick={() => handleDemoEnter("participant")}
                  disabled={Boolean(busyRole)}
                  className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"
                >
                  {busyRole === "participant" ? "Starting..." : "Explore Participant Demo"}
                </button>
              </>
            )}
            <a
              href="http://localhost:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-900"
            >
              Documentation (/docs)
            </a>
          </div>
        </div>

        <section id="how-it-works" className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: Users,
              title: "Organization Onboarding",
              desc: "Register an isolated organization workspace, verify your email, and choose simulated or live Gemini mode.",
            },
            {
              icon: KeyRound,
              title: "Participant Credit Distribution",
              desc: "Invite participants individually or via CSV, assign program budgets, and issue scoped qf_live_ API keys.",
            },
            {
              icon: Wallet,
              title: "Spending Controls & Daily Caps",
              desc: "Atomic micro-dollar reservations across organization, program, daily, and participant ledgers.",
            },
            {
              icon: Shield,
              title: "Rate & Schedule Guardrails",
              desc: "Shared RPM, TPM, and concurrency enforcement plus automatic program expiration at request time.",
            },
            {
              icon: Calculator,
              title: "Budget Simulator",
              desc: "Model participant counts, expected token volume, and daily burn before launching a hackathon.",
            },
            {
              icon: Cpu,
              title: "Usage Monitoring & Audit",
              desc: "Real-time token breakdowns, request tracing, unresolved accounting review, and CSV exports.",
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
          <div className="min-w-0 rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold">How Request Accounting Works</h2>
            <ol className="mt-4 space-y-2.5 text-sm text-slate-600 dark:text-slate-300">
              {[
                "Authenticate Bearer key and verify participant, key, and program schedule.",
                "Enforce program/key model allowlist, max_tokens, and shared RPM/TPM limits.",
                "Reserve conservative upper-bound cost atomically across org, program, daily, and participant accounts.",
                "Close DB transaction, call DemoProvider or encrypted org GeminiProvider with explicit timeout.",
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
            className="min-w-0 rounded-lg border border-slate-200 bg-navy-900 p-6 text-slate-100 dark:border-slate-800"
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

        <section id="faq" className="mt-16">
          <h2 className="text-xl font-semibold">Frequently Asked Questions</h2>
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {FAQS.map((item) => (
              <div
                key={item.q}
                className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <h3 className="text-sm font-semibold">{item.q}</h3>
                <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  {item.a}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 py-8 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 sm:px-6">
          <span>QuotaForge — Open-source LLM Gateway &amp; Credit Management</span>
          <a
            href="https://github.com/naveen5070/QuotaForge"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 font-medium text-slate-700 hover:text-emerald-600 dark:text-slate-300"
          >
            <Github className="h-3.5 w-3.5" />
            github.com/naveen5070/QuotaForge
          </a>
        </div>
      </footer>
    </div>
  );
}
