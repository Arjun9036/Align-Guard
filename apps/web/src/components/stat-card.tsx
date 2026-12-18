import React from "react";

export function StatCard({
  label,
  value,
  subtext,
  icon,
  accent = "indigo",
  footer,
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon: React.ReactNode;
  accent?: "emerald" | "indigo" | "amber" | "rose";
  footer?: React.ReactNode;
}) {
  const iconBg = {
    emerald: "bg-emerald-50 text-emerald-600 ring-1 ring-emerald-600/15",
    indigo: "bg-indigo-50 text-indigo-600 ring-1 ring-indigo-600/15",
    amber: "bg-amber-50 text-amber-600 ring-1 ring-amber-600/15",
    rose: "bg-rose-50 text-rose-600 ring-1 ring-rose-600/15",
  }[accent];

  return (
    <div className="group rounded-2xl border border-slate-200/90 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900 tabular-nums">{value}</p>
          {subtext && <p className="mt-1 text-xs text-slate-500">{subtext}</p>}
        </div>
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBg}`}>{icon}</div>
      </div>
      {footer && <div className="mt-3 border-t border-slate-100 pt-2.5">{footer}</div>}
    </div>
  );
}
