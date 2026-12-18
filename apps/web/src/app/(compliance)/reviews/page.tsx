"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, ShieldAlert, Users } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, AssignmentItem, PolicyVersionItem } from "@/lib/api-client";

export default function AppropriatenessReviewQueuePage() {
  const [policies, setPolicies] = useState<PolicyVersionItem[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deciding, setDeciding] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, assign] = await Promise.all([api.getPolicies(), api.getAssignments()]);
      setPolicies(list);
      setAssignments(assign);
      const pending = list.filter((p) => p.status === "in_review");
      if (pending.length > 0 && !pending.some((p) => p.id === selectedId)) {
        setSelectedId(pending[0].id);
      } else if (pending.length === 0) {
        setSelectedId(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review queue");
    }
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleDecision(versionId: string, decision: "approve" | "reject") {
    if (deciding) return; // guard against double-clicks (the API also rejects repeat decisions)
    setError(null);
    const draft = policies.find((p) => p.id === versionId);
    let notes = "";
    if (decision === "approve" && draft?.appropriateness_report_json?.overall_recommendation === "block_activation") {
      const reason = window.prompt(
        "The Appropriateness Agent recommended BLOCKING this draft. Approving is a human override - enter a justification:"
      );
      if (!reason || !reason.trim()) return;
      notes = reason.trim();
    }
    setDeciding(true);
    try {
      const res = await api.decidePolicy(versionId, decision, "Compliance Lead", notes);
      const impact = res.impact as {
        impacted_count?: number;
        staff_compliance_before_pct?: number;
        staff_compliance_after_pct?: number;
      } | null;
      const impacted = impact?.impacted_count ?? 0;
      const compliance =
        impact?.staff_compliance_before_pct !== undefined
          ? ` Staff compliance ${impact.staff_compliance_before_pct}% -> ${impact.staff_compliance_after_pct}%.`
          : "";
      setToast(
        decision === "approve"
          ? `Policy activated! ${impacted} newly impacted.${compliance}`
          : "Policy draft rejected."
      );
      setTimeout(() => setToast(null), 3500);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed (requires Compliance or Admin role)");
    } finally {
      setDeciding(false);
    }
  }

  const inReview = policies.filter((p) => p.status === "in_review");
  const activeDraft = inReview.find((p) => p.id === selectedId) || inReview[0] || null;
  const activeScopeStaff = activeDraft
    ? assignments.filter((a) =>
        activeDraft.scope_type === "project"
          ? a.project_id === activeDraft.scope_id && ["compliant", "provisional", "remediation_pending"].includes(a.status)
          : ["compliant", "provisional", "remediation_pending"].includes(a.status)
      )
    : [];

  return (
    <AppShell
      title="HITL Appropriateness Review Workbench"
      subtitle="Audit AI conflict findings, preview blast radius, and approve before enforcement"
      actions={
        <Link href="/policies" className="rounded-xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs font-semibold text-white hover:bg-white/10">
          + Ingest Draft
        </Link>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {inReview.length === 0 ? (
        <SpotlightCard className="p-14 text-center">
          <CheckCircle2 className="mx-auto mb-3 h-9 w-9 text-emerald-400" />
          <p className="text-base font-bold text-white">Review queue is clear</p>
          <p className="mt-1 text-xs text-slate-400">
            Ingest a new policy or policy update in Policy Studio to audit it before activation.
          </p>
          <Link href="/policies" className="mt-4 inline-flex rounded-xl bg-white px-4 py-2 text-xs font-bold text-slate-950">
            Go to Policy Studio
          </Link>
        </SpotlightCard>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <aside className="space-y-2.5 lg:col-span-4">
            <p className="px-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Pending Approval ({inReview.length})
            </p>
            {inReview.map((pv) => {
              const selected = activeDraft?.id === pv.id;
              return (
                <button
                  key={pv.id}
                  type="button"
                  onClick={() => setSelectedId(pv.id)}
                  className={`glass-panel w-full rounded-2xl border p-4 text-left transition ${
                    selected
                      ? "border-emerald-400/60 ring-1 ring-emerald-400/30"
                      : "border-white/10 hover:border-white/25"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-400">
                      {pv.scope_type} · v{pv.version_number}
                    </span>
                    {pv.appropriateness_report_json && (
                      <ComplianceBadge status={pv.appropriateness_report_json.overall_recommendation} />
                    )}
                  </div>
                  <p className="mt-1.5 text-sm font-bold text-white">{pv.title}</p>
                  <p className="mt-1 text-xs text-slate-400">{pv.rules.length} rule(s) extracted</p>
                </button>
              );
            })}
          </aside>

          {activeDraft && (
            <SpotlightCard className="p-6 lg:col-span-8" glowColor="rgba(251, 191, 36, 0.14)">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-white/10 pb-5">
                <div>
                  <span className="text-xs font-bold uppercase tracking-wider text-indigo-400">
                    {activeDraft.scope_type} · Version {activeDraft.version_number}
                  </span>
                  <h2 className="mt-1 text-xl font-bold text-white">{activeDraft.title}</h2>
                  <p className="mt-0.5 text-xs text-slate-400">{activeDraft.diff_summary_json?.summary}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={deciding}
                    onClick={() => void handleDecision(activeDraft.id, "reject")}
                    className="disabled:opacity-50 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-bold text-rose-300 hover:bg-rose-500/20"
                  >
                    Reject Draft
                  </button>
                  <button
                    type="button"
                    disabled={deciding}
                    onClick={() => void handleDecision(activeDraft.id, "approve")}
                    className="disabled:opacity-50 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 px-4 py-2 text-xs font-bold text-slate-950 shadow-sm hover:brightness-105"
                  >
                    Approve & Activate
                  </button>
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-3 text-xs">
                <span className="inline-flex items-center gap-2 font-semibold text-indigo-200">
                  <Users className="h-4 w-4 text-indigo-400" />
                  Blast Radius Preview: Activating will re-evaluate {activeScopeStaff.length} active assignment(s).
                </span>
                <span className="font-mono text-[11px] text-indigo-300">HITL Gate</span>
              </div>

              {activeDraft.diff_summary_json && (
                <div className="mt-5">
                  <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Version Diff</h3>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    {activeDraft.diff_summary_json.added?.map((a) => (
                      <span key={a.rule_key} className="rounded-lg border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-1 font-medium text-emerald-300">
                        + Added: {a.title}
                      </span>
                    ))}
                    {activeDraft.diff_summary_json.tightened?.map((t) => (
                      <span key={t.rule_key} className="rounded-lg border border-amber-400/30 bg-amber-500/15 px-2.5 py-1 font-medium text-amber-300">
                        ~ Tightened: {t.title}
                      </span>
                    ))}
                    {activeDraft.diff_summary_json.removed?.map((r) => (
                      <span key={r.rule_key} className="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 font-medium text-slate-300">
                        - Removed: {r.title}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {activeDraft.appropriateness_report_json && (
                <div className="mt-5 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-bold text-white">
                      <ShieldAlert className="h-4 w-4 text-amber-400" />
                      Appropriateness Agent Audit
                    </div>
                    <ComplianceBadge status={activeDraft.appropriateness_report_json.overall_recommendation} />
                  </div>
                  <p className="mt-1.5 text-xs text-slate-300">{activeDraft.appropriateness_report_json.summary}</p>
                  {activeDraft.appropriateness_report_json.findings.length > 0 && (
                    <div className="mt-3 space-y-2">
                      {activeDraft.appropriateness_report_json.findings.map((f, i) => (
                        <div key={i} className="rounded-xl border border-white/10 bg-black/30 p-3 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-indigo-300">{f.clause_ref} · {f.finding_type.replaceAll("_", " ")}</span>
                            <ComplianceBadge status={f.severity === "critical" ? "BLOCKED" : "PROVISIONAL"} />
                          </div>
                          <p className="mt-1 font-semibold text-white">{f.message}</p>
                          <p className="mt-1 text-slate-400">Suggested fix: {f.recommendation}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div className="mt-5">
                <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
                  Extracted Rules ({activeDraft.rules.length})
                </h3>
                <div className="mt-2 grid gap-2.5 sm:grid-cols-2">
                  {activeDraft.rules.map((r) => (
                    <div key={r.rule_key} className="rounded-xl border border-white/10 bg-white/[0.03] p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-indigo-300">{r.clause_ref}</span>
                        <ComplianceBadge status={r.severity} />
                      </div>
                      <p className="mt-1.5 font-bold text-white">{r.title}</p>
                      <p className="mt-0.5 text-slate-400">Grace period: {r.grace_period_days}d</p>
                    </div>
                  ))}
                </div>
              </div>
            </SpotlightCard>
          )}
        </div>
      )}

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
