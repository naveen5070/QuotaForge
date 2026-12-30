import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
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

function ProtectedRoute({ role, children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState message="Checking session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) {
    return <Navigate to={user.role === "admin" ? "/admin" : "/participant"} replace />;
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

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
