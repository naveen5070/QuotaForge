import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Clock, KeyRound, Wallet, Zap } from "lucide-react";
import { apiFetch } from "../../services/api";
import { ErrorState, LoadingState, StatCard, StatusBadge } from "../../components/UiPrimitives";

export function ParticipantOverview() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["participant-overview"],
    queryFn: () => apiFetch("/api/participant/overview"),
  });

  if (isLoading) return <LoadingState message="Loading your workspace..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const { participant, program, budget, stats, allowed_models, usage_over_time, recent_requests } = data;
  const warn = budget.warning;
  const daysLeft =
    participant.seconds_remaining !== null
      ? Math.max(0, Math.floor(participant.seconds_remaining / 86400))
      : null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Welcome, {participant.name}</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Assigned Program: <strong>{program.name}</strong> ({program.status}) ·{" "}
          {daysLeft !== null ? `${daysLeft} day(s) remaining` : "No fixed expiry"}
        </p>
      </div>

      {warn && warn.level !== "ok" && (
        <div
          className={`flex items-start gap-3 rounded-lg border p-3.5 text-xs ${
            warn.level === "100" || warn.level === "exhausted" || warn.level === "95"
              ? "border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200"
              : "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
          }`}
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Budget Threshold Notice ({warn.percent}% used)</p>
            <p className="mt-0.5">{warn.message}</p>
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Remaining Credits"
          value={`$${Number(budget.available_usd).toFixed(4)}`}
          subtext={`of $${Number(budget.allocated_usd).toFixed(2)} allocated`}
          icon={Wallet}
          accent="emerald"
        />
        <StatCard
          label="Used / Reserved"
          value={`$${Number(budget.consumed_usd).toFixed(4)}`}
          subtext={`Reserved: $${Number(budget.reserved_usd).toFixed(4)}`}
          icon={Zap}
        />
        <StatCard
          label="Requests & Tokens"
          value={stats.total_requests}
          subtext={`${stats.total_input_tokens + stats.total_output_tokens} total tokens`}
          icon={Clock}
        />
        <StatCard
          label="Active API Keys"
          value={stats.active_keys}
          subtext={`RPM limit: ${program.rpm_limit}`}
          icon={KeyRound}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Usage Over Time (Last 14 Days)</h2>
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={usage_over_time}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area type="monotone" dataKey="requests" stroke="#10B981" fill="#10B98133" />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Allowed Models</h2>
          <div className="space-y-2 text-xs">
            {allowed_models.map((m) => (
              <div
                key={m.model_id}
                className="flex items-center justify-between rounded border border-slate-100 px-3 py-2 dark:border-slate-800"
              >
                <div>
                  <p className="font-mono font-medium">{m.model_id}</p>
                  <p className="text-[11px] text-slate-500">{m.display_name}</p>
                </div>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] uppercase dark:bg-slate-800">
                  {m.is_simulated ? "Simulated" : "Live"}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-800">
          <h2 className="text-sm font-semibold">Recent Requests</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-2.5 font-medium">Request ID</th>
                <th className="px-4 py-2.5 font-medium">Model</th>
                <th className="px-4 py-2.5 font-medium">Tokens</th>
                <th className="px-4 py-2.5 font-medium">Cost</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {recent_requests.map((r) => (
                <tr key={r.request_id}>
                  <td className="px-4 py-2.5 font-mono text-[11px]">{r.request_id}</td>
                  <td className="px-4 py-2.5 font-mono">{r.model_id}</td>
                  <td className="px-4 py-2.5">
                    {r.input_tokens ?? "-"} / {r.output_tokens ?? "-"}
                  </td>
                  <td className="px-4 py-2.5 font-mono">
                    {r.estimated_cost_usd ? `$${r.estimated_cost_usd}` : "-"}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-4 py-2.5">{r.latency_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
