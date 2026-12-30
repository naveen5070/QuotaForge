import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Search } from "lucide-react";
import { apiFetch } from "../../services/api";
import {
  EmptyState,
  ErrorState,
  InlineAlert,
  LoadingState,
  Modal,
  StatusBadge,
} from "../../components/UiPrimitives";

export function AdminRequests() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [acctFilter, setAcctFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(null);
  const [resolvingEntry, setResolvingEntry] = useState(null);
  const [resolveAction, setResolveAction] = useState("settle");
  const [resolveNote, setResolveNote] = useState("");
  const [resolveUsd, setResolveUsd] = useState("0.000000");

  const params = new URLSearchParams({ page: String(page), page_size: "25" });
  if (search) params.set("search", search);
  if (statusFilter) params.set("status", statusFilter);
  if (acctFilter) params.set("accounting_state", acctFilter);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-requests", search, statusFilter, acctFilter, page],
    queryFn: () => apiFetch(`/api/admin/requests?${params.toString()}`),
  });

  const { data: detail } = useQuery({
    queryKey: ["admin-request-detail", selectedId],
    queryFn: () => apiFetch(`/api/admin/requests/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const { data: unresolved } = useQuery({
    queryKey: ["admin-unresolved"],
    queryFn: () => apiFetch("/api/admin/accounting/unresolved"),
  });

  const resolveMut = useMutation({
    mutationFn: ({ requestId, action, settledUsd, note }) =>
      apiFetch(`/api/admin/accounting/unresolved/${requestId}/resolve`, {
        method: "POST",
        body: JSON.stringify({
          action,
          settled_usd: action === "settle" ? Number(settledUsd) : 0,
          note: note.trim(),
        }),
      }),
    onSuccess: () => {
      setResolvingEntry(null);
      setResolveNote("");
      qc.invalidateQueries({ queryKey: ["admin-requests"] });
      qc.invalidateQueries({ queryKey: ["admin-unresolved"] });
      qc.invalidateQueries({ queryKey: ["admin-request-detail", selectedId] });
      qc.invalidateQueries({ queryKey: ["admin-overview"] });
    },
  });

  if (isLoading) return <LoadingState message="Loading request logs..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const items = data?.items || [];
  const unresolvedItems = unresolved?.items || [];
  const total = data?.total || 0;
  const totalPages = Math.max(1, Math.ceil(total / 25));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Request Logs &amp; Unresolved Accounting</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Prompts and response bodies are never stored. Inspect token accounting and reconcile uncertain outcomes.
        </p>
      </div>

      {unresolvedItems.length > 0 && (
        <div className="space-y-2 rounded-lg border border-rose-200 bg-rose-50 p-4 dark:border-rose-900 dark:bg-rose-950/40">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-rose-800 dark:text-rose-200">
            Unresolved Accounting Entries ({unresolvedItems.length})
          </h2>
          <InlineAlert type="error" message={resolveMut.error?.message} />
          <div className="mt-2 space-y-2">
            {unresolvedItems.map((u) => (
              <div
                key={u.request_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded bg-white p-2.5 text-xs shadow-sm dark:bg-slate-900"
              >
                <div>
                  <button
                    type="button"
                    onClick={() => setSelectedId(u.request_id)}
                    className="font-mono font-medium text-emerald-700 hover:underline dark:text-emerald-400"
                  >
                    {u.request_id}
                  </button>{" "}
                  · Held: <strong>${Number(u.reserved_usd).toFixed(4)}</strong>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setResolvingEntry(u);
                      setResolveAction("release");
                      setResolveUsd("0.000000");
                      setResolveNote("");
                    }}
                    className="rounded border border-slate-300 px-2.5 py-1 font-medium hover:bg-slate-50 dark:border-slate-700"
                  >
                    Release Hold
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setResolvingEntry(u);
                      setResolveAction("settle");
                      setResolveUsd(u.reserved_usd || "0.000000");
                      setResolveNote("");
                    }}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 font-medium text-white hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Reconcile &amp; Settle
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by request_id or model..."
            className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="">All Statuses</option>
          <option value="success">Success</option>
          <option value="rejected">Rejected</option>
          <option value="provider_error">Provider Error</option>
          <option value="unresolved">Unresolved</option>
        </select>
        <select
          value={acctFilter}
          onChange={(e) => {
            setAcctFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="">All Accounting States</option>
          <option value="settled">Settled</option>
          <option value="released">Released</option>
          <option value="unresolved">Unresolved</option>
          <option value="none">None</option>
        </select>
      </div>

      {items.length === 0 ? (
        <EmptyState title="No gateway requests match your filters" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-3 py-3 font-medium">Timestamp</th>
                <th className="px-3 py-3 font-medium">Request ID</th>
                <th className="px-3 py-3 font-medium">Participant</th>
                <th className="px-3 py-3 font-medium">Program</th>
                <th className="px-3 py-3 font-medium">Key</th>
                <th className="px-3 py-3 font-medium">Model</th>
                <th className="px-3 py-3 font-medium">Tokens (In/Out)</th>
                <th className="px-3 py-3 font-medium">Latency</th>
                <th className="px-3 py-3 font-medium">Cost</th>
                <th className="px-3 py-3 font-medium">Status</th>
                <th className="px-3 py-3 font-medium">Accounting</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((r) => (
                <tr
                  key={r.request_id}
                  onClick={() => setSelectedId(r.request_id)}
                  className="cursor-pointer hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                >
                  <td className="px-3 py-3 whitespace-nowrap text-slate-500">
                    {r.created_at ? new Date(r.created_at).toLocaleString() : "-"}
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px]">{r.request_id}</td>
                  <td className="px-3 py-3">{r.participant_name}</td>
                  <td className="px-3 py-3 text-slate-500">{r.program_name || "-"}</td>
                  <td className="px-3 py-3 font-mono text-[11px] text-slate-500">{r.masked_key || "N/A"}</td>
                  <td className="px-3 py-3 font-mono">{r.model_id}</td>
                  <td className="px-3 py-3 whitespace-nowrap">
                    {r.input_tokens ?? "-"} / {r.output_tokens ?? "-"}
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap font-mono text-slate-500">
                    {r.latency_ms ? `${r.latency_ms}ms` : "-"}
                  </td>
                  <td className="px-3 py-3 font-mono">
                    {r.estimated_cost_usd ? `$${r.estimated_cost_usd}` : "-"}
                  </td>
                  <td className="px-3 py-3">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-3 py-3">
                    <StatusBadge status={r.accounting_state === "none" ? "no_charge" : r.accounting_state} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Total: {total} requests · Page {page} of {totalPages}
        </span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Previous
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Next
          </button>
        </div>
      </div>

      <Modal
        open={Boolean(resolvingEntry)}
        onClose={() => setResolvingEntry(null)}
        title={
          resolveAction === "settle"
            ? `Reconcile & Settle — ${resolvingEntry?.request_id || ""}`
            : `Release Budget Hold — ${resolvingEntry?.request_id || ""}`
        }
        maxWidth="max-w-md"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!resolvingEntry) return;
            resolveMut.mutate({
              requestId: resolvingEntry.request_id,
              action: resolveAction,
              settledUsd: resolveUsd,
              note: resolveNote,
            });
          }}
          className="space-y-4 text-xs"
        >
          <InlineAlert type="error" message={resolveMut.error?.message} />
          <p className="text-slate-600 dark:text-slate-300">
            Reserved hold: <strong>${Number(resolvingEntry?.reserved_usd || 0).toFixed(6)}</strong>
          </p>
          {resolveAction === "settle" && (
            <div>
              <label htmlFor="qf-resolve-usd" className="font-medium">
                Actual Verified Cost (USD)
              </label>
              <input
                id="qf-resolve-usd"
                type="number"
                step="0.000001"
                min="0"
                required
                value={resolveUsd}
                onChange={(e) => setResolveUsd(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 font-mono dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          )}
          <div>
            <label htmlFor="qf-resolve-note" className="font-medium">
              Reconciliation Audit Note
            </label>
            <input
              id="qf-resolve-note"
              required
              minLength={2}
              placeholder="Explain why this entry is being settled or released"
              value={resolveNote}
              onChange={(e) => setResolveNote(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setResolvingEntry(null)}
              className="rounded border border-slate-300 px-3 py-1.5 dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={resolveMut.isPending}
              className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {resolveMut.isPending
                ? "Submitting..."
                : resolveAction === "settle"
                ? "Confirm Settlement"
                : "Confirm Release"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(selectedId)}
        onClose={() => setSelectedId(null)}
        title={`Request Details — ${selectedId || ""}`}
        maxWidth="max-w-2xl"
      >
        {detail ? (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded bg-slate-50 p-3 dark:bg-slate-950">
              <div>
                <span className="text-slate-500">Model / Provider</span>
                <p className="font-mono font-medium">
                  {detail.model_id} ({detail.provider}) {detail.is_simulated ? "[SIMULATED]" : "[LIVE]"}
                </p>
              </div>
              <div>
                <span className="text-slate-500">Latency</span>
                <p className="font-medium">{detail.latency_ms} ms</p>
              </div>
              <div>
                <span className="text-slate-500">Tokens</span>
                <p className="font-medium">
                  In: {detail.input_tokens ?? "-"} · Out: {detail.output_tokens ?? "-"} · Reasoning:{" "}
                  {detail.reasoning_tokens ?? 0}
                </p>
              </div>
              <div>
                <span className="text-slate-500">Estimated Cost</span>
                <p className="font-mono font-medium">
                  {detail.estimated_cost_usd ? `$${detail.estimated_cost_usd}` : "Pending / N/A"}
                </p>
              </div>
            </div>

            {detail.error_message && (
              <div className="rounded border border-rose-200 bg-rose-50 p-2.5 text-rose-800">
                {detail.error_code}: {detail.error_message}
              </div>
            )}

            <div>
              <h4 className="font-semibold">Accounting Ledger Entries</h4>
              {detail.ledger_entries?.length ? (
                <div className="mt-2 space-y-1.5">
                  {detail.ledger_entries.map((e) => (
                    <div
                      key={e.id}
                      className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 dark:border-slate-800"
                    >
                      <span>
                        <strong className="uppercase">{e.entry_type}</strong> ({e.scope_type}) —{" "}
                        {e.description}
                      </span>
                      <span className="font-mono">{e.amount_micros} µ$</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-slate-500">No ledger entries recorded for this request.</p>
              )}
            </div>
          </div>
        ) : (
          <LoadingState message="Loading request details..." />
        )}
      </Modal>
    </div>
  );
}
