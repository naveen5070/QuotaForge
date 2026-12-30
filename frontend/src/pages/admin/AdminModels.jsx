import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../services/api";
import {
  ConfirmDialog,
  ErrorState,
  InlineAlert,
  LoadingState,
  Modal,
  StatusBadge,
} from "../../components/UiPrimitives";

export function AdminModels() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(null);
  const [confirmToggle, setConfirmToggle] = useState(null);
  const [actionErr, setActionErr] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [pricingForm, setPricingForm] = useState({
    input_cost_per_million_usd: "0.50",
    output_cost_per_million_usd: "1.50",
    pricing_source: "Organization override pricing",
    is_verified: true,
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/api/admin/models"),
  });

  const canManageGlobal = Boolean(data?.can_manage_global);

  const toggleMut = useMutation({
    mutationFn: ({ model_id, is_enabled }) =>
      apiFetch(`/api/admin/org-models/${model_id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled }),
      }),
    onSuccess: (res) => {
      setConfirmToggle(null);
      setActionErr("");
      setActionMsg(
        `Model '${res.model_id}' is now ${res.is_enabled ? "enabled" : "disabled"} for your organization.`
      );
      qc.invalidateQueries({ queryKey: ["admin-models"] });
    },
    onError: (err) => {
      setConfirmToggle(null);
      setActionMsg("");
      setActionErr(err.message || "Failed to update model setting.");
    },
  });

  const priceMut = useMutation({
    mutationFn: ({ model_id, payload }) =>
      canManageGlobal
        ? apiFetch(`/api/admin/models/${model_id}/pricing`, {
            method: "POST",
            body: JSON.stringify(payload),
          })
        : apiFetch(`/api/admin/org-models/${model_id}`, {
            method: "PATCH",
            body: JSON.stringify(payload),
          }),
    onSuccess: () => {
      setActionErr("");
      setActionMsg(
        canManageGlobal
          ? "Global pricing version created."
          : "Organization-scoped pricing override saved (other organizations are unaffected)."
      );
      qc.invalidateQueries({ queryKey: ["admin-models"] });
      setEditing(null);
    },
    onError: (err) => {
      setActionErr(err.message || "Failed to update pricing.");
    },
  });

  if (isLoading) return <LoadingState message="Loading models and pricing..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Models &amp; Pricing</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {canManageGlobal
            ? "Platform administrator view: pricing updates create immutable global versions."
            : "Organization overrides apply strictly to your workspace without modifying global catalog pricing or other organizations."}
        </p>
      </div>

      <InlineAlert type="error" message={actionErr} onDismiss={() => setActionErr("")} />
      <InlineAlert type="success" message={actionMsg} onDismiss={() => setActionMsg("")} />

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">Model ID</th>
              <th className="px-4 py-3 font-medium">Provider</th>
              <th className="px-4 py-3 font-medium">Input / 1M</th>
              <th className="px-4 py-3 font-medium">Output / 1M</th>
              <th className="px-4 py-3 font-medium">Pricing Status</th>
              <th className="px-4 py-3 font-medium">Org State</th>
              <th className="px-4 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(data?.items || []).map((m) => (
              <tr key={m.model_id}>
                <td className="px-4 py-3">
                  <div className="font-mono font-medium">{m.model_id}</div>
                  <div className="text-[11px] text-slate-500">{m.display_name}</div>
                </td>
                <td className="px-4 py-3 uppercase">{m.provider}</td>
                <td className="px-4 py-3 font-mono">
                  ${m.active_pricing?.input_cost_per_million_usd ?? "0.000000"}
                </td>
                <td className="px-4 py-3 font-mono">
                  ${m.active_pricing?.output_cost_per_million_usd ?? "0.000000"}
                </td>
                <td className="px-4 py-3">
                  {m.active_pricing?.is_verified ? (
                    <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                      Verified
                    </span>
                  ) : (
                    <span
                      title="Live spend is blocked until verified pricing is configured."
                      className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                    >
                      Unverified Pricing
                    </span>
                  )}
                  <span className="ml-1.5 text-[11px] text-slate-500">
                    {m.has_org_pricing_override ? "org override" : `v${m.active_pricing?.version || 1}`}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={m.is_enabled ? "active" : "disabled"} />
                </td>
                <td className="space-x-1.5 whitespace-nowrap px-4 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => {
                      setEditing(m);
                      setPricingForm({
                        input_cost_per_million_usd:
                          m.active_pricing?.input_cost_per_million_usd || "0",
                        output_cost_per_million_usd:
                          m.active_pricing?.output_cost_per_million_usd || "0",
                        pricing_source: m.active_pricing?.pricing_source || "",
                        is_verified: Boolean(m.active_pricing?.is_verified),
                      });
                    }}
                    className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 dark:border-slate-700"
                  >
                    {canManageGlobal ? "New Price Version" : "Override Pricing"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (m.is_enabled) {
                        setConfirmToggle(m);
                      } else {
                        toggleMut.mutate({ model_id: m.model_id, is_enabled: true });
                      }
                    }}
                    className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 dark:border-slate-700"
                  >
                    {m.is_enabled ? "Disable" : "Enable"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title={`${canManageGlobal ? "Create Pricing Version" : "Organization Pricing Override"} — ${editing?.model_id || ""}`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            priceMut.mutate({
              model_id: editing.model_id,
              payload: {
                input_cost_per_million_usd: Number(pricingForm.input_cost_per_million_usd),
                output_cost_per_million_usd: Number(pricingForm.output_cost_per_million_usd),
                pricing_source: pricingForm.pricing_source,
                is_verified: pricingForm.is_verified,
              },
            });
          }}
          className="space-y-3 text-xs"
        >
          <InlineAlert type="error" message={priceMut.error?.message} />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="qf-price-in" className="font-medium">Input Cost / 1M Tokens (USD)</label>
              <input
                id="qf-price-in"
                type="number"
                step="0.000001"
                min="0"
                required
                value={pricingForm.input_cost_per_million_usd}
                onChange={(e) =>
                  setPricingForm({ ...pricingForm, input_cost_per_million_usd: e.target.value })
                }
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label htmlFor="qf-price-out" className="font-medium">Output Cost / 1M Tokens (USD)</label>
              <input
                id="qf-price-out"
                type="number"
                step="0.000001"
                min="0"
                required
                value={pricingForm.output_cost_per_million_usd}
                onChange={(e) =>
                  setPricingForm({ ...pricingForm, output_cost_per_million_usd: e.target.value })
                }
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>
          <div>
            <label htmlFor="qf-price-src" className="font-medium">Pricing Source Reference</label>
            <input
              id="qf-price-src"
              required
              value={pricingForm.pricing_source}
              onChange={(e) => setPricingForm({ ...pricingForm, pricing_source: e.target.value })}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={pricingForm.is_verified}
              onChange={(e) => setPricingForm({ ...pricingForm, is_verified: e.target.checked })}
            />
            <span>Mark pricing as verified for strict live budget enforcement</span>
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="rounded border border-slate-300 px-3 py-1.5 dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={priceMut.isPending}
              className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {priceMut.isPending ? "Saving..." : "Save Pricing"}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmToggle)}
        onClose={() => setConfirmToggle(null)}
        onConfirm={() => toggleMut.mutate({ model_id: confirmToggle.model_id, is_enabled: false })}
        title={`Disable '${confirmToggle?.model_id}' for your organization?`}
        message="Participants in your organization will no longer be able to call this model until you re-enable it. Other organizations are not affected."
        confirmLabel="Disable for organization"
        busy={toggleMut.isPending}
      />
    </div>
  );
}
