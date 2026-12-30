import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  Clock,
  Coins,
  KeyRound,
  ShieldAlert,
  Users,
  Wallet,
} from "lucide-react";
import { apiFetch } from "../../services/api";
import { EmptyState, ErrorState, LoadingState, StatCard } from "../../components/UiPrimitives";

const PIE_COLORS = ["#10B981", "#0EA5E9", "#F59E0B", "#EF4444", "#8B5CF6", "#64748B"];

export function AdminOverview() {
  const [days, setDays] = useState(30);
  const [programId, setProgramId] = useState("");
  const [modelId, setModelId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const { data: programsData } = useQuery({
    queryKey: ["admin-programs"],
    queryFn: () => apiFetch("/api/admin/programs"),
  });

  const { data: modelsData } = useQuery({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/api/admin/models"),
  });

  const queryParams = new URLSearchParams();
  if (customStart && customEnd) {
    queryParams.set("start_date", customStart);
    queryParams.set("end_date", customEnd);
  } else {
    queryParams.set("days", String(days));
  }
  if (programId) queryParams.set("program_id", programId);
  if (modelId) queryParams.set("model_id", modelId);
  if (statusFilter) queryParams.set("status", statusFilter);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-overview", days, programId, modelId, statusFilter, customStart, customEnd],
    queryFn: () => apiFetch(`/api/admin/analytics/overview?${queryParams.toString()}`),
  });

  if (isLoading) return <LoadingState message="Loading analytics from ledger..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const kpis = data.kpis;
  const charts = data.charts;
  const warnings = data.warnings || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold">Organization Overview</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Real-time gateway telemetry, ledger balances, and budget utilization.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {[
            { label: "Today", val: 1 },
            { label: "7d", val: 7 },
            { label: "30d", val: 30 },
          ].map((opt) => (
            <button
              key={opt.val}
              onClick={() => {
                setCustomStart("");
                setCustomEnd("");
                setDays(opt.val);
              }}
              className={`rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                days === opt.val && !customStart
                  ? "border-emerald-600 bg-emerald-600 text-white"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              }`}
            >
              {opt.label}
            </button>
          ))}
          <input
            type="date"
            value={customStart}
            onChange={(e) => setCustomStart(e.target.value)}
            aria-label="Start date"
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
          />
          <input
            type="date"
            value={customEnd}
            onChange={(e) => setCustomEnd(e.target.value)}
            aria-label="End date"
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
          />
          <select
            value={programId}
            onChange={(e) => setProgramId(e.target.value)}
            aria-label="Filter by program"
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">All Programs</option>
            {(programsData?.items || []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <select
            value={modelId}
            onChange={(e) => setModelId(e.target.value)}
            aria-label="Filter by model"
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">All Models</option>
            {(modelsData?.items || []).map((m) => (
              <option key={m.model_id} value={m.model_id}>
                {m.model_id}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">All Statuses</option>
            <option value="success">Success</option>
            <option value="rejected">Rejected</option>
            <option value="provider_error">Provider Error</option>
            <option value="unresolved">Unresolved</option>
          </select>
        </div>
      </div>

      {warnings.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {warnings.map((w) => (
            <div
              key={w.code}
              className={`flex items-start gap-3 rounded-lg border p-3 text-xs ${
                w.severity === "critical"
                  ? "border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200"
                  : w.severity === "warning"
                  ? "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                  : "border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-900 dark:bg-sky-950/40 dark:text-sky-200"
              }`}
            >
              {w.severity === "critical" ? (
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <div>
                <p className="font-semibold">{w.title}</p>
                <p className="mt-0.5 opacity-90">{w.description}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 10 Summary KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard
          label="Participants"
          value={`${kpis.active_participants} / ${kpis.total_participants}`}
          subtext="Active / Total enrolled"
          icon={Users}
          accent="emerald"
        />
        <StatCard
          label="Active API Keys"
          value={kpis.active_api_keys}
          subtext="Scoped bearer keys"
          icon={KeyRound}
        />
        <StatCard
          label="API Requests"
          value={kpis.total_requests}
          subtext={`${kpis.successful_requests} ok · ${kpis.failed_requests} failed`}
          icon={Activity}
          accent="emerald"
        />
        <StatCard
          label="Input / Output Tokens"
          value={`${(kpis.total_input_tokens / 1000).toFixed(1)}k / ${(kpis.total_output_tokens / 1000).toFixed(1)}k`}
          subtext={
            data.organization_is_demo || data.organization_operating_mode === "simulated"
              ? "Simulated token counts"
              : "Exact recorded usage"
          }
        />
        <StatCard
          label="Estimated Model Cost"
          value={`$${Number(kpis.total_estimated_cost_usd || 0).toFixed(4)}`}
          subtext={
            data.organization_is_demo
              ? "Synthetic demo cost"
              : data.organization_operating_mode === "simulated"
              ? "Simulated cost (no real charge)"
              : "Live estimated cost"
          }
          icon={Coins}
          accent="amber"
        />
        <StatCard
          label="Allocated to Participants"
          value={`$${Number(kpis.total_allocated_participant_usd || 0).toFixed(2)}`}
          subtext="Sum of participant budgets"
        />
        <StatCard
          label="Remaining Org Budget"
          value={`$${Number(kpis.remaining_org_budget_usd || 0).toFixed(2)}`}
          subtext={`${data.budget_pool === "live" ? "Live" : "Simulated"} pool headroom`}
          icon={Wallet}
          accent="emerald"
        />
        <StatCard
          label="Outstanding Reserved"
          value={`$${Number(kpis.outstanding_reserved_usd || 0).toFixed(4)}`}
          subtext="In-flight + unresolved holds"
          accent="amber"
        />
        <StatCard
          label="Budget Utilization"
          value={`${kpis.budget_utilization_pct}%`}
          subtext="Consumed + reserved / org"
        />
        <StatCard
          label="Latency (Avg / P95)"
          value={
            kpis.completed_latency_sample_count > 0
              ? `${kpis.completed_avg_latency_ms}ms / ${kpis.completed_p95_latency_ms}ms`
              : "—"
          }
          subtext={
            kpis.timeout_count > 0
              ? `Completed calls (${kpis.timeout_count} timeout/unresolved excl.; all avg ${kpis.avg_latency_ms}ms)`
              : "Completed gateway + provider"
          }
          icon={Clock}
        />
      </div>

      {/* 8 Interactive Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <ChartCard title="1. Requests Over Time" isEmpty={charts.requests_over_time.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={charts.requests_over_time}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area type="monotone" dataKey="requests" stroke="#10B981" fill="#10B98133" isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="2. Input vs Output Token Consumption" isEmpty={charts.tokens_over_time.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.tokens_over_time}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="input_tokens" name="Input Tokens" fill="#0EA5E9" isAnimationActive={false} />
              <Bar dataKey="output_tokens" name="Output Tokens" fill="#10B981" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="3. Estimated Cost Over Time (USD)" isEmpty={charts.cost_over_time.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={charts.cost_over_time}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area type="monotone" dataKey="cost_usd" name="Cost (USD)" stroke="#F59E0B" fill="#F59E0B33" isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="4. Model Usage Distribution" isEmpty={charts.model_distribution.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie
                data={charts.model_distribution}
                dataKey="requests"
                nameKey="model"
                cx="50%"
                cy="50%"
                outerRadius={72}
                isAnimationActive={false}
                label={({ name, value }) => `${name}: ${value}`}
              >
                {charts.model_distribution.map((_, idx) => (
                  <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="5. Budget Consumption by Program (USD)" isEmpty={charts.budget_consumption.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.budget_consumption}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="program" tick={{ fontSize: 10 }} interval={0} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="consumed_usd" name="Consumed" fill="#10B981" isAnimationActive={false} />
              <Bar dataKey="available_usd" name="Available" fill="#94A3B8" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="6. Top Consumers (USD)" isEmpty={charts.top_consumers.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.top_consumers} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis type="number" tick={{ fontSize: 11 }} />
              <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="cost_usd" name="Spend (USD)" fill="#0EA5E9" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="7. Success vs Failure Distribution" isEmpty={charts.status_distribution.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie
                data={charts.status_distribution}
                dataKey="count"
                nameKey="status"
                cx="50%"
                cy="50%"
                outerRadius={72}
                isAnimationActive={false}
                label={({ name, value }) => `${name}: ${value}`}
              >
                {charts.status_distribution.map((_, idx) => (
                  <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="8. Participant Activity Status" isEmpty={charts.participant_activity.length === 0}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={charts.participant_activity}>
              <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
              <XAxis dataKey="status" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" name="Participants" fill="#8B5CF6" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>
    </div>
  );
}

function ChartCard({ title, isEmpty, children }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <h2 className="mb-3 text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</h2>
      {isEmpty ? (
        <EmptyState
          title="No data for this period"
          description="Send a gateway request or adjust your filters to populate this chart."
        />
      ) : (
        children
      )}
    </div>
  );
}
