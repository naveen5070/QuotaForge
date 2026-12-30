import React, { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Eye, EyeOff, TicketCheck } from "lucide-react";
import { Logo } from "../components/Logo";
import { apiFetch } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function AcceptInvitationPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { refreshMe } = useAuth();

  const [token, setToken] = useState(searchParams.get("token") || "");
  const [preview, setPreview] = useState(null);
  const [loadingPreview, setLoadingPreview] = useState(Boolean(searchParams.get("token")));
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadPreview = async (tok) => {
    setError("");
    setLoadingPreview(true);
    try {
      const data = await apiFetch(`/api/invitations/preview?token=${encodeURIComponent(tok)}`);
      setPreview(data);
      if (data.name && !fullName) {
        setFullName(data.name);
      }
    } catch (err) {
      setPreview(null);
      setError(err.message || "Unable to load invitation.");
    } finally {
      setLoadingPreview(false);
    }
  };

  useEffect(() => {
    const initial = searchParams.get("token");
    if (initial) {
      loadPreview(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAccept = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiFetch("/api/invitations/accept", {
        method: "POST",
        body: JSON.stringify({
          token: token.trim(),
          full_name: fullName.trim() || preview?.name || "Participant",
          password: password || "",
        }),
      });
      await refreshMe();
      navigate("/participant");
    } catch (err) {
      setError(err.message || "Unable to accept invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <Link to="/" className="flex items-center gap-2.5">
          <Logo className="h-7 w-7" />
          <span className="text-base font-semibold">QuotaForge</span>
        </Link>

        <div className="mt-5 flex items-center gap-2">
          <TicketCheck className="h-5 w-5 text-emerald-600" />
          <h1 className="text-xl font-semibold">Accept participant invitation</h1>
        </div>

        {error && (
          <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </div>
        )}

        {!preview && !loadingPreview && (
          <div className="mt-5 space-y-3">
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Invitation token
            </label>
            <input
              type="text"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste invitation token"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="button"
              onClick={() => token.trim() && loadPreview(token.trim())}
              className="w-full rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700"
            >
              Review invitation
            </button>
          </div>
        )}

        {loadingPreview && (
          <p className="mt-4 text-xs text-slate-500">Loading invitation details...</p>
        )}

        {preview && (
          <>
            <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <span className="text-slate-500">Organization</span>
                  <div className="font-semibold text-slate-900 dark:text-white">
                    {preview.organization_name}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Program</span>
                  <div className="font-semibold text-slate-900 dark:text-white">
                    {preview.program_name}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Invited email</span>
                  <div className="font-medium text-slate-800 dark:text-slate-200">
                    {preview.email}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Allocated credits</span>
                  <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                    ${preview.allocated_usd}
                  </div>
                </div>
              </div>
              <div className="mt-2 text-[11px] text-slate-500">
                Expires: <strong>{new Date(preview.expires_at).toLocaleDateString()}</strong>
              </div>
            </div>

            {(preview.status ?? "pending") === "pending" ? (
              <form onSubmit={handleAccept} className="mt-5 space-y-4">
                {!preview.existing_account && (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Full name
                      </label>
                      <input
                        type="text"
                        required
                        minLength={2}
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Maya Lin"
                        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Create password
                      </label>
                      <div className="relative mt-1">
                        <input
                          type={showPassword ? "text" : "password"}
                          required
                          minLength={10}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="At least 10 characters"
                          className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 pr-9 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword(!showPassword)}
                          aria-label={showPassword ? "Hide password" : "Show password"}
                          className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-600"
                        >
                          {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                        </button>
                      </div>
                    </div>
                  </>
                )}

                {preview.existing_account && (
                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Confirm account password
                    </label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your existing password"
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                >
                  {submitting ? "Joining program..." : "Accept invitation & join"}
                </button>
              </form>
            ) : (
              <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                This invitation is {preview.status} and can no longer be accepted.
              </div>
            )}
          </>
        )}

        <div className="mt-5 text-xs text-slate-500">
          <Link to="/login" className="text-emerald-600 hover:underline">
            Already accepted? Sign in
          </Link>
        </div>
      </div>
    </div>
  );
}
