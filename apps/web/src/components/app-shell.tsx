"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import {
  Briefcase,
  Building2,
  CheckSquare,
  Command,
  FileCheck2,
  FolderLock,
  GitCompare,
  History,
  LayoutDashboard,
  Menu,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  X,
} from "lucide-react";
import { api, DashboardSummary, getStoredRole, setAuthSession } from "@/lib/api-client";
import { CommandPalette } from "@/components/command-palette";
import { ToastBanner } from "@/components/toast-banner";

const NAV_GROUPS = [
  {
    label: "Command",
    items: [{ href: "/", label: "Overview", icon: LayoutDashboard, badgeKey: null }],
  },
  {
    label: "Onboarding Gates",
    items: [
      { href: "/onboard", label: "Client Onboarding", icon: Building2, badgeKey: null },
      { href: "/screening", label: "Applicant Screening", icon: UserCheck, badgeKey: null },
      { href: "/projects", label: "Projects & Staffing", icon: Briefcase, badgeKey: null },
    ],
  },
  {
    label: "Governance & Risk",
    items: [
      { href: "/policies", label: "Policy Studio", icon: FileCheck2, badgeKey: null },
      { href: "/reviews", label: "HITL Review Queue", icon: ShieldAlert, badgeKey: "pending_policy_reviews" as const },
      { href: "/impact", label: "Change Impact", icon: GitCompare, badgeKey: null },
      { href: "/waivers", label: "Waivers & Escalations", icon: Scale, badgeKey: "pending_waivers" as const },
      { href: "/audit", label: "Audit Ledger", icon: History, badgeKey: null },
    ],
  },
  {
    label: "Self-Service",
    items: [
      { href: "/checklist", label: "My Checklist", icon: CheckSquare, badgeKey: null },
      { href: "/evidence", label: "Evidence Vault", icon: FolderLock, badgeKey: null },
    ],
  },
];

const ROLE_DOT: Record<string, string> = {
  admin: "bg-indigo-400 shadow-[0_0_8px_#818cf8]",
  recruiter: "bg-sky-400 shadow-[0_0_8px_#38bdf8]",
  manager: "bg-emerald-400 shadow-[0_0_8px_#34d399]",
  compliance: "bg-amber-400 shadow-[0_0_8px_#fbbf24]",
  employee: "bg-violet-400 shadow-[0_0_8px_#a78bfa]",
};

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [role, setRole] = useState("admin");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    setRole(getStoredRole());
    const pendingToast = typeof window !== "undefined" ? window.sessionStorage.getItem("alignguard_role_toast") : null;
    if (pendingToast) {
      window.sessionStorage.removeItem("alignguard_role_toast");
      setToast(pendingToast);
      setTimeout(() => setToast(null), 2800);
    }
    void api
      .getSummary()
      .then((s) => {
        setSummary(s);
        setApiOnline(true);
      })
      .catch(() => setApiOnline(false));
  }, [pathname]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  async function handleRoleChange(nextRole: string) {
    try {
      const res = await api.login({
        user_id: `${nextRole}-user`,
        full_name: `${nextRole.toUpperCase()} User`,
        role: nextRole,
      });
      setAuthSession(res.access_token, nextRole);
      setRole(nextRole);
      window.sessionStorage.setItem("alignguard_role_toast", `Switched JWT session to ${nextRole.toUpperCase()}`);
      window.location.reload();
    } catch {
      setAuthSession(null, nextRole);
      setRole(nextRole);
      window.sessionStorage.setItem("alignguard_role_toast", `Switched role to ${nextRole.toUpperCase()}`);
      window.location.reload();
    }
  }

  async function handleQuickSweep() {
    try {
      const res = await api.runSweep();
      const alerts = Array.isArray(res.expiring_evidence_alerts) ? res.expiring_evidence_alerts.length : 0;
      const esc = Array.isArray(res.overdue_escalations) ? res.overdue_escalations.length : 0;
      setToast(`Monitoring sweep: ${alerts} expiry alert(s), ${esc} escalation(s).`);
      setTimeout(() => setToast(null), 3500);
    } catch {
      setToast("Sweep requires Manager, Compliance, or Admin role.");
      setTimeout(() => setToast(null), 3000);
    }
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between border-r border-white/10 bg-[#080b14]/90 backdrop-blur-xl text-slate-300">
      <div>
        <div className="flex items-center gap-3 border-b border-white/10 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 via-cyan-400 to-indigo-500 text-slate-950 shadow-[0_0_24px_rgba(52,211,153,0.35)]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <span className="block text-base font-extrabold tracking-tight text-white">AlignGuard</span>
            <span className="block text-[10px] font-bold uppercase tracking-widest text-emerald-400">
              Compliance OS
            </span>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="space-y-5 px-3 py-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <p className="px-3 text-[10px] font-bold uppercase tracking-widest text-slate-500">
                {group.label}
              </p>
              <ul className="mt-1.5 space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  const count = item.badgeKey && summary ? summary[item.badgeKey] : 0;
                  return (
                    <li key={item.href} className="relative">
                      <Link
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        className={`relative flex items-center justify-between rounded-xl px-3 py-2 text-[13px] font-medium transition-colors ${
                          active ? "text-white" : "text-slate-400 hover:bg-white/5 hover:text-slate-100"
                        }`}
                      >
                        {active && (
                          <motion.span
                            layoutId="active-nav-pill"
                            transition={{ type: "spring", stiffness: 380, damping: 32 }}
                            className="absolute inset-0 rounded-xl bg-gradient-to-r from-emerald-500/20 via-cyan-500/10 to-indigo-500/15 ring-1 ring-inset ring-emerald-400/30"
                          />
                        )}
                        <span className="relative z-10 flex items-center gap-2.5">
                          <Icon className={`h-4 w-4 shrink-0 ${active ? "text-emerald-400" : "text-slate-500"}`} />
                          <span>{item.label}</span>
                        </span>
                        {count > 0 && (
                          <span className="relative z-10 rounded-full bg-amber-400/20 px-2 py-0.5 text-[10px] font-bold text-amber-300 ring-1 ring-amber-400/30 tabular-nums">
                            {count}
                          </span>
                        )}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
      </div>

      <div className="border-t border-white/10 p-4">
        <div className="glass-panel rounded-2xl border border-white/10 p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-200">Rule Engine API</span>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold">
              <span
                className={`h-2 w-2 rounded-full ${
                  apiOnline === true
                    ? "bg-emerald-400 shadow-[0_0_8px_#34d399] animate-pulse-slow"
                    : apiOnline === false
                      ? "bg-rose-400"
                      : "bg-slate-500"
                }`}
              />
              <span className={apiOnline === true ? "text-emerald-400" : apiOnline === false ? "text-rose-400" : "text-slate-400"}>
                {apiOnline === true ? "Live" : apiOnline === false ? "Offline" : "Sync"}
              </span>
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">Deterministic Gate + AI Audits</p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="relative flex min-h-screen bg-[#05070c] bg-dot-matrix text-slate-100">
      {/* Ambient Floating Aurora Orbs */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="animate-aurora absolute -left-32 -top-32 h-[420px] w-[420px] rounded-full bg-emerald-500/12 blur-[120px]" />
        <div className="animate-aurora absolute right-[-10%] top-[15%] h-[380px] w-[380px] rounded-full bg-indigo-500/14 blur-[130px]" />
        <div className="animate-aurora absolute bottom-[-12%] left-[35%] h-[340px] w-[340px] rounded-full bg-cyan-500/10 blur-[120px]" />
      </div>

      {/* Desktop Carbon Rail */}
      <aside className="relative z-20 hidden w-64 shrink-0 lg:sticky lg:top-0 lg:block lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/75 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 shadow-2xl">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded p-1 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-white/10 bg-[#05070c]/75 backdrop-blur-xl px-4 py-3.5 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Open navigation"
                onClick={() => setMobileOpen(true)}
                className="rounded-xl border border-white/10 bg-white/5 p-1.5 text-slate-300 lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div>
                <h1 className="bg-gradient-to-r from-white via-slate-100 to-slate-400 bg-clip-text text-lg font-extrabold tracking-tight text-transparent sm:text-xl">
                  {title}
                </h1>
                {subtitle && <p className="text-xs text-slate-400">{subtitle}</p>}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() => setCmdOpen(true)}
                className="glass-pill hidden items-center gap-2 rounded-xl border border-white/10 px-3 py-1.5 text-xs text-slate-400 transition hover:border-white/25 hover:text-white sm:inline-flex"
              >
                <Search className="h-3.5 w-3.5" />
                <span>Command...</span>
                <kbd className="inline-flex items-center gap-0.5 rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-300">
                  <Command className="h-2.5 w-2.5" />K
                </kbd>
              </button>

              {actions}

              <div className="glass-pill flex items-center gap-2 rounded-xl border border-white/10 px-3 py-1.5 text-xs">
                <span className={`h-2 w-2 rounded-full ${ROLE_DOT[role] || "bg-slate-400"}`} />
                <label htmlFor="global-rbac-role" className="font-semibold text-slate-400">
                  Role
                </label>
                <select
                  id="global-rbac-role"
                  value={role}
                  onChange={(e) => void handleRoleChange(e.target.value)}
                  className="bg-transparent text-xs font-semibold text-white focus:outline-none"
                >
                  <option className="bg-[#0e131f]" value="admin">Admin</option>
                  <option className="bg-[#0e131f]" value="recruiter">Recruiter</option>
                  <option className="bg-[#0e131f]" value="manager">Manager / PM</option>
                  <option className="bg-[#0e131f]" value="compliance">Compliance</option>
                  <option className="bg-[#0e131f]" value="employee">Employee</option>
                </select>
              </div>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} onRunSweep={() => void handleQuickSweep()} />
      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}
