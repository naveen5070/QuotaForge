import React, { useEffect, useState } from "react";
import { Check, Copy, MailPlus, RefreshCw, XCircle } from "lucide-react";
import { apiFetch } from "../../services/api";
import { ConfirmDialog, EmptyState, InlineAlert } from "../../components/UiPrimitives";

export function AdminInvitations() {
  const [invitations, setInvitations] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [programId, setProgramId] = useState("");
  const [budgetUsd, setBudgetUsd] = useState("2.50");
  const [expiresDays, setExpiresDays] = useState("7");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [latestUrl, setLatestUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [confirmRevokeId, setConfirmRevokeId] = useState(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const [invRes, progRes] = await Promise.all([
        apiFetch("/api/admin/invitations"),
        apiFetch("/api/admin/programs"),
      ]);
      const progList = Array.isArray(progRes) ? progRes : progRes.items || [];
      setInvitations(invRes.items || []);
      setPrograms(progList);
      if (progList.length > 0 && !programId) {
        setProgramId(String(progList[0].id));
      }
    } catch (err) {
      setError(err.message || "Failed to load invitations.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    setLatestUrl("");
    try {
      const res = await apiFetch("/api/admin/invitations", {
        method: "POST",
        body: JSON.stringify({
          email,
          program_id: Number(programId),
          budget_usd: Number(budgetUsd),
          expires_in_days: Number(expiresDays),
        }),
      });
      setEmail("");
      setNotice(`Invitation created for ${res.email}.`);
      if (res.accept_url) setLatestUrl(res.accept_url);
      await loadData();
    } catch (err) {
      setError(err.message || "Unable to create invitation.");
    }
  };

  const handleResend = async (id) => {
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/admin/invitations/${id}/resend`, { method: "POST" });
      setNotice("Invitation resent with a fresh single-use token.");
      await loadData();
    } catch (err) {
      setError(err.message || "Unable to resend invitation.");
    }
  };

  const handleRevoke = async (id) => {
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/admin/invitations/${id}/revoke`, { method: "POST" });
      setConfirmRevokeId(null);
      setNotice("Invitation revoked.");
      await loadData();
    } catch (err) {
      setConfirmRevokeId(null);
      setError(err.message || "Unable to revoke invitation.");
    }
  };

  const copyLatestUrl = async () => {
    if (!latestUrl) return;
    await navigator.clipboard?.writeText(latestUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900 dark:text-white">
          Participant Invitations
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Issue single-use, time-limited invitations with pre-allocated program credits.
        </p>
      </div>

      <InlineAlert type="error" message={error} onDismiss={() => setError("")} />
      <InlineAlert type="success" message={notice} onDismiss={() => setNotice("")} />

      {latestUrl && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">One-time invitation link (local/demo mode):</span>
            <button
              type="button"
              onClick={copyLatestUrl}
              className="inline-flex items-center gap-1 rounded border border-emerald-300 bg-white px-2 py-0.5 font-medium text-emerald-800 dark:bg-slate-900 dark:text-emerald-300"
            >
              {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
              {copied ? "Copied" : "Copy link"}
            </button>
          </div>
          <code className="mt-1.5 block break-all">{latestUrl}</code>
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-2 lg:grid-cols-5"
      >
        <div className="lg:col-span-2">
          <label htmlFor="qf-inv-email" className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Participant email
          </label>
          <input
            id="qf-inv-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="participant@example.com"
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div>
          <label htmlFor="qf-inv-program" className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Program
          </label>
          <select
            id="qf-inv-program"
            value={programId}
            onChange={(e) => setProgramId(e.target.value)}
            required
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {programs.length === 0 && <option value="">No programs yet</option>}
            {programs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label htmlFor="qf-inv-budget" className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Credits (USD)
            </label>
            <input
              id="qf-inv-budget"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={budgetUsd}
              onChange={(e) => setBudgetUsd(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label htmlFor="qf-inv-days" className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Expiry (days)
            </label>
            <input
              id="qf-inv-days"
              type="number"
              min="1"
              max="90"
              required
              value={expiresDays}
              onChange={(e) => setExpiresDays(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={programs.length === 0}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            <MailPlus className="h-3.5 w-3.5" />
            Invite
          </button>
        </div>
      </form>

      {!loading && invitations.length === 0 ? (
        <EmptyState
          title="No invitations issued yet"
          description="Send a single-use invitation above to let participants join a program and generate scoped API keys."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full min-w-[600px] text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-800 dark:bg-slate-950">
              <tr>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Program</th>
                <th className="px-4 py-3">Allocated</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Expires</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    Loading invitations...
                  </td>
                </tr>
              ) : (
                invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td className="px-4 py-3 font-medium">{inv.email}</td>
                    <td className="px-4 py-3">{inv.program_name}</td>
                    <td className="px-4 py-3 font-mono">${inv.allocated_usd}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          inv.status === "accepted"
                            ? "bg-emerald-100 text-emerald-800"
                            : inv.status === "pending"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                      {new Date(inv.expires_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {inv.status === "pending" && (
                        <div className="inline-flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleResend(inv.id)}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] hover:bg-slate-50 dark:border-slate-700"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Resend
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmRevokeId(inv.id)}
                            className="inline-flex items-center gap-1 rounded border border-rose-300 px-2 py-1 text-[11px] text-rose-600 hover:bg-rose-50 dark:border-rose-800"
                          >
                            <XCircle className="h-3 w-3" />
                            Revoke
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={confirmRevokeId !== null}
        onClose={() => setConfirmRevokeId(null)}
        onConfirm={() => handleRevoke(confirmRevokeId)}
        title="Revoke Invitation?"
        message="This invalidates the invitation link immediately. The participant will need a new invitation to join."
        confirmLabel="Revoke Invitation"
      />
    </div>
  );
}
