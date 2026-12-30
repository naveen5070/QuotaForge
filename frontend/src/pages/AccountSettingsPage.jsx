import React, { useEffect, useState } from "react";
import { KeyRound, Laptop, LogOut, UserCheck } from "lucide-react";
import { apiFetch } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function AccountSettingsPage() {
  const { user, refreshMe } = useAuth();
  const [name, setName] = useState(user?.name || "");
  const [budgetAlerts, setBudgetAlerts] = useState(
    user?.notification_prefs?.budget_warnings ?? user?.notification_prefs?.budget_alerts ?? true
  );
  const [sessions, setSessions] = useState([]);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [resending, setResending] = useState(false);

  const loadSessions = async () => {
    try {
      const data = await apiFetch("/api/auth/sessions");
      setSessions(data.items || data.sessions || []);
    } catch (err) {
      setError(err.message || "Failed to load active sessions.");
    }
  };

  useEffect(() => {
    setName(user?.name || "");
    setBudgetAlerts(
      user?.notification_prefs?.budget_warnings ?? user?.notification_prefs?.budget_alerts ?? true
    );
    loadSessions();
  }, [user]);

  const handleResendVerification = async () => {
    setError("");
    setMessage("");
    setResending(true);
    try {
      await apiFetch("/api/auth/resend-verification", { method: "POST" });
      setMessage("Verification email sent. Check your inbox (or local dev inbox if enabled).");
    } catch (err) {
      setError(err.message || "Could not resend verification email.");
    } finally {
      setResending(false);
    }
  };

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await apiFetch("/api/auth/profile", {
        method: "PATCH",
        body: JSON.stringify({
          name,
          notification_prefs: { budget_warnings: budgetAlerts, budget_alerts: budgetAlerts },
        }),
      });
      await refreshMe();
      setMessage("Profile updated.");
    } catch (err) {
      setError(err.message || "Failed to update profile.");
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setMessage("Password changed and other sessions revoked.");
      await loadSessions();
    } catch (err) {
      setError(err.message || "Failed to change password.");
    }
  };

  const handleRevokeOthers = async () => {
    setError("");
    setMessage("");
    try {
      const res = await apiFetch("/api/auth/sessions/revoke-others", { method: "POST" });
      setMessage(`Signed out ${res.revoked_count} other session(s).`);
      await loadSessions();
    } catch (err) {
      setError(err.message || "Failed to sign out other sessions.");
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900 dark:text-white">Account Settings</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Manage your profile, organization membership, password, and active sessions.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {message}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <form
          onSubmit={handleProfileSave}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center gap-2 font-semibold">
            <UserCheck className="h-4 w-4 text-emerald-600" />
            <span>Personal Profile</span>
          </div>
          <div>
            <label className="block text-xs font-medium">Full name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div className="text-xs text-slate-500 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span>
                Email: <strong>{user?.email}</strong> ({user?.email_verified ? "Verified" : "Unverified"})
              </span>
              {!user?.email_verified && (
                <button
                  type="button"
                  onClick={handleResendVerification}
                  disabled={resending}
                  className="font-medium text-emerald-600 hover:underline disabled:opacity-50"
                >
                  {resending ? "Sending..." : "Resend verification email"}
                </button>
              )}
            </div>
            <div>
              Organization: <strong>{user?.organization?.name || "Default"}</strong> (
              {user?.organization?.membership_role || user?.role})
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={budgetAlerts}
              onChange={(e) => setBudgetAlerts(e.target.checked)}
            />
            Receive budget threshold alerts
          </label>
          <button
            type="submit"
            className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
          >
            Save profile
          </button>
        </form>

        <form
          onSubmit={handlePasswordChange}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center gap-2 font-semibold">
            <KeyRound className="h-4 w-4 text-emerald-600" />
            <span>Change Password</span>
          </div>
          <div>
            <label className="block text-xs font-medium">Current password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">New password</label>
            <input
              type="password"
              required
              minLength={10}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">Confirm new password</label>
            <input
              type="password"
              required
              minLength={10}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <button
            type="submit"
            className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
          >
            Update password
          </button>
        </form>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold">
            <Laptop className="h-4 w-4 text-emerald-600" />
            <span>Active Sessions ({sessions.length})</span>
          </div>
          <button
            type="button"
            onClick={handleRevokeOthers}
            className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:border-rose-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out of other sessions
          </button>
        </div>
        <div className="mt-4 divide-y divide-slate-200 text-xs dark:divide-slate-800">
          {sessions.map((s) => (
            <div key={s.id} className="flex items-center justify-between py-2.5">
              <div>
                <div className="font-medium">
                  {s.user_agent || "Browser session"}{" "}
                  {s.is_current && (
                    <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                      Current
                    </span>
                  )}
                </div>
                <div className="text-slate-500">
                  IP: {s.ip_address || "local"} • Created: {new Date(s.created_at).toLocaleString()}
                </div>
              </div>
              <span className="text-slate-400">
                Expires {new Date(s.expires_at).toLocaleDateString()}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
