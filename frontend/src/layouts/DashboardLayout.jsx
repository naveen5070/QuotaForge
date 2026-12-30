import React, { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
  Building2,
  Calculator,
  Cpu,
  FileSearch,
  FolderKanban,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MailPlus,
  Menu,
  Moon,
  Rocket,
  Settings,
  ShieldCheck,
  Sun,
  Terminal,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { Logo } from "../components/Logo";
import { InlineAlert } from "../components/UiPrimitives";
import { useAuth } from "../hooks/useAuth";

const ADMIN_NAV = [
  { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/admin/onboarding", label: "Onboarding", icon: Rocket },
  { to: "/admin/programs", label: "Programs", icon: FolderKanban },
  { to: "/admin/participants", label: "Participants", icon: Users },
  { to: "/admin/invitations", label: "Invitations", icon: MailPlus },
  { to: "/admin/api-keys", label: "API Keys", icon: KeyRound },
  { to: "/admin/usage", label: "Usage", icon: BarChart3 },
  { to: "/admin/requests", label: "Request Logs", icon: Activity },
  { to: "/admin/simulator", label: "Budget Simulator", icon: Calculator },
  { to: "/admin/models", label: "Models and Pricing", icon: Cpu },
  { to: "/admin/audit", label: "Audit Logs", icon: FileSearch },
  { to: "/admin/settings", label: "Settings", icon: Settings },
  { to: "/admin/account", label: "Account", icon: UserCog },
];

const PARTICIPANT_NAV = [
  { to: "/participant", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/participant/api-keys", label: "API Keys", icon: KeyRound },
  { to: "/participant/usage", label: "Usage", icon: BarChart3 },
  { to: "/participant/playground", label: "Playground", icon: Terminal },
  { to: "/participant/docs", label: "Documentation", icon: BookOpen },
  { to: "/participant/account", label: "Account", icon: UserCog },
];

function formatRoleLabel(role, membershipRole) {
  if (role === "admin") {
    if (membershipRole === "owner") return "Owner";
    return "Administrator";
  }
  return "Participant";
}

function SidebarContent({
  role,
  user,
  navItems,
  isDemoOrg,
  isDemoMode,
  switching,
  darkMode,
  onCloseMobile,
  onSwitchDemoRole,
  onSwitchOrg,
  onToggleDark,
  onLogout,
}) {
  const org = user?.organization;
  const memberships = user?.memberships || [];
  const roleLabel = formatRoleLabel(role, org?.membership_role);

  return (
    <div className="flex h-full flex-col bg-navy-900 text-slate-200">
      <div className="flex h-14 items-center justify-between border-b border-slate-800 px-4">
        <NavLink to="/" className="flex items-center gap-2.5" aria-label="QuotaForge home">
          <Logo className="h-7 w-7" />
          <span className="text-sm font-semibold tracking-tight text-white">QuotaForge</span>
        </NavLink>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="space-y-2 px-3 pt-3">
        <div className="rounded-md border border-slate-800 bg-navy-800/70 px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-emerald-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>{roleLabel}</span>
          </div>
          <div className="mt-0.5 truncate text-xs font-medium text-white">{user?.name}</div>
          <div className="truncate text-[11px] text-slate-400">{user?.email}</div>
          {org && (
            <div className="mt-2 flex items-center gap-1.5 border-t border-slate-700/80 pt-1.5 text-[11px] text-slate-300">
              <Building2 className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="truncate font-medium">{org.name}</span>
            </div>
          )}
        </div>

        {memberships.length > 1 && (
          <div>
            <label htmlFor="qf-org-switcher" className="block text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Active Organization
            </label>
            <select
              id="qf-org-switcher"
              value={org?.id || ""}
              onChange={(e) => onSwitchOrg(Number(e.target.value))}
              className="mt-1 w-full rounded-md border border-slate-700 bg-navy-800 px-2 py-1.5 text-xs text-slate-100"
            >
              {memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>
                  {m.name} ({m.role})
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-emerald-500/15 text-emerald-400"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="space-y-2 border-t border-slate-800 p-3">
        {isDemoMode && isDemoOrg && (
          <button
            type="button"
            onClick={onSwitchDemoRole}
            disabled={switching}
            className="w-full rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
          >
            {switching
              ? "Switching..."
              : role === "admin"
              ? "Switch to Participant Demo"
              : "Switch to Admin Demo"}
          </button>
        )}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleDark}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800"
          >
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            {darkMode ? "Light" : "Dark"}
          </button>
          <button
            type="button"
            onClick={onLogout}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800 hover:text-rose-300"
          >
            <LogOut className="h-3.5 w-3.5" />
            {isDemoOrg ? "Exit Demo" : "Sign out"}
          </button>
        </div>
      </div>
    </div>
  );
}

export function DashboardLayout({ role }) {
  const {
    user,
    isDemoMode,
    devInboxEnabled,
    demoLogin,
    switchOrganization,
    logout,
    darkMode,
    setDarkMode,
  } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [switchError, setSwitchError] = useState("");
  const [dismissNotice, setDismissNotice] = useState(false);

  const navItems = role === "admin" ? ADMIN_NAV : PARTICIPANT_NAV;
  const org = user?.organization;
  const isDemoOrg = Boolean(org?.is_demo);
  const orgMode = org?.operating_mode || "simulated";
  const accessNotice = !dismissNotice ? location.state?.accessDeniedNotice : "";

  const handleSwitchDemoRole = async () => {
    setSwitching(true);
    setSwitchError("");
    try {
      const nextRole = role === "admin" ? "participant" : "admin";
      await demoLogin(nextRole);
      navigate(nextRole === "admin" ? "/admin" : "/participant");
    } catch (err) {
      setSwitchError(err.message || "Unable to switch demo role.");
    } finally {
      setSwitching(false);
    }
  };

  const handleSwitchOrg = async (orgId) => {
    setSwitchError("");
    try {
      const nextUser = await switchOrganization(orgId);
      navigate(nextUser.role === "admin" ? "/admin" : "/participant");
    } catch (err) {
      setSwitchError(err.message || "Unable to switch organization.");
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  const sidebarProps = {
    role,
    user,
    navItems,
    isDemoOrg,
    isDemoMode,
    switching,
    darkMode,
    onCloseMobile: () => setMobileOpen(false),
    onSwitchDemoRole: handleSwitchDemoRole,
    onSwitchOrg: handleSwitchOrg,
    onToggleDark: () => setDarkMode(!darkMode),
    onLogout: handleLogout,
  };

  const modeBadgeText = isDemoOrg
    ? "Public Demo"
    : orgMode === "live"
    ? "Live Provider"
    : "Simulation";

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      <aside className="hidden w-60 shrink-0 lg:block">
        <div className="sticky top-0 h-screen">
          <SidebarContent {...sidebarProps} />
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="w-64">
            <SidebarContent {...sidebarProps} />
          </div>
          <div className="flex-1 bg-slate-950/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {isDemoOrg ? (
          <div className="border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs font-medium text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
            PUBLIC DEMO ORGANIZATION — Uses a deterministic simulated provider and synthetic historical data. No external API credits are consumed.
          </div>
        ) : orgMode === "simulated" ? (
          <div className="border-b border-teal-200 bg-teal-50 px-4 py-1.5 text-xs font-medium text-teal-900 dark:border-teal-900/60 dark:bg-teal-950/40 dark:text-teal-200">
            SIMULATION MODE ({org?.name}) — Your organization uses its own isolated records with the simulated provider. No real AI provider charges apply.
          </div>
        ) : null}

        {user && !user.email_verified && !isDemoOrg && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-200 bg-sky-50 px-4 py-1.5 text-xs text-sky-900 dark:border-sky-900/60 dark:bg-sky-950/40 dark:text-sky-200">
            <span>Please verify your email address ({user.email}) to secure your account.</span>
            {devInboxEnabled && (
              <NavLink to="/dev-inbox" className="inline-flex items-center gap-1 font-semibold underline">
                <Inbox className="h-3.5 w-3.5" />
                Open local test inbox
              </NavLink>
            )}
          </div>
        )}

        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 dark:border-slate-800 dark:bg-slate-900 lg:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0 truncate text-sm font-medium text-slate-700 dark:text-slate-200">
              <span>{role === "admin" ? "Organizer Console" : "Participant Workspace"}</span>
              {org?.name && (
                <span className="hidden text-slate-400 sm:inline"> · {org.name}</span>
              )}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2 text-xs">
            <span
              className={`rounded-full border px-2.5 py-0.5 font-semibold ${
                orgMode === "live" && !isDemoOrg
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300"
                  : isDemoOrg
                  ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300"
                  : "border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-300"
              }`}
            >
              {modeBadgeText}
            </span>
          </div>
        </header>

        <main className="flex-1 space-y-4 p-4 lg:p-6">
          {switchError && (
            <InlineAlert type="error" message={switchError} onDismiss={() => setSwitchError("")} />
          )}
          {accessNotice && (
            <InlineAlert
              type="warning"
              message={accessNotice}
              onDismiss={() => setDismissNotice(true)}
            />
          )}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
