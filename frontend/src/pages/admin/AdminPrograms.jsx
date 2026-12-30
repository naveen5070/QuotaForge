import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Pause, Play, Plus, SlidersHorizontal } from "lucide-react";
import { apiFetch } from "../../services/api";
import {
  EmptyState,
  ErrorState,
  InlineAlert,
  LoadingState,
  Modal,
  StatusBadge,
} from "../../components/UiPrimitives";

export function AdminPrograms() {
  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [bulkProg, setBulkProg] = useState(null);
  const [bulkAction, setBulkAction] = useState("allocate_equal");
  const [bulkAmount, setBulkAmount] = useState("5.00");
  const [bulkPreview, setBulkPreview] = useState(null);

  const [form, setForm] = useState({
    name: "",
    description: "",
    total_budget_usd: "250",
    default_participant_budget_usd: "10",
    rpm_limit: "30",
    tpm_limit: "60000",
    max_output_tokens: "1024",
    days_valid: "14",
    allowed_models: ["demo-chat", "demo-fast"],
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-programs"],
    queryFn: () => apiFetch("/api/admin/programs"),
  });

  const { data: modelsData } = useQuery({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/api/admin/models"),
  });

  const createMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/programs", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-programs"] });
      setCreateOpen(false);
      setForm({ ...form, name: "", description: "" });
    },
  });

  const toggleStatusMut = useMutation({
    mutationFn: ({ id, action }) =>
      apiFetch(`/api/admin/programs/${id}/${action}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-programs"] }),
  });

  const bulkMut = useMutation({
    mutationFn: ({ id, payload }) =>
      apiFetch(`/api/admin/programs/${id}/bulk-credits`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      if (res.preview) {
        setBulkPreview(res);
      } else {
        setBulkPreview(null);
        setBulkProg(null);
        qc.invalidateQueries({ queryKey: ["admin-programs"] });
        qc.invalidateQueries({ queryKey: ["admin-participants"] });
      }
    },
  });

  const handleCreate = (e) => {
    e.preventDefault();
    const now = new Date();
    const ends = new Date(now.getTime() + Number(form.days_valid) * 86400 * 1000);
    createMut.mutate({
      name: form.name,
      description: form.description,
      starts_at: now.toISOString(),
      ends_at: ends.toISOString(),
      total_budget_usd: Number(form.total_budget_usd),
      default_participant_budget_usd: Number(form.default_participant_budget_usd),
      allowed_models: form.allowed_models,
      rpm_limit: Number(form.rpm_limit),
      tpm_limit: Number(form.tpm_limit),
      max_output_tokens: Number(form.max_output_tokens),
    });
  };

  if (isLoading) return <LoadingState message="Loading programs..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const programs = data?.items || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Programs &amp; Hackathons</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Configure budgets, schedules, model allowlists, and rate limits per event.
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
        >
          <Plus className="h-4 w-4" />
          New Program
        </button>
      </div>

      <InlineAlert type="error" message={toggleStatusMut.error?.message || bulkMut.error?.message} />

      {programs.length === 0 ? (
        <EmptyState
          title="No programs created yet"
          description="Create your first hackathon, bootcamp, or team program to set budgets, model allowlists, and rate limits."
          action={
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
            >
              <Plus className="h-4 w-4" />
              Create First Program
            </button>
          }
        />
      ) : (
      <div className="grid gap-4 lg:grid-cols-2">
        {programs.map((p) => (
          <div
            key={p.id}
            className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold">{p.name}</h2>
                  <StatusBadge status={p.status} />
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{p.description}</p>
              </div>
              <div className="flex items-center gap-1.5">
                {p.status === "active" ? (
                  <button
                    onClick={() => toggleStatusMut.mutate({ id: p.id, action: "pause" })}
                    className="inline-flex items-center gap-1 rounded border border-amber-300 px-2.5 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50 dark:border-amber-800 dark:text-amber-300"
                  >
                    <Pause className="h-3.5 w-3.5" />
                    Pause
                  </button>
                ) : (
                  <button
                    onClick={() => toggleStatusMut.mutate({ id: p.id, action: "resume" })}
                    className="inline-flex items-center gap-1 rounded border border-emerald-300 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-50 dark:border-emerald-800 dark:text-emerald-300"
                  >
                    <Play className="h-3.5 w-3.5" />
                    Resume
                  </button>
                )}
              </div>
            </div>

            <div className="mt-4 grid grid-cols-3 gap-3 rounded-md bg-slate-50 p-3 text-xs dark:bg-slate-950/60">
              <div>
                <span className="text-slate-500">Budget</span>
                <p className="mt-0.5 font-semibold">${Number(p.total_budget_usd).toFixed(2)}</p>
              </div>
              <div>
                <span className="text-slate-500">Consumed</span>
                <p className="mt-0.5 font-semibold">${Number(p.consumed_usd).toFixed(4)}</p>
              </div>
              <div>
                <span className="text-slate-500">Participants</span>
                <p className="mt-0.5 font-semibold">{p.participant_count}</p>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
              {(p.allowed_models || []).map((m) => (
                <span
                  key={m}
                  className="rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                >
                  {m}
                </span>
              ))}
              <span className="ml-auto text-slate-500">
                {p.rpm_limit} RPM · {p.max_output_tokens} max out
              </span>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs dark:border-slate-800">
              <span className="text-slate-500">
                Ends: {new Date(p.ends_at).toLocaleDateString()}
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => {
                    setBulkProg(p);
                    setBulkPreview(null);
                  }}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  Bulk Credits
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const csvText = await apiFetch(`/api/admin/programs/${p.id}/report.csv`);
                      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement("a");
                      a.href = url;
                      a.download = `${p.slug || "program"}-report.csv`;
                      document.body.appendChild(a);
                      a.click();
                      a.remove();
                      URL.revokeObjectURL(url);
                    } catch {
                      // Error handled by API layer
                    }
                  }}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" />
                  Report CSV
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create New Program">
        <form onSubmit={handleCreate} className="space-y-3 text-xs">
          <div>
            <label className="font-medium">Program Name</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              placeholder="AI Builders Hackathon 2026"
            />
          </div>
          <div>
            <label className="font-medium">Description</label>
            <textarea
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              rows={2}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="font-medium">Total Budget (USD)</label>
              <input
                type="number"
                step="0.01"
                required
                value={form.total_budget_usd}
                onChange={(e) => setForm({ ...form, total_budget_usd: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Default Participant Budget (USD)</label>
              <input
                type="number"
                step="0.01"
                required
                value={form.default_participant_budget_usd}
                onChange={(e) =>
                  setForm({ ...form, default_participant_budget_usd: e.target.value })
                }
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">RPM Limit</label>
              <input
                type="number"
                required
                value={form.rpm_limit}
                onChange={(e) => setForm({ ...form, rpm_limit: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Duration (Days)</label>
              <input
                type="number"
                required
                value={form.days_valid}
                onChange={(e) => setForm({ ...form, days_valid: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <div>
            <label className="font-medium">Allowed Models</label>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {(modelsData?.items || []).map((m) => {
                const checked = form.allowed_models.includes(m.model_id);
                return (
                  <label key={m.model_id} className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => {
                        const next = checked
                          ? form.allowed_models.filter((x) => x !== m.model_id)
                          : [...form.allowed_models, m.model_id];
                        setForm({ ...form, allowed_models: next });
                      }}
                    />
                    <span className="font-mono">{m.model_id}</span>
                  </label>
                );
              })}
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
              {createMut.isPending ? "Creating..." : "Create Program"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(bulkProg)}
        onClose={() => setBulkProg(null)}
        title={`Bulk Credit Management — ${bulkProg?.name || ""}`}
      >
        <div className="space-y-4 text-xs">
          <div>
            <label className="font-medium">Action</label>
            <select
              value={bulkAction}
              onChange={(e) => {
                setBulkAction(e.target.value);
                setBulkPreview(null);
              }}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="allocate_equal">Allocate Equal Credits to All Participants</option>
              <option value="pause_all_keys">Revoke/Pause All Active Program Keys</option>
              <option value="extend_expiry">Extend Expiration by 7 Days</option>
            </select>
          </div>

          {bulkAction === "allocate_equal" && (
            <div>
              <label className="font-medium">Credit Amount (USD)</label>
              <input
                type="number"
                step="0.01"
                value={bulkAmount}
                onChange={(e) => setBulkAmount(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          )}

          {bulkPreview && (
            <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
              Preview: This will affect <strong>{bulkPreview.affected_participants}</strong>{" "}
              participant(s). Click Confirm to apply.
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() =>
                bulkMut.mutate({
                  id: bulkProg.id,
                  payload: {
                    action: bulkAction,
                    preview: true,
                    amount_usd: Number(bulkAmount),
                    extend_days: 7,
                  },
                })
              }
              className="rounded border border-slate-300 px-3 py-1.5 font-medium dark:border-slate-700"
            >
              Preview Impact
            </button>
            {bulkPreview && (
              <button
                type="button"
                onClick={() =>
                  bulkMut.mutate({
                    id: bulkProg.id,
                    payload: {
                      action: bulkAction,
                      preview: false,
                      amount_usd: Number(bulkAmount),
                      extend_days: 7,
                    },
                  })
                }
                className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white hover:bg-emerald-700"
              >
                Confirm &amp; Apply
              </button>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}
