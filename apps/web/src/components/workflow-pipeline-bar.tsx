"use client";

import React from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Activity, ArrowRight, FileCheck2, GitCompare, UserCheck } from "lucide-react";
import { DashboardSummary } from "@/lib/api-client";
import { SpotlightCard } from "@/components/spotlight-card";

export function WorkflowPipelineBar({ summary }: { summary: DashboardSummary | null }) {
  const stages = [
    {
      step: "01",
      title: "Policy Audit (HITL)",
      metric: summary ? `${summary.pending_policy_reviews} pending` : "—",
      href: "/reviews",
      icon: FileCheck2,
      color: "text-amber-400 bg-amber-400/10 ring-amber-400/25",
    },
    {
      step: "02",
      title: "Onboarding Gate",
      metric: summary ? `${summary.assignments_count} evaluated` : "—",
      href: "/screening",
      icon: UserCheck,
      color: "text-emerald-400 bg-emerald-400/10 ring-emerald-400/25",
    },
    {
      step: "03",
      title: "Change Impact",
      metric: summary ? `${summary.open_remediation_tasks} open task(s)` : "—",
      href: "/impact",
      icon: GitCompare,
      color: "text-cyan-400 bg-cyan-400/10 ring-cyan-400/25",
    },
    {
      step: "04",
      title: "Waivers & Escalations",
      metric: summary ? `${summary.pending_waivers} waiver · ${summary.overdue_tasks} overdue` : "—",
      href: "/waivers",
      icon: Activity,
      color: "text-indigo-400 bg-indigo-400/10 ring-indigo-400/25",
    },
  ];

  return (
    <SpotlightCard className="p-4" glowColor="rgba(34, 211, 238, 0.14)">
      <div className="mb-3 flex items-center justify-between px-1">
        <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
          4-Stage AlignGuard Live Pipeline
        </span>
        <span className="text-[11px] text-slate-500">Click any stage node to inspect</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {stages.map((s, idx) => {
          const Icon = s.icon;
          return (
            <motion.div
              key={s.step}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.06, duration: 0.3 }}
            >
              <Link
                href={s.href}
                className="group flex items-center justify-between rounded-2xl border border-white/10 bg-white/[0.03] p-3.5 transition hover:border-white/25 hover:bg-white/[0.06]"
              >
                <div className="flex items-center gap-3">
                  <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ring-1 ${s.color}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <span className="font-mono text-[10px] font-bold text-slate-400">STAGE {s.step}</span>
                    <p className="text-xs font-bold text-white">{s.title}</p>
                    <p className="text-[11px] text-slate-400 tabular-nums">{s.metric}</p>
                  </div>
                </div>
                <ArrowRight className="h-3.5 w-3.5 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-white" />
              </Link>
            </motion.div>
          );
        })}
      </div>
    </SpotlightCard>
  );
}
