import React, { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, MailCheck, XCircle } from "lucide-react";
import { Logo } from "../components/Logo";
import { apiFetch } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const { user, refreshMe } = useAuth();
  const [token, setToken] = useState(searchParams.get("token") || "");
  const [status, setStatus] = useState(searchParams.get("token") ? "verifying" : "idle");
  const [message, setMessage] = useState("");
  const autoVerifiedRef = useRef(false);

  const verifyToken = async (tok) => {
    setStatus("verifying");
    setMessage("");
    try {
      const data = await apiFetch("/api/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ token: tok }),
      });
      setStatus("success");
      setMessage(data.message || "Email verified successfully.");
      await refreshMe();
    } catch (err) {
      setStatus("error");
      setMessage(err.message || "Invalid or expired verification token.");
    }
  };

  useEffect(() => {
    const initial = searchParams.get("token");
    if (initial && !autoVerifiedRef.current) {
      autoVerifiedRef.current = true;
      verifyToken(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (token.trim()) verifyToken(token.trim());
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <Link to="/" className="flex items-center gap-2.5">
          <Logo className="h-7 w-7" />
          <span className="text-base font-semibold">QuotaForge</span>
        </Link>

        <div className="mt-5 flex items-center gap-2">
          <MailCheck className="h-5 w-5 text-emerald-600" />
          <h1 className="text-xl font-semibold">Email verification</h1>
        </div>

        {status === "verifying" && (
          <p className="mt-4 text-sm text-slate-600 dark:text-slate-300">
            Verifying your email token...
          </p>
        )}

        {status === "success" && (
          <div className="mt-4 rounded-md border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-4 w-4" />
              Verified
            </div>
            <p className="mt-1 text-xs">{message}</p>
            <div className="mt-4 flex gap-3">
              <Link
                to={user ? (user.role === "admin" ? "/admin/onboarding" : "/participant") : "/login"}
                className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                {user ? "Continue to workspace" : "Sign in"}
              </Link>
            </div>
          </div>
        )}

        {status === "error" && (
          <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
            <div className="flex items-center gap-2 font-semibold">
              <XCircle className="h-4 w-4" />
              Verification failed
            </div>
            <p className="mt-1 text-xs">{message}</p>
          </div>
        )}

        {status !== "success" && (
          <form onSubmit={handleSubmit} className="mt-4 space-y-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Verification token
              </label>
              <input
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste verification token"
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="submit"
              disabled={status === "verifying"}
              className="w-full rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              Verify email
            </button>
          </form>
        )}

        <div className="mt-5 text-xs text-slate-500">
          <Link to="/login" className="text-emerald-600 hover:underline">
            Back to sign in
          </Link>
        </div>
      </div>
    </div>
  );
}
