import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, RotateCcw } from "lucide-react";
import { apiFetch } from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  InlineAlert,
  LoadingState,
} from "../../components/UiPrimitives";

export function AdminAuditLogs() {
  const [page, setPage] = useState(1);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-audit", page],
    queryFn: () => apiFetch(`/api/admin/audit-logs?page=${page}&page_size=25`),
  });

  if (isLoading) return <LoadingState message="Loading audit trail..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const items = data?.items || [];
  const total = data?.total || 0;
  const totalPages = Math.max(1, Math.ceil(total / 25));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Administrative Audit Logs</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Immutable security and governance events with automatic secret redaction.
        </p>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="No audit events recorded yet"
          description="Actions such as registrations, program changes, key management, and budget adjustments appear here."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="px-4 py-3 font-medium">Actor</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Target</th>
                <th className="px-4 py-3 font-medium">Metadata</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                    {new Date(e.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 uppercase">{e.actor_role}</td>
                  <td className="px-4 py-3 font-mono font-medium">{e.action}</td>
                  <td className="px-4 py-3">
                    {e.target_type} #{e.target_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                    {JSON.stringify(e.metadata)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Total: {total} events · Page {page} of {totalPages}
        </span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Previous
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

export function AdminSettings() {
  const qc = useQueryClient();
  const { refreshMe, demoLogin } = useAuth();
  const [deltaUsd, setDeltaUsd] = useState("");
  const [reason, setReason] = useState("");
  const [resetMsg, setResetMsg] = useState("");
  const [orgMsg, setOrgMsg] = useState("");
  const [orgErr, setOrgErr] = useState("");
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);

  const [orgName, setOrgName] = useState("");
  const [intendedUse, setIntendedUse] = useState("");
  const [geminiKey, setGeminiKey] = useState("");
  const [provMsg, setProvMsg] = useState("");
  const [provErr, setProvErr] = useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-settings"],
    queryFn: () => apiFetch("/api/admin/settings"),
  });

  const { data: onboarding } = useQuery({
    queryKey: ["admin-onboarding"],
    queryFn: () => apiFetch("/api/admin/onboarding"),
  });

  useEffect(() => {
    if (data?.organization?.name) setOrgName(data.organization.name);
    if (onboarding?.organization?.intended_use) setIntendedUse(onboarding.organization.intended_use);
  }, [data, onboarding]);

  const orgMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/settings/org-budget", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setOrgErr("");
      setOrgMsg(`Budget updated. Available: $${res.available_usd}.`);
      setDeltaUsd("");
      setReason("");
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
      qc.invalidateQueries({ queryKey: ["admin-overview"] });
    },
    onError: (err) => {
      setOrgMsg("");
      setOrgErr(err.message || "Failed to adjust organization budget.");
    },
  });

  const profileMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/onboarding/profile", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: async () => {
      setOrgErr("");
      setOrgMsg("Organization profile saved.");
      await refreshMe();
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
    },
    onError: (err) => {
      setOrgMsg("");
      setOrgErr(err.message || "Failed to save organization profile.");
    },
  });

  const saveKeyMut = useMutation({
    mutationFn: (apiKey) =>
      apiFetch("/api/admin/onboarding/provider-credentials", {
        method: "POST",
        body: JSON.stringify({ provider: "gemini", api_key: apiKey }),
      }),
    onSuccess: () => {
      setProvErr("");
      setProvMsg("Organization Gemini API key encrypted and saved.");
      setGeminiKey("");
      qc.invalidateQueries({ queryKey: ["admin-onboarding"] });
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
    },
    onError: (err) => {
      setProvMsg("");
      setProvErr(err.message || "Unable to save Gemini credential.");
    },
  });

  const deleteKeyMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/admin/onboarding/provider-credentials/gemini", {
        method: "DELETE",
      }),
    onSuccess: () => {
      setProvErr("");
      setProvMsg("Stored organization Gemini key removed.");
      qc.invalidateQueries({ queryKey: ["admin-onboarding"] });
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
    },
    onError: (err) => {
      setProvMsg("");
      setProvErr(err.message || "Unable to remove Gemini credential.");
    },
  });

  const resetMut = useMutation({
    mutationFn: () => apiFetch("/api/admin/demo/reset", { method: "POST" }),
    onSuccess: async () => {
      setConfirmResetOpen(false);
      setResetMsg("Demo dataset restored to clean deterministic baseline.");
      try {
        // Re-establish demo admin session cookie since demo user rows are recreated
        await demoLogin("admin");
      } catch {
        // Ignore if session remains valid
      }
      qc.invalidateQueries();
    },
    onError: () => {
      setConfirmResetOpen(false);
    },
  });

  if (isLoading) return <LoadingState message="Loading settings..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const org = data?.organization;
  const isDemoOrg = Boolean(org?.is_demo);
  const provCred = onboarding?.provider_credential;

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Organization &amp; Gateway Settings</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Manage your organization profile, provider credentials, and isolated budget pools.
        </p>
      </div>

      <InlineAlert type="error" message={orgErr} onDismiss={() => setOrgErr("")} />
      <InlineAlert type="success" message={orgMsg} onDismiss={() => setOrgMsg("")} />

      <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-sm font-semibold">Workspace &amp; Runtime Status</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <span className="text-slate-500">Organization Mode</span>
            <p className="font-semibold uppercase text-emerald-600">
              {isDemoOrg ? "Public Demo (Simulated)" : org?.operating_mode === "live" ? "Live Provider" : "Simulation"}
            </p>
          </div>
          <div>
            <span className="text-slate-500">Rate Limiting</span>
            <p className="font-semibold">
              {data.rate_limit_backend === "redis" ? "Redis (distributed)" : "In-memory (single worker)"}
            </p>
          </div>
          <div>
            <span className="text-slate-500">Simulated Budget Pool</span>
            <p className="font-mono font-semibold">${org?.simulated_available_usd ?? org?.available_usd}</p>
          </div>
          <div>
            <span className="text-slate-500">Live Budget Pool</span>
            <p className="font-mono font-semibold">${org?.live_available_usd ?? "0.000000"}</p>
          </div>
        </div>
      </div>

      {!isDemoOrg && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            profileMut.mutate({
              organization_name: orgName.trim(),
              intended_use: intendedUse.trim() || "AI team & programs",
              expected_participants: onboarding?.organization?.expected_participants || 50,
              timezone: onboarding?.organization?.timezone || "UTC",
            });
          }}
          className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 className="text-sm font-semibold">Organization Profile</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="qf-org-name" className="font-medium">Organization name</label>
              <input
                id="qf-org-name"
                required
                minLength={2}
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label htmlFor="qf-intended-use" className="font-medium">Intended use</label>
              <input
                id="qf-intended-use"
                value={intendedUse}
                onChange={(e) => setIntendedUse(e.target.value)}
                placeholder="Hackathon, bootcamp, or internal AI team"
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={profileMut.isPending}
            className="rounded bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            {profileMut.isPending ? "Saving..." : "Save Organization Profile"}
          </button>
        </form>
      )}

      {!isDemoOrg && (
        <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-emerald-600" />
            <h2 className="text-sm font-semibold">Organization Gemini Credentials</h2>
          </div>
          <p className="text-slate-500">
            Keys are encrypted server-side and scoped strictly to your organization. QuotaForge never falls back to a shared host key.
          </p>
          <InlineAlert type="error" message={provErr} onDismiss={() => setProvErr("")} />
          <InlineAlert type="success" message={provMsg} onDismiss={() => setProvMsg("")} />
          {provCred?.configured ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-emerald-200 bg-emerald-50 p-3 dark:border-emerald-900 dark:bg-emerald-950/40">
              <span>
                Configured: <strong className="font-mono">{provCred.masked_key}</strong>{" "}
                ({provCred.is_verified ? "Verified" : "Unverified"})
              </span>
              <button
                type="button"
                onClick={() => deleteKeyMut.mutate()}
                disabled={deleteKeyMut.isPending}
                className="rounded border border-rose-300 bg-white px-2.5 py-1 font-medium text-rose-600 hover:bg-rose-50 dark:bg-slate-900"
              >
                Remove Key
              </button>
            </div>
          ) : (
            <p className="text-slate-500">No organization Gemini API key configured yet.</p>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              saveKeyMut.mutate(geminiKey.trim());
            }}
            className="flex flex-wrap gap-2"
          >
            <input
              type="password"
              required
              minLength={10}
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="Paste your organization Gemini API key to save or replace"
              className="min-w-[240px] flex-1 rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={saveKeyMut.isPending}
              className="rounded bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {saveKeyMut.isPending ? "Saving..." : "Save Encrypted Key"}
            </button>
          </form>
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          orgMut.mutate({ delta_usd: Number(deltaUsd), reason: reason.trim() });
        }}
        className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 className="text-sm font-semibold">
          Adjust Organization Budget ({org?.budget_pool === "live" ? "Live Pool" : "Simulated Pool"})
        </h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="qf-budget-delta" className="font-medium">Delta (USD)</label>
            <input
              id="qf-budget-delta"
              type="number"
              step="0.01"
              required
              placeholder="e.g. 25.00 or -5.00"
              value={deltaUsd}
              onChange={(e) => setDeltaUsd(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label htmlFor="qf-budget-reason" className="font-medium">Reason</label>
            <input
              id="qf-budget-reason"
              required
              minLength={2}
              placeholder="e.g. Hackathon allocation adjustment"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={orgMut.isPending}
          className="rounded bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
        >
          {orgMut.isPending ? "Applying..." : "Apply Organization Budget Adjustment"}
        </button>
      </form>

      {data.is_demo_mode && isDemoOrg && (
        <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-5 text-xs dark:border-amber-900 dark:bg-amber-950/30">
          <h2 className="text-sm font-semibold text-amber-900 dark:text-amber-200">
            Demo Mode Data Reset
          </h2>
          <p className="text-amber-800 dark:text-amber-300">
            Restores only the Public Demo Organization (3 programs, 50 synthetic participants, and 30-day usage history). Registered real organizations are never affected.
          </p>
          <InlineAlert type="error" message={resetMut.error?.message} />
          <InlineAlert type="success" message={resetMsg} onDismiss={() => setResetMsg("")} />
          <button
            type="button"
            onClick={() => setConfirmResetOpen(true)}
            disabled={resetMut.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-amber-600 px-4 py-2 font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {resetMut.isPending ? "Resetting..." : "Reset Demo Data"}
          </button>
        </div>
      )}

      <ConfirmDialog
        open={confirmResetOpen}
        onClose={() => setConfirmResetOpen(false)}
        onConfirm={() => resetMut.mutate()}
        title="Reset Public Demo Data?"
        message="This resets the synthetic demo organization's programs, participants, keys, and request history back to the initial seed state. Registered non-demo organizations are preserved."
        confirmLabel="Yes, reset demo data"
        busy={resetMut.isPending}
      />
    </div>
  );
}
