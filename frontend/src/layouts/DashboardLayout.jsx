import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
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

export function DashboardLayout({ role }) {
  const { user, isDemoMode, devInboxEnabled, demoLogin, logout, darkMode, setDarkMode } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [switching, setSwitching] = useState(false);

  const navItems = role === "admin" ? ADMIN_NAV : PARTICIPANT_NAV;

  const handleSwitchRole = async () => {
    setSwitching(true);
    try {
      const nextRole = role === "admin" ? "participant" : "admin";
      await demoLogin(nextRole);
      navigate(nextRole === "admin" ? "/admin" : "/participant");
    } finally {
      setSwitching(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  const SidebarContent = () => (
    <div className="flex h-full flex-col bg-navy-900 text-slate-200">
      <div className="flex h-14 items-center justify-between border-b border-slate-800 px-4">
        <NavLink to="/" className="flex items-center gap-2.5">
          <Logo className="h-7 w-7" />
          <span className="text-sm font-semibold tracking-tight text-white">QuotaForge</span>
        </NavLink>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="px-3 pt-3">
        <div className="rounded-md border border-slate-800 bg-navy-800/70 px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-emerald-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            {role === "admin" ? "Administrator" : "Participant"}
          </div>
          <div className="mt-0.5 truncate text-xs font-medium text-white">{user?.name}</div>
          <div className="truncate text-[11px] text-slate-400">{user?.email}</div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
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

      <div className="border-t border-slate-800 p-3 space-y-2">
        {isDemoMode && (
          <button
            onClick={handleSwitchRole}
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
            onClick={() => setDarkMode(!darkMode)}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800"
          >
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            {darkMode ? "Light" : "Dark"}
          </button>
          <button
            onClick={handleLogout}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800 hover:text-rose-300"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Desktop sidebar */}
      <aside className="hidden w-60 shrink-0 lg:block">
        <div className="sticky top-0 h-screen">
          <SidebarContent />
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="w-64">
            <SidebarContent />
          </div>
          <div className="flex-1 bg-slate-950/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {(isDemoMode || user?.organization?.is_demo) && (
          <div className="border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs font-medium text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
            DEMO MODE — Responses use a deterministic simulated provider and synthetic historical data. No external API credits are consumed.
          </div>
        )}

        {user && !user.email_verified && !user?.organization?.is_demo && (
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
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-medium text-slate-600 dark:text-slate-300">
              {role === "admin" ? "Organizer Console" : "Participant Workspace"}
            </span>
          </div>
          <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
            <span className="hidden sm:inline">
              Mode:{" "}
              <strong className="uppercase text-emerald-600 dark:text-emerald-400">
                {isDemoMode ? "Demo" : "Live"}
              </strong>
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
