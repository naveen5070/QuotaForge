import React, { useEffect, useState } from "react";
import { MailPlus, RefreshCw, XCircle } from "lucide-react";
import { apiFetch } from "../../services/api";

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
      setNotice(`Invitation sent to ${res.email}.`);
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
      setNotice("Invitation revoked.");
      await loadData();
    } catch (err) {
      setError(err.message || "Unable to revoke invitation.");
    }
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

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-5"
      >
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="participant@example.com"
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950 sm:col-span-2"
        />
        <select
          value={programId}
          onChange={(e) => setProgramId(e.target.value)}
          required
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
        >
          {programs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <div className="flex gap-2">
          <input
            type="number"
            step="0.01"
            min="0.01"
            value={budgetUsd}
            onChange={(e) => setBudgetUsd(e.target.value)}
            placeholder="Budget USD"
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="number"
            min="1"
            max="90"
            value={expiresDays}
            onChange={(e) => setExpiresDays(e.target.value)}
            title="Expires in days"
            className="w-20 rounded-md border border-slate-300 bg-white px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <button
          type="submit"
          disabled={programs.length === 0}
          className="inline-flex items-center justify-center gap-1.5 rounded-md bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          <MailPlus className="h-3.5 w-3.5" />
          Invite
        </button>
      </form>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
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
            ) : invitations.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No invitations issued yet.
                </td>
              </tr>
            ) : (
              invitations.map((inv) => (
                <tr key={inv.id}>
                  <td className="px-4 py-3 font-medium">{inv.email}</td>
                  <td className="px-4 py-3">{inv.program_name}</td>
                  <td className="px-4 py-3">${inv.allocated_usd}</td>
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
                  <td className="px-4 py-3 text-slate-500">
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
                          onClick={() => handleRevoke(inv.id)}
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
    </div>
  );
}
