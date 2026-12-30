import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Plus, Search, Upload, Wallet } from "lucide-react";
import { apiFetch } from "../../services/api";
import { EmptyState, ErrorState, LoadingState, Modal, StatusBadge } from "../../components/UiPrimitives";

export function AdminParticipants() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [programId, setProgramId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [createdKey, setCreatedKey] = useState("");
  const [budgetTarget, setBudgetTarget] = useState(null);
  const [deltaUsd, setDeltaUsd] = useState("5.00");
  const [budgetReason, setBudgetReason] = useState("Organizer credit adjustment");

  const [csvOpen, setCsvOpen] = useState(false);
  const [csvPreview, setCsvPreview] = useState(null);
  const [csvResult, setCsvResult] = useState(null);

  const [form, setForm] = useState({
    name: "",
    email: "",
    program_id: "",
    budget_usd: "15.00",
    generate_initial_key: true,
  });

  const { data: programsData } = useQuery({
    queryKey: ["admin-programs"],
    queryFn: () => apiFetch("/api/admin/programs"),
  });

  const params = new URLSearchParams({ page: String(page), page_size: "15" });
  if (search) params.set("search", search);
  if (programId) params.set("program_id", programId);
  if (statusFilter) params.set("status", statusFilter);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-participants", search, programId, statusFilter, page],
    queryFn: () => apiFetch(`/api/admin/participants?${params.toString()}`),
  });

  const createMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/participants", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["admin-participants"] });
      if (res.initial_plaintext_key) {
        setCreatedKey(res.initial_plaintext_key);
      } else {
        setCreateOpen(false);
      }
      setForm({ ...form, name: "", email: "" });
    },
  });

  const actionMut = useMutation({
    mutationFn: ({ id, action }) =>
      apiFetch(`/api/admin/participants/${id}/${action}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-participants"] }),
  });

  const budgetMut = useMutation({
    mutationFn: ({ id, payload }) =>
      apiFetch(`/api/admin/participants/${id}/budget`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-participants"] });
      setBudgetTarget(null);
    },
  });

  const csvPreviewMut = useMutation({
    mutationFn: (file) => {
      const fd = new FormData();
      fd.append("file", file);
      return apiFetch("/api/admin/participants/csv-preview", { method: "POST", body: fd });
    },
    onSuccess: (res) => {
      setCsvPreview(res);
      setCsvResult(null);
    },
  });

  const csvImportMut = useMutation({
    mutationFn: (rows) =>
      apiFetch("/api/admin/participants/csv-import", {
        method: "POST",
        body: JSON.stringify({ rows }),
      }),
    onSuccess: (res) => {
      setCsvResult(res);
      qc.invalidateQueries({ queryKey: ["admin-participants"] });
    },
  });

  if (isLoading) return <LoadingState message="Loading participants..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const items = data?.items || [];
  const programs = programsData?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Participants</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Manage participant accounts, credit allocations, status, and CSV bulk onboarding.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={async () => {
              try {
                const csvText = await apiFetch("/api/admin/participants/export.csv");
                const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = "quotaforge-participants-export.csv";
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
              } catch {
                // Error surfaced by API
              }
            }}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            onClick={() => {
              setCsvOpen(true);
              setCsvPreview(null);
              setCsvResult(null);
            }}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900"
          >
            <Upload className="h-3.5 w-3.5" />
            Import CSV
          </button>
          <button
            onClick={() => {
              setCreatedKey("");
              setForm({
                ...form,
                program_id: form.program_id || String(programs[0]?.id || ""),
              });
              setCreateOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
          >
            <Plus className="h-4 w-4" />
            Add Participant
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by name or email..."
            className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
        <select
          value={programId}
          onChange={(e) => {
            setProgramId(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="">All Programs</option>
          {programs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
          <option value="expired">Expired</option>
          <option value="revoked">Revoked</option>
        </select>
      </div>

      {items.length === 0 ? (
        <EmptyState title="No participants match your filters" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Participant</th>
                <th className="px-4 py-3 font-medium">Program</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Allocated</th>
                <th className="px-4 py-3 font-medium">Available</th>
                <th className="px-4 py-3 font-medium">Keys / Reqs</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900 dark:text-slate-100">{p.name}</div>
                    <div className="text-[11px] text-slate-500">{p.email}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{p.program_name}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={p.status} />
                  </td>
                  <td className="px-4 py-3 font-mono">${Number(p.allocated_usd).toFixed(2)}</td>
                  <td className="px-4 py-3 font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                    ${Number(p.available_usd).toFixed(4)}
                  </td>
                  <td className="px-4 py-3">
                    {p.active_keys_count} keys · {p.request_count} reqs
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5">
                    <button
                      onClick={() => setBudgetTarget(p)}
                      className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Wallet className="h-3 w-3" />
                      Budget
                    </button>
                    {p.status === "active" ? (
                      <button
                        onClick={() => actionMut.mutate({ id: p.id, action: "suspend" })}
                        className="rounded border border-amber-300 px-2 py-1 text-amber-700 hover:bg-amber-50 dark:border-amber-800 dark:text-amber-300"
                      >
                        Suspend
                      </button>
                    ) : p.status !== "revoked" ? (
                      <button
                        onClick={() => actionMut.mutate({ id: p.id, action: "activate" })}
                        className="rounded border border-emerald-300 px-2 py-1 text-emerald-700 hover:bg-emerald-50 dark:border-emerald-800 dark:text-emerald-300"
                      >
                        Activate
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Total: {data?.total || 0} participants (Page {page})
        </span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((x) => x - 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Previous
          </button>
          <button
            disabled={page * 15 >= (data?.total || 0)}
            onClick={() => setPage((x) => x + 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Next
          </button>
        </div>
      </div>

      {/* Add Participant Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add Participant"
      >
        {createdKey ? (
          <div className="space-y-3 text-xs">
            <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200">
              Participant created! Copy this initial API key now — it will never be shown again.
            </div>
            <div className="flex items-center justify-between rounded border border-slate-300 bg-slate-50 p-2.5 font-mono dark:border-slate-700 dark:bg-slate-950">
              <span className="break-all">{createdKey}</span>
              <button
                onClick={() => navigator.clipboard.writeText(createdKey)}
                className="ml-2 shrink-0 rounded p-1 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                <Copy className="h-4 w-4" />
              </button>
            </div>
            <button
              onClick={() => setCreateOpen(false)}
              className="w-full rounded bg-emerald-600 py-2 font-semibold text-white"
            >
              Done
            </button>
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate({
                name: form.name,
                email: form.email,
                program_id: Number(form.program_id),
                budget_usd: Number(form.budget_usd),
                generate_initial_key: form.generate_initial_key,
              });
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label className="font-medium">Full Name</label>
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Email</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-medium">Program</label>
                <select
                  required
                  value={form.program_id}
                  onChange={(e) => setForm({ ...form, program_id: e.target.value })}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  {programs.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="font-medium">Initial Budget (USD)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={form.budget_usd}
                  onChange={(e) => setForm({ ...form, budget_usd: e.target.value })}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
            {createMut.error && <p className="text-rose-600">{createMut.error.message}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white hover:bg-emerald-700"
              >
                {createMut.isPending ? "Adding..." : "Add Participant"}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Budget Adjustment Modal */}
      <Modal
        open={Boolean(budgetTarget)}
        onClose={() => setBudgetTarget(null)}
        title={`Adjust Budget — ${budgetTarget?.name || ""}`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            budgetMut.mutate({
              id: budgetTarget.id,
              payload: { delta_usd: Number(deltaUsd), reason: budgetReason },
            });
          }}
          className="space-y-3 text-xs"
        >
          <p className="text-slate-500">
            Current available: <strong>${Number(budgetTarget?.available_usd || 0).toFixed(4)}</strong>
          </p>
          <div>
            <label className="font-medium">Adjustment Amount (USD, positive or negative)</label>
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
            <label className="font-medium">Ledger Reason</label>
            <input
              required
              value={budgetReason}
              onChange={(e) => setBudgetReason(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          {budgetMut.error && <p className="text-rose-600">{budgetMut.error.message}</p>}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setBudgetTarget(null)}
              className="rounded border border-slate-300 px-3 py-1.5 dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={budgetMut.isPending}
              className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white"
            >
              Apply Adjustment
            </button>
          </div>
        </form>
      </Modal>

      {/* CSV Import Modal */}
      <Modal
        open={csvOpen}
        onClose={() => setCsvOpen(false)}
        title="Bulk CSV Participant Onboarding"
        maxWidth="max-w-2xl"
      >
        <div className="space-y-4 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-600 dark:text-slate-300">
              Columns: <code>name,email,program,budget,expiry_date</code>
            </span>
            <a
              href="/api/admin/participants/csv-template"
              className="text-emerald-600 underline hover:text-emerald-700"
            >
              Download Template
            </a>
          </div>
          <input
            type="file"
            accept=".csv"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) csvPreviewMut.mutate(f);
            }}
            className="block w-full rounded border border-slate-300 p-2 dark:border-slate-700"
          />
          {csvPreviewMut.error && <p className="text-rose-600">{csvPreviewMut.error.message}</p>}
          {csvPreview && (
            <div className="space-y-3">
              <div className="flex gap-4 font-medium">
                <span>Total: {csvPreview.total_rows}</span>
                <span className="text-emerald-600">Valid: {csvPreview.valid_rows}</span>
                <span className="text-rose-600">Invalid: {csvPreview.invalid_rows}</span>
              </div>
              <div className="max-h-48 overflow-y-auto rounded border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left">
                  <thead className="bg-slate-50 dark:bg-slate-950">
                    <tr>
                      <th className="p-2">#</th>
                      <th className="p-2">Email</th>
                      <th className="p-2">Program</th>
                      <th className="p-2">Budget</th>
                      <th className="p-2">Validation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {csvPreview.rows.map((r) => (
                      <tr
                        key={r.row_number}
                        className={r.valid ? "" : "bg-rose-50/70 dark:bg-rose-950/30"}
                      >
                        <td className="p-2">{r.row_number}</td>
                        <td className="p-2">{r.email}</td>
                        <td className="p-2">{r.program}</td>
                        <td className="p-2">${r.budget}</td>
                        <td className="p-2">
                          {r.valid ? (
                            <span className="text-emerald-600">Ready</span>
                          ) : (
                            <span className="text-rose-600">{r.errors.join("; ")}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {csvPreview.valid_rows > 0 && !csvResult && (
                <button
                  onClick={() =>
                    csvImportMut.mutate(
                      csvPreview.rows
                        .filter((r) => r.valid)
                        .map(({ name, email, program, budget, expiry_date }) => ({
                          name,
                          email,
                          program,
                          budget,
                          expiry_date,
                        }))
                    )
                  }
                  disabled={csvImportMut.isPending}
                  className="rounded bg-emerald-600 px-4 py-2 font-semibold text-white"
                >
                  Confirm Import ({csvPreview.valid_rows} valid rows)
                </button>
              )}
            </div>
          )}
          {csvResult && (
            <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-900">
              Imported {csvResult.imported_count} participant(s). Failed: {csvResult.failed_count}.
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
