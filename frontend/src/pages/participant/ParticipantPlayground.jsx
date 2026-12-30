import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { apiFetch } from "../../services/api";
import { LoadingState } from "../../components/UiPrimitives";

export function ParticipantPlayground() {
  const qc = useQueryClient();
  // QF-P2-14: Keep participant API key strictly in React memory (never sessionStorage)
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("");
  const [systemInstruction, setSystemInstruction] = useState("You are a concise AI assistant.");
  const [userMessage, setUserMessage] = useState("Explain retrieval augmented generation.");
  const [temperature, setTemperature] = useState("0.7");
  const [maxTokens, setMaxTokens] = useState("200");

  const { data: overview, isLoading } = useQuery({
    queryKey: ["participant-overview"],
    queryFn: () => apiFetch("/api/participant/overview"),
  });

  useEffect(() => {
    const firstModel = overview?.allowed_models?.[0]?.model_id;
    if (firstModel && !model) {
      setModel(firstModel);
    }
  }, [overview, model]);

  const runMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/participant/playground", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["participant-overview"] });
      qc.invalidateQueries({ queryKey: ["participant-requests"] });
    },
  });

  if (isLoading) return <LoadingState message="Loading playground..." />;

  const models = overview?.allowed_models || [];
  const res = runMut.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Interactive API Playground</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Executes through the exact same auth, rate-limit, and atomic ledger pipeline as external API requests.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runMut.mutate({
              api_key: apiKey,
              model,
              system_instruction: systemInstruction,
              user_message: userMessage,
              temperature: Number(temperature),
              max_tokens: Number(maxTokens),
            });
          }}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <div>
            <label className="font-medium">Your Participant API Key</label>
            <input
              type="password"
              required
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Paste your qf_demo_... or qf_live_... key (generate one in API Keys tab)"
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 font-mono dark:border-slate-700 dark:bg-slate-950"
            />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="font-medium">Model</label>
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-2 font-mono dark:border-slate-700 dark:bg-slate-950"
              >
                {models.map((m) => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.model_id}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="font-medium">Temperature</label>
              <input
                type="number"
                step="0.1"
                min="0"
                max="2"
                value={temperature}
                onChange={(e) => setTemperature(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="font-medium">Max Tokens</label>
              <input
                type="number"
                min="1"
                max={overview?.program?.max_output_tokens || 1024}
                value={maxTokens}
                onChange={(e) => setMaxTokens(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <div>
            <label className="font-medium">System Instruction</label>
            <textarea
              rows={2}
              value={systemInstruction}
              onChange={(e) => setSystemInstruction(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>

          <div>
            <label className="font-medium">User Message</label>
            <textarea
              rows={4}
              required
              value={userMessage}
              onChange={(e) => setUserMessage(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>

          {runMut.error && (
            <div className="rounded border border-rose-200 bg-rose-50 p-3 text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200">
              {runMut.error.message}
            </div>
          )}

          <button
            type="submit"
            disabled={runMut.isPending}
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-emerald-600 py-2.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {runMut.isPending ? "Executing..." : "Execute Request"}
          </button>
        </form>

        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold">Response &amp; Accounting</h2>
          {!res ? (
            <p className="text-slate-500">Submit a prompt to inspect the normalized response and ledger settlement.</p>
          ) : (
            <div className="space-y-4">
              <div className="rounded border border-slate-200 bg-slate-50 p-3 text-sm leading-relaxed dark:border-slate-800 dark:bg-slate-950">
                {res.choices?.[0]?.message?.content}
              </div>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                <div className="rounded bg-slate-50 p-2.5 dark:bg-slate-950">
                  <span className="text-slate-500">Latency</span>
                  <p className="font-semibold">{res.quotaforge.latency_ms} ms</p>
                </div>
                <div className="rounded bg-slate-50 p-2.5 dark:bg-slate-950">
                  <span className="text-slate-500">Tokens (In / Out)</span>
                  <p className="font-semibold">
                    {res.usage.prompt_tokens} / {res.usage.completion_tokens}
                  </p>
                </div>
                <div className="rounded bg-slate-50 p-2.5 dark:bg-slate-950">
                  <span className="text-slate-500">Estimated Cost</span>
                  <p className="font-mono font-semibold">${res.quotaforge.estimated_cost_usd}</p>
                </div>
                <div className="rounded bg-slate-50 p-2.5 dark:bg-slate-950">
                  <span className="text-slate-500">Remaining Balance</span>
                  <p className="font-mono font-semibold text-emerald-600">
                    ${res.quotaforge.remaining_balance_usd}
                  </p>
                </div>
              </div>
              <div>
                <span className="font-medium text-slate-500">Normalized JSON</span>
                <pre className="mt-1 max-h-48 overflow-auto rounded bg-navy-900 p-3 text-[11px] text-slate-200">
                  {JSON.stringify(res, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
