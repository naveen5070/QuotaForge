import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { apiFetch } from "../../services/api";
import { ErrorState, LoadingState } from "../../components/UiPrimitives";

export function AdminAuditLogs() {
  const [page, setPage] = useState(1);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-audit", page],
    queryFn: () => apiFetch(`/api/admin/audit-logs?page=${page}&page_size=25`),
  });

  if (isLoading) return <LoadingState message="Loading audit trail..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Administrative Audit Logs</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Immutable security and governance events with automatic secret redaction.
        </p>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">Timestamp</th>
              <th className="px-4 py-3 font-medium">Actor</th>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Target</th>
              <th className="px-4 py-3 font-medium">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(data?.items || []).map((e) => (
              <tr key={e.id}>
                <td className="px-4 py-3 text-slate-500">
                  {new Date(e.created_at).toLocaleString()}
                </td>
                <td className="px-4 py-3 uppercase">{e.actor_role}</td>
                <td className="px-4 py-3 font-mono font-medium">{e.action}</td>
                <td className="px-4 py-3">
                  {e.target_type} #{e.target_id}
                </td>
                <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                  {JSON.stringify(e.metadata)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>Total: {data?.total || 0} events</span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Previous
          </button>
          <button
            disabled={page * 25 >= (data?.total || 0)}
            onClick={() => setPage((p) => p + 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

export function AdminSettings() {
  const qc = useQueryClient();
  const [deltaUsd, setDeltaUsd] = useState("500");
  const [reason, setReason] = useState("Organization budget top-up");
  const [resetMsg, setResetMsg] = useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-settings"],
    queryFn: () => apiFetch("/api/admin/settings"),
  });

  const orgMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/settings/org-budget", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-settings"] }),
  });

  const resetMut = useMutation({
    mutationFn: () => apiFetch("/api/admin/demo/reset", { method: "POST" }),
    onSuccess: () => {
      setResetMsg("Demo dataset reset to clean deterministic baseline.");
      qc.invalidateQueries();
    },
  });

  if (isLoading) return <LoadingState message="Loading settings..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-xl font-semibold">Organization &amp; Gateway Settings</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Environment configuration, organization budget cap, and demo reset controls.
        </p>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-3">
        <h2 className="text-sm font-semibold">Runtime Environment</h2>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <span className="text-slate-500">Operating Mode</span>
            <p className="font-semibold uppercase text-emerald-600">{data.operating_mode}</p>
          </div>
          <div>
            <span className="text-slate-500">Rate Limit Backend</span>
            <p className="font-semibold uppercase">{data.rate_limit_backend}</p>
          </div>
          <div>
            <span className="text-slate-500">Live Gemini Key Configured</span>
            <p className="font-semibold">
              {data.live_gemini_configured ? "Yes (via backend env)" : "No"}
            </p>
          </div>
          <div>
            <span className="text-slate-500">Organization Available Budget</span>
            <p className="font-mono font-semibold">${data.organization?.available_usd}</p>
          </div>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          orgMut.mutate({ delta_usd: Number(deltaUsd), reason });
        }}
        className="rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-3"
      >
        <h2 className="text-sm font-semibold">Adjust Organization Budget</h2>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="font-medium">Delta (USD)</label>
            <input
              type="number"
              step="0.01"
              required
              value={deltaUsd}
              onChange={(e) => setDeltaUsd(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="font-medium">Reason</label>
            <input
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={orgMut.isPending}
          className="rounded bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700"
        >
          Apply Organization Budget Adjustment
        </button>
      </form>

      {data.is_demo_mode && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-xs dark:border-amber-900 dark:bg-amber-950/30 space-y-3">
          <h2 className="text-sm font-semibold text-amber-900 dark:text-amber-200">
            Demo Mode Data Reset
          </h2>
          <p className="text-amber-800 dark:text-amber-300">
            Restores the 3 demonstration programs, 50 synthetic participants, and 30-day usage history. Available only in Demo Mode.
          </p>
          {resetMsg && <p className="font-semibold text-emerald-700">{resetMsg}</p>}
          <button
            onClick={() => resetMut.mutate()}
            disabled={resetMut.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-amber-600 px-4 py-2 font-semibold text-white hover:bg-amber-700"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {resetMut.isPending ? "Resetting..." : "Reset Demo Data"}
          </button>
        </div>
      )}
    </div>
  );
}
