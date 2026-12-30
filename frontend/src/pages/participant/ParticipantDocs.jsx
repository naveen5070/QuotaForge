import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { apiFetch } from "../../services/api";
import { ErrorState, LoadingState, StatusBadge } from "../../components/UiPrimitives";

export function ParticipantUsage() {
  const [page, setPage] = useState(1);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["participant-requests", page],
    queryFn: () => apiFetch(`/api/participant/requests?page=${page}&page_size=20`),
  });

  if (isLoading) return <LoadingState message="Loading request history..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">My Request History</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Every request is tracked with token usage, estimated cost, and accounting state.
        </p>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">Request ID</th>
              <th className="px-4 py-3 font-medium">Model</th>
              <th className="px-4 py-3 font-medium">Tokens</th>
              <th className="px-4 py-3 font-medium">Cost</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Accounting</th>
              <th className="px-4 py-3 font-medium">Timestamp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {(data?.items || []).map((r) => (
              <tr key={r.request_id}>
                <td className="px-4 py-3 font-mono text-[11px]">{r.request_id}</td>
                <td className="px-4 py-3 font-mono">{r.model_id}</td>
                <td className="px-4 py-3">
                  {r.input_tokens ?? "-"} / {r.output_tokens ?? "-"}
                </td>
                <td className="px-4 py-3 font-mono">
                  {r.estimated_cost_usd ? `$${r.estimated_cost_usd}` : "-"}
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={r.status} />
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={r.accounting_state} />
                </td>
                <td className="px-4 py-3 text-slate-500">
                  {new Date(r.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ParticipantDocs() {
  const examples = [
    {
      title: "cURL",
      code: `curl -X POST http://localhost:8000/v1/chat/completions \\
  -H "Authorization: Bearer $QUOTAFORGE_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "demo-chat",
    "messages": [{"role": "user", "content": "Hello QuotaForge!"}],
    "max_tokens": 200,
    "temperature": 0.7
  }'`,
    },
    {
      title: "Python (httpx)",
      code: `import os, httpx

resp = httpx.post(
    "http://localhost:8000/v1/chat/completions",
    headers={"Authorization": f"Bearer {os.environ['QUOTAFORGE_API_KEY']}"},
    json={
        "model": "demo-chat",
        "messages": [{"role": "user", "content": "Explain RAG in 2 sentences."}],
        "max_tokens": 150,
    },
    timeout=30.0,
)
print(resp.json()["choices"][0]["message"]["content"])`,
    },
    {
      title: "JavaScript (fetch)",
      code: `const res = await fetch("http://localhost:8000/v1/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${process.env.QUOTAFORGE_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    model: "demo-chat",
    messages: [{ role: "user", content: "Explain RAG in 2 sentences." }],
    max_tokens: 150,
  }),
});
const data = await res.json();
console.log(data.choices[0].message.content);`,
    },
  ];

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-xl font-semibold">API Integration Guide</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Store your API key in an environment variable (`QUOTAFORGE_API_KEY`). Never commit keys to source control.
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
              onClick={() => navigator.clipboard.writeText(ex.code)}
              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            >
              <Copy className="h-3.5 w-3.5" />
              Copy
            </button>
          </div>
          <pre className="overflow-x-auto bg-navy-900 p-4 text-xs text-slate-200 rounded-b-lg">
            {ex.code}
          </pre>
        </div>
      ))}
    </div>
  );
}
