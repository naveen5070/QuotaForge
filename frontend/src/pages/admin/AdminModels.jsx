import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../services/api";
import { ErrorState, LoadingState, Modal, StatusBadge } from "../../components/UiPrimitives";

export function AdminModels() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(null);
  const [pricingForm, setPricingForm] = useState({
    input_cost_per_million_usd: "0.50",
    output_cost_per_million_usd: "1.50",
    pricing_source: "Manual verified pricing update",
    is_verified: true,
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/api/admin/models"),
  });

  const toggleMut = useMutation({
    mutationFn: ({ model_id, is_enabled }) =>
      apiFetch(`/api/admin/models/${model_id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-models"] }),
  });

  const priceMut = useMutation({
    mutationFn: ({ model_id, payload }) =>
      apiFetch(`/api/admin/models/${model_id}/pricing`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-models"] });
      setEditing(null);
    },
  });

  if (isLoading) return <LoadingState message="Loading models and pricing..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Models &amp; Versioned Pricing</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Updating pricing creates an immutable new version so historical request costs remain accurate.
        </p>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">Model ID</th>
              <th className="px-4 py-3 font-medium">Provider</th>
              <th className="px-4 py-3 font-medium">Input / 1M</th>
              <th className="px-4 py-3 font-medium">Output / 1M</th>
              <th className="px-4 py-3 font-medium">Pricing Status</th>
              <th className="px-4 py-3 font-medium">State</th>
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
                  <StatusBadge
                    status={m.active_pricing?.is_verified ? "active" : "paused"}
                  />{" "}
                  <span className="ml-1 text-[11px] text-slate-500">
                    v{m.active_pricing?.version || 1}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={m.is_enabled ? "active" : "paused"} />
                </td>
                <td className="px-4 py-3 text-right space-x-1.5">
                  <button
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
                    New Price Version
                  </button>
                  <button
                    onClick={() =>
                      toggleMut.mutate({ model_id: m.model_id, is_enabled: !m.is_enabled })
                    }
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
        title={`Create Pricing Version — ${editing?.model_id || ""}`}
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
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="font-medium">Input Cost / 1M Tokens (USD)</label>
              <input
                type="number"
                step="0.000001"
                required
                value={pricingForm.input_cost_per_million_usd}
                onChange={(e) =>
                  setPricingForm({ ...pricingForm, input_cost_per_million_usd: e.target.value })
                }
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Output Cost / 1M Tokens (USD)</label>
              <input
                type="number"
                step="0.000001"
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
            <label className="font-medium">Pricing Source Reference</label>
            <input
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
              className="rounded border border-slate-300 px-3 py-1.5"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={priceMut.isPending}
              className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white"
            >
              Save Version
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
