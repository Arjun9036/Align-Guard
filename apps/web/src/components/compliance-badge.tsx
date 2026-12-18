import React from "react";
import { AlertCircle, CheckCircle2, Clock, ShieldAlert, Sparkles, XCircle } from "lucide-react";

const STYLES: Record<string, { cls: string; dot: string; icon?: React.ReactNode }> = {
  COMPLIANT: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  compliant: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  PASS: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  verified: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  completed: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  active: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  approved: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  approve: {
    cls: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },

  PROVISIONAL: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  provisional: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  remediation_pending: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  in_review: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  pending: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  open: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <Clock className="h-3 w-3" />,
  },
  require_revision: {
    cls: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400",
    icon: <AlertCircle className="h-3 w-3" />,
  },

  WAIVED: {
    cls: "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-400/30",
    dot: "bg-indigo-400",
    icon: <Sparkles className="h-3 w-3" />,
  },
  waived: {
    cls: "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-400/30",
    dot: "bg-indigo-400",
    icon: <Sparkles className="h-3 w-3" />,
  },
  GRANDFATHERED: {
    cls: "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-400/30",
    dot: "bg-indigo-400",
    icon: <Sparkles className="h-3 w-3" />,
  },
  advisory: {
    cls: "bg-sky-500/15 text-sky-300 ring-1 ring-inset ring-sky-400/30",
    dot: "bg-sky-400",
  },

  BLOCKED: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  blocked: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  non_compliant: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <ShieldAlert className="h-3 w-3" />,
  },
  overdue: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <ShieldAlert className="h-3 w-3" />,
  },
  expired: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  FAIL: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  hard_blocker: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <ShieldAlert className="h-3 w-3" />,
  },
  block_activation: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  rejected: {
    cls: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
    icon: <XCircle className="h-3 w-3" />,
  },
  superseded: {
    cls: "bg-slate-500/15 text-slate-400 ring-1 ring-inset ring-slate-500/30",
    dot: "bg-slate-400",
  },
};

export function ComplianceBadge({ status }: { status: string }) {
  const entry = STYLES[status] || {
    cls: "bg-slate-500/15 text-slate-300 ring-1 ring-inset ring-slate-500/30",
    dot: "bg-slate-400",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider whitespace-nowrap ${entry.cls}`}
    >
      {entry.icon || <span className={`h-1.5 w-1.5 rounded-full ${entry.dot}`} />}
      {status.replaceAll("_", " ")}
    </span>
  );
}
