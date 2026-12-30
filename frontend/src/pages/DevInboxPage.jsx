import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ExternalLink, Inbox, RefreshCw, ShieldAlert } from "lucide-react";
import { Logo } from "../components/Logo";
import { apiFetch } from "../services/api";

export function DevInboxPage() {
  const [searchParams] = useSearchParams();
  const [emailFilter, setEmailFilter] = useState(searchParams.get("email") || "");
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadMessages = async (filterValue = emailFilter) => {
    setLoading(true);
    setError("");
    try {
      const qs = filterValue ? `?email=${encodeURIComponent(filterValue)}` : "";
      const data = await apiFetch(`/api/auth/dev-inbox${qs}`);
      setMessages(data.items || data.messages || []);
    } catch (err) {
      setError(err.message || "Local dev inbox is unavailable.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMessages(searchParams.get("email") || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toRelativePath = (url) => {
    try {
      const u = new URL(url);
      return `${u.pathname}${u.search}`;
    } catch {
      return url;
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-8 dark:bg-slate-950">
      <div className="mx-auto max-w-4xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/" className="flex items-center gap-2.5">
            <Logo className="h-7 w-7" />
            <span className="text-base font-semibold">QuotaForge</span>
          </Link>
          <div className="flex items-center gap-2">
            <Link
              to="/login"
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
            >
              Sign in
            </Link>
          </div>
        </div>

        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-4 w-4" />
            Local Development Email Inbox
          </div>
          <p className="mt-1">
            This local preview inbox captures verification, password reset, and invitation emails
            without paid SMTP services. It is automatically disabled when <code>APP_ENV=production</code>.
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Inbox className="h-5 w-5 text-emerald-600" />
              <h1 className="text-lg font-semibold">Captured Transactional Emails</h1>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={emailFilter}
                onChange={(e) => setEmailFilter(e.target.value)}
                placeholder="Filter by recipient email..."
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
              <button
                type="button"
                onClick={() => loadMessages(emailFilter)}
                className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <p className="mt-6 text-xs text-slate-500">Loading messages...</p>
          ) : messages.length === 0 ? (
            <p className="mt-6 text-xs text-slate-500">No captured emails found.</p>
          ) : (
            <div className="mt-4 divide-y divide-slate-200 dark:divide-slate-800">
              {messages.map((msg) => (
                <div key={msg.id} className="py-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                        {msg.category}
                      </span>
                      <span className="ml-2 text-sm font-semibold text-slate-900 dark:text-white">
                        {msg.subject}
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-500">
                      To: <strong>{msg.to_email || msg.recipient_email}</strong> •{" "}
                      {new Date(msg.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="whitespace-pre-line text-xs text-slate-600 dark:text-slate-300">
                    {msg.body_text}
                  </p>
                  {msg.action_url && (
                    <Link
                      to={toRelativePath(msg.action_url)}
                      className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Open action link
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
