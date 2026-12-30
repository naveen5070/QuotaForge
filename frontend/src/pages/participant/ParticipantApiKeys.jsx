import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, Copy, KeyRound, Plus, RefreshCw } from "lucide-react";
import { apiFetch } from "../../services/api";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  InlineAlert,
  LoadingState,
  Modal,
  StatusBadge,
} from "../../components/UiPrimitives";

export function ParticipantApiKeys() {
  const qc = useQueryClient();
  const [name, setName] = useState("My Hackathon Key");
  const [onceKey, setOnceKey] = useState("");
  const [copied, setCopied] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [confirmAction, setConfirmAction] = useState(null); // { type: 'revoke'|'rotate', key }
  const [actionError, setActionError] = useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["participant-keys"],
    queryFn: () => apiFetch("/api/participant/api-keys"),
  });

  const createMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/participant/api-keys", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res) => {
      setActionError("");
      qc.invalidateQueries({ queryKey: ["participant-keys"] });
      qc.invalidateQueries({ queryKey: ["participant-overview"] });
      // QF-P2-14: Never persist plaintext API keys in sessionStorage/localStorage
      setOnceKey(res.plaintext_key);
      setCopied(false);
    },
    onError: (err) => setActionError(err.message || "Failed to generate API key."),
  });

  const rotateMut = useMutation({
    mutationFn: (id) => apiFetch(`/api/participant/api-keys/${id}/rotate`, { method: "POST" }),
    onSuccess: (res) => {
      setConfirmAction(null);
      setActionError("");
      qc.invalidateQueries({ queryKey: ["participant-keys"] });
      setOnceKey(res.plaintext_key);
      setCopied(false);
      setModalOpen(true);
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionError(err.message || "Failed to rotate API key.");
    },
  });

  const revokeMut = useMutation({
    mutationFn: (id) => apiFetch(`/api/participant/api-keys/${id}/revoke`, { method: "POST" }),
    onSuccess: () => {
      setConfirmAction(null);
      setActionError("");
      qc.invalidateQueries({ queryKey: ["participant-keys"] });
      qc.invalidateQueries({ queryKey: ["participant-overview"] });
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionError(err.message || "Failed to revoke API key.");
    },
  });

  if (isLoading) return <LoadingState message="Loading your API keys..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const items = data?.items || [];

  const handleCopyOnceKey = async () => {
    await navigator.clipboard?.writeText(onceKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">My API Keys</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Generate, rotate, or revoke your personal gateway keys. Rotation preserves your consumed balance.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setOnceKey("");
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
        >
          <Plus className="h-4 w-4" />
          Generate API Key
        </button>
      </div>

      <InlineAlert type="error" message={actionError} onDismiss={() => setActionError("")} />

      {items.length === 0 ? (
        <EmptyState
          title="No API keys yet"
          description="Generate your first scoped key to call the gateway or test requests in the Playground."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full min-w-[600px] text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Key Identifier</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Expires At</th>
                <th className="px-4 py-3 font-medium">Last Used</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((k) => (
                <tr key={k.id}>
                  <td className="px-4 py-3 font-medium">
                    <span className="inline-flex items-center gap-1.5">
                      <KeyRound className="h-3.5 w-3.5 text-slate-400" />
                      {k.name}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono">{k.masked_key}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={k.status} />
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                    {k.expires_at ? new Date(k.expires_at).toLocaleDateString() : "No expiry"}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                    {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                  </td>
                  <td className="space-x-1.5 whitespace-nowrap px-4 py-3 text-right">
                    {k.status === "active" && (
                      <>
                        <button
                          type="button"
                          onClick={() => setConfirmAction({ type: "rotate", key: k })}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700"
                        >
                          <RefreshCw className="h-3 w-3" />
                          Rotate
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmAction({ type: "revoke", key: k })}
                          className="inline-flex items-center gap-1 rounded border border-rose-300 px-2 py-1 text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300"
                        >
                          <Ban className="h-3 w-3" />
                          Revoke
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setOnceKey("");
        }}
        title={onceKey ? "API Key Created — Copy Now" : "Create New API Key"}
      >
        {onceKey ? (
          <div className="space-y-3 text-xs">
            <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
              This secret is shown only once and is not stored in browser storage. Copy it now and store it in your environment variables.
            </div>
            <div className="flex items-center justify-between rounded border border-slate-300 bg-slate-50 p-2.5 font-mono dark:border-slate-700 dark:bg-slate-950">
              <span className="break-all">{onceKey}</span>
              <button
                type="button"
                onClick={handleCopyOnceKey}
                aria-label="Copy API key"
                className="ml-2 shrink-0 rounded p-1 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                {copied ? <Check className="h-4 w-4 text-emerald-600" /> : <Copy className="h-4 w-4" />}
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                setModalOpen(false);
                setOnceKey("");
              }}
              className="w-full rounded bg-emerald-600 py-2 font-semibold text-white hover:bg-emerald-700"
            >
              Done
            </button>
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate({ name });
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label htmlFor="qf-new-key-label" className="font-medium">
                Key Label
              </label>
              <input
                id="qf-new-key-label"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <InlineAlert type="error" message={createMut.error?.message} />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                {createMut.isPending ? "Generating..." : "Generate Key"}
              </button>
            </div>
          </form>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmAction)}
        onClose={() => setConfirmAction(null)}
        onConfirm={() => {
          if (!confirmAction) return;
          if (confirmAction.type === "rotate") {
            rotateMut.mutate(confirmAction.key.id);
          } else {
            revokeMut.mutate(confirmAction.key.id);
          }
        }}
        title={
          confirmAction?.type === "rotate"
            ? `Rotate '${confirmAction.key.name}'?`
            : `Revoke '${confirmAction?.key?.name || ""}'?`
        }
        message={
          confirmAction?.type === "rotate"
            ? "Your existing key will stop working immediately and a new one-time key will be issued. Consumed credits are preserved."
            : "This key will immediately stop working for all API requests and cannot be reactivated."
        }
        confirmLabel={confirmAction?.type === "rotate" ? "Rotate Key" : "Revoke Key"}
        destructive={confirmAction?.type === "revoke"}
        busy={rotateMut.isPending || revokeMut.isPending}
      />
    </div>
  );
}
