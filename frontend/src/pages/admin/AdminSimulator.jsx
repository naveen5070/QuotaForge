import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Calculator } from "lucide-react";
import { InlineAlert } from "../../components/UiPrimitives";
import { apiFetch } from "../../services/api";

export function AdminSimulator() {
  const [form, setForm] = useState({
    total_budget_usd: "500",
    participant_count: "50",
    duration_days: "2",
    requests_per_participant: "120",
    avg_input_tokens: "600",
    avg_output_tokens: "350",
    model_id: "demo-chat",
  });

  const { data: modelsData } = useQuery({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/api/admin/models"),
  });

  const simMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/budget-simulator", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    simMut.mutate({
      total_budget_usd: Number(form.total_budget_usd),
      participant_count: Number(form.participant_count),
      duration_days: Number(form.duration_days),
      requests_per_participant: Number(form.requests_per_participant),
      avg_input_tokens: Number(form.avg_input_tokens),
      avg_output_tokens: Number(form.avg_output_tokens),
      model_id: form.model_id,
    });
  };

  const res = simMut.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Hackathon Budget Simulator</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Model participant allocations, daily burn rate, and shortfall risk using active versioned pricing.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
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
              <label className="font-medium">Participants</label>
              <input
                type="number"
                required
                value={form.participant_count}
                onChange={(e) => setForm({ ...form, participant_count: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Duration (Days)</label>
              <input
                type="number"
                required
                value={form.duration_days}
                onChange={(e) => setForm({ ...form, duration_days: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Est. Requests / Participant</label>
              <input
                type="number"
                required
                value={form.requests_per_participant}
                onChange={(e) => setForm({ ...form, requests_per_participant: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Avg Input Tokens</label>
              <input
                type="number"
                required
                value={form.avg_input_tokens}
                onChange={(e) => setForm({ ...form, avg_input_tokens: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Avg Output Tokens</label>
              <input
                type="number"
                required
                value={form.avg_output_tokens}
                onChange={(e) => setForm({ ...form, avg_output_tokens: e.target.value })}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <div>
            <label className="font-medium">Model Pricing Profile</label>
            <select
              value={form.model_id}
              onChange={(e) => setForm({ ...form, model_id: e.target.value })}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            >
              {(modelsData?.items || []).map((m) => (
                <option key={m.model_id} value={m.model_id}>
                  {m.display_name} ({m.model_id})
                </option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            disabled={simMut.isPending}
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-emerald-600 py-2.5 font-semibold text-white hover:bg-emerald-700"
          >
            <Calculator className="h-4 w-4" />
            {simMut.isPending ? "Calculating..." : "Run Simulation"}
          </button>
        </form>

        <div className="rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold">Simulation Output (Estimate)</h2>
          {simMut.error && (
            <div className="mt-3">
              <InlineAlert type="warning" message={simMut.error.message} />
            </div>
          )}
          {!res ? (
            <p className="mt-3 text-slate-500">
              {simMut.error
                ? "Select a model with verified pricing or configure pricing under Models & Pricing."
                : "Configure parameters and click Run Simulation to project hackathon spend."}
            </p>
          ) : res.error ? (
            <p className="mt-3 text-rose-600">{res.error}</p>
          ) : (
            <div className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded bg-slate-50 p-3 dark:bg-slate-950">
                  <span className="text-slate-500">Suggested Equal Allocation</span>
                  <p className="mt-1 text-lg font-semibold text-emerald-600">
                    ${res.suggested_participant_allocation_usd} / participant
                  </p>
                </div>
                <div className="rounded bg-slate-50 p-3 dark:bg-slate-950">
                  <span className="text-slate-500">Estimated Total Spend</span>
                  <p className="mt-1 text-lg font-semibold">${res.estimated_total_spending_usd}</p>
                </div>
                <div className="rounded bg-slate-50 p-3 dark:bg-slate-950">
                  <span className="text-slate-500">Supported Requests</span>
                  <p className="mt-1 text-base font-semibold">
                    {res.estimated_requests_supported.toLocaleString()}
                  </p>
                </div>
                <div className="rounded bg-slate-50 p-3 dark:bg-slate-950">
                  <span className="text-slate-500">Estimated Daily Burn</span>
                  <p className="mt-1 text-base font-semibold">${res.estimated_daily_burn_rate_usd}/day</p>
                </div>
              </div>

              <div
                className={`rounded border p-3 ${
                  res.is_sufficient
                    ? "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200"
                    : "border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200"
                }`}
              >
                {res.is_sufficient ? "Budget Surplus" : "Budget Shortfall"}:{" "}
                <strong>${res.budget_surplus_or_shortfall_usd}</strong>
              </div>

              <div>
                <span className="font-semibold">Assumptions &amp; Pricing Source:</span>
                <p className="mt-1 text-slate-500">{res.pricing_source}</p>
                <ul className="mt-1 list-disc pl-4 text-slate-500 space-y-0.5">
                  {res.assumptions.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
