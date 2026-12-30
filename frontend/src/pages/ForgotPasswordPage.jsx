import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Inbox, KeyRound } from "lucide-react";
import { Logo } from "../components/Logo";
import { apiFetch } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function ForgotPasswordPage() {
  const { devInboxEnabled } = useAuth();
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await apiFetch("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(data.message);
      setSubmitted(true);
    } catch (err) {
      setError(err.message || "Unable to process password recovery request.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <Link to="/" className="flex items-center gap-2.5">
          <Logo className="h-7 w-7" />
          <span className="text-base font-semibold">QuotaForge</span>
        </Link>

        <div className="mt-5 flex items-center gap-2">
          <KeyRound className="h-5 w-5 text-emerald-600" />
          <h1 className="text-xl font-semibold">Reset your password</h1>
        </div>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Enter your email address and we will send a single-use password reset link.
        </p>

        {error && (
          <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </div>
        )}

        {submitted ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-md border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
              {message}
            </div>
            {devInboxEnabled && (
              <Link
                to={`/dev-inbox?email=${encodeURIComponent(email)}`}
                className="inline-flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <Inbox className="h-4 w-4" />
                Open local test inbox
              </Link>
            )}
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Email address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@organization.org"
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {loading ? "Sending reset link..." : "Send reset link"}
            </button>
          </form>
        )}

        <div className="mt-5 flex items-center justify-between text-xs text-slate-500">
          <Link to="/login" className="text-emerald-600 hover:underline">
            Back to sign in
          </Link>
          <Link to="/reset-password" className="hover:underline">
            Have a reset token?
          </Link>
        </div>
      </div>
    </div>
  );
}
