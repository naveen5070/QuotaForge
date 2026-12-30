import React from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { DashboardLayout } from "./layouts/DashboardLayout";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { AcceptInvitationPage } from "./pages/AcceptInvitationPage";
import { DevInboxPage } from "./pages/DevInboxPage";
import { AccountSettingsPage } from "./pages/AccountSettingsPage";
import { AdminOverview } from "./pages/admin/AdminOverview";
import { AdminOnboarding } from "./pages/admin/AdminOnboarding";
import { AdminInvitations } from "./pages/admin/AdminInvitations";
import { AdminPrograms } from "./pages/admin/AdminPrograms";
import { AdminParticipants } from "./pages/admin/AdminParticipants";
import { AdminApiKeys } from "./pages/admin/AdminApiKeys";
import { AdminRequests } from "./pages/admin/AdminRequests";
import { AdminSimulator } from "./pages/admin/AdminSimulator";
import { AdminModels } from "./pages/admin/AdminModels";
import { AdminAuditLogs, AdminSettings } from "./pages/admin/AdminAuditAndSettings";
import { ParticipantOverview } from "./pages/participant/ParticipantOverview";
import { ParticipantApiKeys } from "./pages/participant/ParticipantApiKeys";
import { ParticipantPlayground } from "./pages/participant/ParticipantPlayground";
import { ParticipantDocs, ParticipantUsage } from "./pages/participant/ParticipantDocs";
import { LoadingState } from "./components/UiPrimitives";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function BackendOfflineBanner() {
  const { backendOffline, refreshMe } = useAuth();
  if (!backendOffline) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-center gap-3 bg-rose-600 px-4 py-2 text-xs font-medium text-white"
    >
      <span>
        Cannot reach the QuotaForge API server. Make sure the backend is running on localhost:8000.
      </span>
      <button
        onClick={refreshMe}
        className="rounded border border-white/50 bg-white/10 px-2.5 py-0.5 font-semibold hover:bg-white/20"
      >
        Retry
      </button>
    </div>
  );
}

function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 text-center dark:bg-slate-950">
      <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-600">404</p>
        <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">Page not found</h1>
        <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
          The page you requested does not exist or may have moved.
        </p>
        <div className="mt-6 flex items-center justify-center gap-3">
          <Link
            to="/"
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700"
          >
            Back to Home
          </Link>
          <Link
            to="/login"
            className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200"
          >
            Sign in
          </Link>
        </div>
      </div>
    </div>
  );
}

function ProtectedRoute({ role, children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState message="Checking session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) {
    const dest = user.role === "admin" ? "/admin" : "/participant";
    return (
      <Navigate
        to={dest}
        replace
        state={{ accessDeniedNotice: `Redirected to your workspace (${user.role}) because your account does not have ${role} access.` }}
      />
    );
  }
  return children;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/accept-invitation" element={<AcceptInvitationPage />} />
      <Route path="/dev-inbox" element={<DevInboxPage />} />

      <Route
        path="/admin"
        element={
          <ProtectedRoute role="admin">
            <DashboardLayout role="admin" />
          </ProtectedRoute>
        }
      >
        <Route index element={<AdminOverview />} />
        <Route path="onboarding" element={<AdminOnboarding />} />
        <Route path="programs" element={<AdminPrograms />} />
        <Route path="participants" element={<AdminParticipants />} />
        <Route path="invitations" element={<AdminInvitations />} />
        <Route path="api-keys" element={<AdminApiKeys />} />
        <Route path="usage" element={<AdminOverview />} />
        <Route path="requests" element={<AdminRequests />} />
        <Route path="simulator" element={<AdminSimulator />} />
        <Route path="models" element={<AdminModels />} />
        <Route path="audit" element={<AdminAuditLogs />} />
        <Route path="settings" element={<AdminSettings />} />
        <Route path="account" element={<AccountSettingsPage />} />
      </Route>

      <Route
        path="/participant"
        element={
          <ProtectedRoute role="participant">
            <DashboardLayout role="participant" />
          </ProtectedRoute>
        }
      >
        <Route index element={<ParticipantOverview />} />
        <Route path="api-keys" element={<ParticipantApiKeys />} />
        <Route path="usage" element={<ParticipantUsage />} />
        <Route path="playground" element={<ParticipantPlayground />} />
        <Route path="docs" element={<ParticipantDocs />} />
        <Route path="account" element={<AccountSettingsPage />} />
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <BackendOfflineBanner />
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
