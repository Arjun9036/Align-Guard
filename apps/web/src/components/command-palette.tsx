"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Briefcase,
  Building2,
  CheckSquare,
  FileCheck2,
  FolderLock,
  GitCompare,
  History,
  LayoutDashboard,
  Scale,
  Search,
  ShieldAlert,
  UserCheck,
  X,
} from "lucide-react";

const COMMAND_ITEMS = [
  { label: "Command Center (Overview)", hint: "Telemetry, pipeline & triage", href: "/", icon: LayoutDashboard },
  { label: "Incoming Client Onboarding (Admin)", hint: "Add company, 18m project & initial policies", href: "/onboard", icon: Building2 },
  { label: "Applicant Screening Workbench", hint: "Screen candidates & gate citations", href: "/screening", icon: UserCheck },
  { label: "Projects, Cascade & Staffing Board", hint: "3-layer inheritance graph & Kanban", href: "/projects", icon: Briefcase },
  { label: "Policy Studio & Dropzone", hint: "Author rules or upload PDF/DOCX", href: "/policies", icon: FileCheck2 },
  { label: "HITL Appropriateness Review", hint: "Approve or reject audited drafts", href: "/reviews", icon: ShieldAlert },
  { label: "Policy Change Impact", hint: "Version diffs & staff notices", href: "/impact", icon: GitCompare },
  { label: "Waivers & SLA Escalations", hint: "Extensions, exemptions & sweeps", href: "/waivers", icon: Scale },
  { label: "Immutable Audit Ledger", hint: "Event timeline & payloads", href: "/audit", icon: History },
  { label: "Personal Compliance Checklist", hint: "Tasks & inbox per employee", href: "/checklist", icon: CheckSquare },
  { label: "Evidence Vault", hint: "Credentials & expiry countdowns", href: "/evidence", icon: FolderLock },
];

export function CommandPalette({
  open,
  onClose,
  onRunSweep,
}: {
  open: boolean;
  onClose: () => void;
  onRunSweep?: () => void;
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);

  if (!open) return null;

  const q = query.trim().toLowerCase();
  const matches = COMMAND_ITEMS.filter(
    (item) => !q || item.label.toLowerCase().includes(q) || item.hint.toLowerCase().includes(q)
  );

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-20 backdrop-blur-xs" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Quick Command Palette"
        onClick={(e) => e.stopPropagation()}
        className="animate-fade-in-up w-full max-w-xl overflow-hidden rounded-2xl border border-white/15 bg-[#0e131f] text-slate-100 shadow-2xl"
      >
        <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3.5">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to any workbench, graph, or action..."
            className="flex-1 bg-transparent text-sm text-white placeholder:text-slate-500 focus:outline-none"
          />
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          <p className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-slate-500">
            Workbenches & Views
          </p>
          {matches.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.href}
                type="button"
                onClick={() => {
                  onClose();
                  router.push(item.href);
                }}
                className="flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left transition hover:bg-white/10"
              >
                <span className="flex items-center gap-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/5 text-indigo-300 ring-1 ring-white/10">
                    <Icon className="h-4 w-4" />
                  </span>
                  <span>
                    <span className="block text-sm font-semibold text-white">{item.label}</span>
                    <span className="block text-xs text-slate-400">{item.hint}</span>
                  </span>
                </span>
                <span className="font-mono text-[11px] text-slate-500">{item.href}</span>
              </button>
            );
          })}

          {onRunSweep && (!q || "sweep".includes(q) || "monitor".includes(q)) && (
            <>
              <p className="mt-2 px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-slate-500">
                Actions
              </p>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onRunSweep();
                }}
                className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition hover:bg-emerald-500/10"
              >
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30">
                  <Activity className="h-4 w-4" />
                </span>
                <span>
                  <span className="block text-sm font-semibold text-white">Run Expiry & Escalation Sweep</span>
                  <span className="block text-xs text-slate-400">Trigger Workflow 4 monitoring across all evidence & tasks</span>
                </span>
              </button>
            </>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-white/10 bg-[#090d16] px-4 py-2 text-[11px] text-slate-500">
          <span>Enter or click to navigate</span>
          <span>ESC to close</span>
        </div>
      </div>
    </div>
  );
}
