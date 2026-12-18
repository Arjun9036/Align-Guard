"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, Briefcase, Play, Sparkles, Users } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { AssignmentInspectorDrawer } from "@/components/assignment-inspector-drawer";
import { ComplianceBadge } from "@/components/compliance-badge";
import { ComplianceRing } from "@/components/compliance-ring";
import { ComplianceTelemetry } from "@/components/compliance-telemetry";
import { LiveWorkflowSimulator } from "@/components/live-workflow-simulator";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { WorkflowPipelineBar } from "@/components/workflow-pipeline-bar";
import { api, AssignmentItem, DashboardSummary, PersonItem, PolicyVersionItem, ProjectSummary } from "@/lib/api-client";

export default function OverviewPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [persons, setPersons] = useState<PersonItem[]>([]);
  const [policies, setPolicies] = useState<PolicyVersionItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<"all" | "compliant" | "provisional" | "blocked">("all");
  const [inspected, setInspected] = useState<AssignmentItem | null>(null);
  const [simOpen, setSimOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [s, p, a, ppl, pol] = await Promise.all([
        api.getSummary(),
        api.getProjects(),
        api.getAssignments(),
        api.getPersons(),
        api.getPolicies(),
      ]);
      setSummary(s);
      setProjects(p);
      setAssignments(a);
      setPersons(ppl);
      setPolicies(pol);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load command center");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const compliantCount = assignments.filter((a) => a.status === "compliant").length;
  const provisionalCount = assignments.filter((a) => a.status === "provisional" || a.status === "remediation_pending").length;
  const blockedCount = assignments.filter((a) => a.status === "blocked" || a.status === "non_compliant").length;
  const total = Math.max(1, assignments.length);

  const filteredAssignments = assignments.filter((a) => {
    if (statusFilter === "all") return true;
    if (statusFilter === "compliant") return a.status === "compliant";
    if (statusFilter === "provisional") return a.status === "provisional" || a.status === "remediation_pending";
    return a.status === "blocked" || a.status === "non_compliant";
  });

  return (
    <AppShell
      title="Compliance Command Center"
      subtitle="Live posture radar, 4-stage workflow telemetry, and interactive personnel inspection"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSimOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/30 bg-emerald-500/15 px-3.5 py-2 text-xs font-bold text-emerald-300 transition hover:bg-emerald-500/25"
          >
            <Play className="h-3.5 w-3.5" />
            Simulate Policy Change
          </button>
          <Link
            href="/screening"
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-3.5 py-2 text-xs font-bold text-slate-950 shadow-[0_0_20px_rgba(52,211,153,0.25)] transition hover:brightness-105"
          >
            <Users className="h-3.5 w-3.5" />
            Screen Applicant
          </Link>
        </div>
      }
    >
      {error && (
        <div role="alert" className="mb-5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="space-y-6">
        {/* Specular Spotlight Hero Card */}
        <SpotlightCard className="p-7" glowColor="rgba(52, 211, 153, 0.2)">
          <div className="flex flex-wrap items-center justify-between gap-6">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-3 py-1 text-[11px] font-bold text-emerald-300 ring-1 ring-emerald-400/30">
                <Sparkles className="h-3 w-3" />
                Live Organization Risk Posture
              </span>
              <h2 className="mt-3 bg-gradient-to-r from-white via-emerald-100 to-cyan-200 bg-clip-text text-3xl font-extrabold tracking-tight text-transparent sm:text-5xl tabular-nums">
                {summary ? `${summary.compliance_rate_pct}%` : "—"} Compliant
              </h2>
              <p className="mt-1.5 text-xs text-slate-400">
                {summary
                  ? `${summary.assignments_count} active assignments · ${summary.projects_count} project(s) · ${summary.clients_count} client(s) · ${summary.open_remediation_tasks} open task(s)`
                  : "Synchronizing policy graph..."}
              </p>
            </div>

            <div className="flex items-center gap-5">
              <div className="rounded-2xl border border-white/10 bg-white/5 p-3">
                <ComplianceRing percentage={summary?.compliance_rate_pct ?? 100} size={82} strokeWidth={7} label="HEALTH" />
              </div>
              <div className="hidden flex-col gap-2 sm:flex">
                <Link
                  href="/projects"
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-slate-200"
                >
                  Staffing & Policy Graph <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <Link
                  href="/policies"
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/10"
                >
                  Policy Studio
                </Link>
              </div>
            </div>
          </div>

          <div className="mt-6">
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-white/10">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(compliantCount / total) * 100}%` }}
                transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
                className="bg-gradient-to-r from-emerald-400 to-teal-300"
              />
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(provisionalCount / total) * 100}%` }}
                transition={{ duration: 0.7, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
                className="bg-amber-400"
              />
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${(blockedCount / total) * 100}%` }}
                transition={{ duration: 0.7, delay: 0.2, ease: [0.16, 1, 0.3, 1] }}
                className="bg-rose-400"
              />
            </div>
            <div className="mt-3 flex flex-wrap gap-5 text-xs text-slate-300">
              <span className="inline-flex items-center gap-1.5 tabular-nums">
                <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
                {compliantCount} Compliant
              </span>
              <span className="inline-flex items-center gap-1.5 tabular-nums">
                <span className="h-2 w-2 rounded-full bg-amber-400 shadow-[0_0_8px_#fbbf24]" />
                {provisionalCount} Provisional / Grace Window
              </span>
              <span className="inline-flex items-center gap-1.5 tabular-nums">
                <span className="h-2 w-2 rounded-full bg-rose-400 shadow-[0_0_8px_#fb7185]" />
                {blockedCount} Blocked / Non-Compliant
              </span>
            </div>
          </div>
        </SpotlightCard>

        {/* 4-Stage Pipeline */}
        <WorkflowPipelineBar summary={summary} />

        {/* 6-Axis Radar + Telemetry */}
        <ComplianceTelemetry projects={projects} assignments={assignments} policies={policies} />

        {/* Interactive Workforce Matrix + Engagements */}
        <div className="grid gap-6 lg:grid-cols-12">
          <SpotlightCard className="p-6 lg:col-span-5" glowColor="rgba(129, 140, 248, 0.16)" delay={0.12}>
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-white">Client Engagements</h2>
                <p className="text-xs text-slate-400">Compliance posture per project</p>
              </div>
              <Link href="/projects" className="text-xs font-semibold text-indigo-400 hover:text-indigo-300">
                Manage →
              </Link>
            </div>
            <div className="mt-4 space-y-3">
              {projects.map((p) => (
                <div key={p.id} className="flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-4 transition hover:border-white/20">
                  <div className="min-w-0">
                    <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      <Briefcase className="h-3 w-3 text-indigo-400" /> {p.client_name}
                    </span>
                    <p className="mt-0.5 truncate text-sm font-bold text-white">{p.name}</p>
                    <p className="text-xs text-slate-400 tabular-nums">
                      {p.compliant_count} / {p.total_assigned} compliant · {p.duration_months || 18} mos
                    </p>
                  </div>
                  <ComplianceRing percentage={p.health_pct} size={52} strokeWidth={5} />
                </div>
              ))}
            </div>
          </SpotlightCard>

          <SpotlightCard className="p-6 lg:col-span-7" glowColor="rgba(34, 211, 238, 0.15)" delay={0.16}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-white">Interactive Staffing & Risk Matrix</h2>
                <p className="text-xs text-slate-400">Click any person card to verify gaps or waive inline</p>
              </div>
              <div className="flex gap-1 text-[11px]">
                {(["all", "compliant", "provisional", "blocked"] as const).map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => setStatusFilter(f)}
                    className={`rounded-lg px-2.5 py-1 font-semibold capitalize transition ${
                      statusFilter === f ? "bg-white text-slate-950" : "bg-white/5 text-slate-400 hover:bg-white/10"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {filteredAssignments.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => setInspected(a)}
                  className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-left transition hover:border-emerald-400/50 hover:bg-white/[0.06]"
                >
                  <div className="flex w-full items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-white group-hover:text-emerald-300">{a.person_name}</p>
                      <p className="truncate text-xs text-slate-400">{a.project_name}</p>
                    </div>
                    <ComplianceBadge status={a.status} />
                  </div>
                  <div className="mt-3 flex w-full items-center justify-between border-t border-white/10 pt-2.5 text-[11px] text-slate-400">
                    <span className="capitalize">{a.entry_channel.replaceAll("_", " ")}</span>
                    <span className="font-semibold text-emerald-300">
                      {a.open_tasks.length > 0 ? `${a.open_tasks.length} gap(s) · Resolve →` : "Inspect →"}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </SpotlightCard>
        </div>
      </div>

      <AssignmentInspectorDrawer
        assignment={inspected}
        person={persons.find((p) => p.id === inspected?.person_id)}
        onClose={() => setInspected(null)}
        onUpdated={(msg) => {
          setToast(msg);
          setTimeout(() => setToast(null), 3200);
          void loadAll();
        }}
      />
      <LiveWorkflowSimulator
        open={simOpen}
        projects={projects}
        policies={policies}
        onClose={() => setSimOpen(false)}
        onCompleted={(msg) => {
          setToast(msg);
          setTimeout(() => setToast(null), 3500);
          void loadAll();
        }}
      />
      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
