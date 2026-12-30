import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, Copy } from "lucide-react";
import { apiFetch } from "../../services/api";
import { EmptyState, ErrorState, LoadingState, StatusBadge } from "../../components/UiPrimitives";

export function ParticipantUsage() {
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["participant-requests", page],
    queryFn: () => apiFetch(`/api/participant/requests?page=${page}&page_size=${pageSize}`),
  });

  if (isLoading) return <LoadingState message="Loading request history..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const items = data?.items || [];
  const total = data?.total ?? items.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">My Request History</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Every request is tracked with token usage, estimated cost, and accounting state.
        </p>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="No requests yet"
          description="Send your first request from the Playground or with your API key to see usage here."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3 font-medium">Request ID</th>
                  <th className="px-4 py-3 font-medium">Model</th>
                  <th className="px-4 py-3 font-medium">Tokens (In/Out)</th>
                  <th className="px-4 py-3 font-medium">Cost</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Accounting</th>
                  <th className="px-4 py-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((r) => (
                  <tr key={r.request_id}>
                    <td className="px-4 py-3 font-mono text-[11px]">{r.request_id}</td>
                    <td className="px-4 py-3 font-mono">{r.model_id}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {r.input_tokens ?? "-"} / {r.output_tokens ?? "-"}
                    </td>
                    <td className="px-4 py-3 font-mono">
                      {r.estimated_cost_usd ? `$${r.estimated_cost_usd}` : "-"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.accounting_state === "none" ? "no_charge" : r.accounting_state} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>
              Total: {total} requests · Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export function ParticipantDocs() {
  const [copiedTitle, setCopiedTitle] = useState("");
  const { data: overview } = useQuery({
    queryKey: ["participant-overview"],
    queryFn: () => apiFetch("/api/participant/overview"),
  });

  const apiBase =
    typeof window !== "undefined" && window.location?.origin
      ? window.location.origin
      : "http://localhost:8000";
  const defaultModel = overview?.allowed_models?.[0]?.model_id || "demo-chat";

  const examples = [
    {
      title: "cURL",
      code: `curl -X POST ${apiBase}/v1/chat/completions \\
  -H "Authorization: Bearer $QUOTAFORGE_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "${defaultModel}",
    "messages": [{"role": "user", "content": "Hello QuotaForge!"}],
    "max_tokens": 200,
    "temperature": 0.7
  }'`,
    },
    {
      title: "Python (httpx)",
      code: `import os, httpx

resp = httpx.post(
    "${apiBase}/v1/chat/completions",
    headers={"Authorization": f"Bearer {os.environ['QUOTAFORGE_API_KEY']}"},
    json={
        "model": "${defaultModel}",
        "messages": [{"role": "user", "content": "Explain RAG in 2 sentences."}],
        "max_tokens": 150,
    },
    timeout=30.0,
)
print(resp.json()["choices"][0]["message"]["content"])`,
    },
    {
      title: "JavaScript (fetch)",
      code: `const res = await fetch("${apiBase}/v1/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${process.env.QUOTAFORGE_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    model: "${defaultModel}",
    messages: [{ role: "user", content: "Explain RAG in 2 sentences." }],
    max_tokens: 150,
  }),
});
const data = await res.json();
console.log(data.choices[0].message.content);`,
    },
  ];

  const handleCopy = async (title, code) => {
    try {
      await navigator.clipboard?.writeText(code);
      setCopiedTitle(title);
      setTimeout(() => setCopiedTitle(""), 1800);
    } catch {
      // Clipboard API unavailable
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold">API Integration Guide</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Store your API key in an environment variable{" "}
          <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] dark:bg-slate-800">
            QUOTAFORGE_API_KEY
          </code>
          . Never commit keys to source control.
        </p>
      </div>

      {examples.map((ex) => (
        <div
          key={ex.title}
          className="rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <span className="text-xs font-semibold">{ex.title}</span>
            <button
              type="button"
              onClick={() => handleCopy(ex.title, ex.code)}
              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            >
              {copiedTitle === ex.title ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" />
                  <span className="text-emerald-600">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>
          <pre className="overflow-x-auto rounded-b-lg bg-navy-900 p-4 text-xs text-slate-200">
            {ex.code}
          </pre>
        </div>
      ))}
    </div>
  );
}
