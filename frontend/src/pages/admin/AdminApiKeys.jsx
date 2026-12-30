import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Copy, KeyRound, Plus, RefreshCw } from "lucide-react";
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

export function AdminApiKeys() {
  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [onceKey, setOnceKey] = useState("");
  const [participantId, setParticipantId] = useState("");
  const [keyName, setKeyName] = useState("Organizer Issued Key");
  const [confirmAction, setConfirmAction] = useState(null);
  const [actionErr, setActionErr] = useState("");
  const [search, setSearch] = useState("");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-api-keys"],
    queryFn: () => apiFetch("/api/admin/api-keys"),
  });

  const { data: participantsData } = useQuery({
    queryKey: ["admin-participants-all"],
    queryFn: () => apiFetch("/api/admin/participants?page_size=100"),
  });

  const createMut = useMutation({
    mutationFn: (payload) =>
      apiFetch("/api/admin/api-keys", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["admin-api-keys"] });
      setOnceKey(res.plaintext_key);
    },
  });

  const revokeMut = useMutation({
    mutationFn: (id) => apiFetch(`/api/admin/api-keys/${id}/revoke`, { method: "POST" }),
    onSuccess: () => {
      setConfirmAction(null);
      setActionErr("");
      qc.invalidateQueries({ queryKey: ["admin-api-keys"] });
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionErr(err.message || "Failed to revoke API key.");
    },
  });

  const rotateMut = useMutation({
    mutationFn: (id) => apiFetch(`/api/admin/api-keys/${id}/rotate`, { method: "POST" }),
    onSuccess: (res) => {
      setConfirmAction(null);
      setActionErr("");
      qc.invalidateQueries({ queryKey: ["admin-api-keys"] });
      setOnceKey(res.plaintext_key);
      setCreateOpen(true);
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionErr(err.message || "Failed to rotate API key.");
    },
  });

  if (isLoading) return <LoadingState message="Loading API keys..." />;
  if (error) return <ErrorState message={error.message} onRetry={refetch} />;

  const allKeys = data?.items || [];
  const keys = search.trim()
    ? allKeys.filter((k) => {
        const q = search.trim().toLowerCase();
        return (
          k.name?.toLowerCase().includes(q) ||
          k.masked_key?.toLowerCase().includes(q) ||
          k.participant_name?.toLowerCase().includes(q)
        );
      })
    : allKeys;
  const participants = participantsData?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">API Keys</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Plaintext secrets are displayed only once at creation. Only cryptographic hashes are stored.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setOnceKey("");
            setParticipantId(String(participants[0]?.id || ""));
            setCreateOpen(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
        >
          <Plus className="h-4 w-4" />
          Generate Key
        </button>
      </div>

      <InlineAlert type="error" message={actionErr} onDismiss={() => setActionErr("")} />

      {allKeys.length > 0 && (
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search keys by name, participant, or prefix..."
          aria-label="Search API keys"
          className="w-full max-w-sm rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
        />
      )}

      {keys.length === 0 ? (
        <EmptyState
          title="No API keys found"
          description={
            participants.length === 0
              ? "Add or invite participants first, then issue scoped API keys."
              : "Generate a participant API key to start making gateway requests."
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">Key Name</th>
              <th className="px-4 py-3 font-medium">Masked Identifier</th>
              <th className="px-4 py-3 font-medium">Participant</th>
              <th className="px-4 py-3 font-medium">Program</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Last Used</th>
              <th className="px-4 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {keys.map((k) => (
              <tr key={k.id}>
                <td className="px-4 py-3 font-medium flex items-center gap-1.5">
                  <KeyRound className="h-3.5 w-3.5 text-slate-400" />
                  {k.name}
                </td>
                <td className="px-4 py-3 font-mono">{k.masked_key}</td>
                <td className="px-4 py-3">{k.participant_name}</td>
                <td className="px-4 py-3 text-slate-500">{k.program_name}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={k.status} />
                </td>
                <td className="px-4 py-3 text-slate-500">
                  {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                </td>
                <td className="px-4 py-3 text-right space-x-1.5">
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
            ? "The existing key stops working immediately and a new key is generated. Consumed credits are preserved."
            : "This key will immediately stop working and cannot be reactivated."
        }
        confirmLabel={confirmAction?.type === "rotate" ? "Rotate Key" : "Revoke Key"}
        destructive={confirmAction?.type === "revoke"}
        busy={rotateMut.isPending || revokeMut.isPending}
      />

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title={onceKey ? "Copy Your New API Key" : "Generate Participant API Key"}
      >
        {onceKey ? (
          <div className="space-y-3 text-xs">
            <div className="rounded border border-amber-200 bg-amber-50 p-3 text-amber-900">
              Save this secret now. For security, QuotaForge does not store plaintext keys and cannot display it again.
            </div>
            <div className="flex items-center justify-between rounded border border-slate-300 bg-slate-50 p-2.5 font-mono dark:border-slate-700 dark:bg-slate-950">
              <span className="break-all">{onceKey}</span>
              <button
                onClick={() => navigator.clipboard.writeText(onceKey)}
                className="ml-2 shrink-0 rounded p-1 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                <Copy className="h-4 w-4" />
              </button>
            </div>
            <button
              onClick={() => setCreateOpen(false)}
              className="w-full rounded bg-emerald-600 py-2 font-semibold text-white"
            >
              Done
            </button>
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate({ participant_id: Number(participantId), name: keyName });
            }}
            className="space-y-3 text-xs"
          >
            <div>
              <label className="font-medium">Participant</label>
              <select
                required
                value={participantId}
                onChange={(e) => setParticipantId(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              >
                {participants.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.email})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="font-medium">Key Label</label>
              <input
                required
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded border border-slate-300 px-3 py-1.5"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="rounded bg-emerald-600 px-4 py-1.5 font-semibold text-white"
              >
                Generate
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
