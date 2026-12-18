"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, AssignmentItem, TaskItem, WaiverItem } from "@/lib/api-client";

export default function WaiversEscalationsPage() {
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [waivers, setWaivers] = useState<WaiverItem[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [assignmentId, setAssignmentId] = useState("");
  const [ruleKey, setRuleKey] = useState("cloud_certification");
  const [waiverType, setWaiverType] = useState<"temporary_extension" | "permanent_exemption">("temporary_extension");
  const [justification, setJustification] = useState("");
  const [days, setDays] = useState("30");
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [a, w, t] = await Promise.all([api.getAssignments(), api.getWaivers(), api.getTasks()]);
      setAssignments(a);
      setWaivers(w);
      setTasks(t);
      if (!assignmentId && a.length > 0) setAssignmentId(a[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load waivers");
    }
  }, [assignmentId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.requestWaiver({
        assignment_id: assignmentId,
        rule_key: ruleKey,
        waiver_type: waiverType,
        justification,
        requested_by: "Alex Morgan (PM)",
        extension_days: waiverType === "temporary_extension" ? Number(days) || 30 : undefined,
      });
      setJustification("");
      setToast(`Waiver request submitted for '${ruleKey}'`);
      setTimeout(() => setToast(null), 3000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create waiver");
    }
  }

  async function handleSweep() {
    try {
      const res = await api.runSweep();
      const alerts = Array.isArray(res.expiring_evidence_alerts) ? res.expiring_evidence_alerts.length : 0;
      const esc = Array.isArray(res.overdue_escalations) ? res.overdue_escalations.length : 0;
      setToast(`Sweep complete: ${alerts} expiry alert(s), ${esc} overdue escalation(s)`);
      setTimeout(() => setToast(null), 3500);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Monitoring sweep failed");
    }
  }

  return (
    <AppShell
      title="Waivers & SLA Escalations"
      subtitle="Grant temporary extensions or permanent exemptions and monitor overdue tasks"
      actions={
        <button
          type="button"
          onClick={() => void handleSweep()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs hover:bg-slate-200"
        >
          <Activity className="h-3.5 w-3.5" />
          Run Expiry & Escalation Sweep
        </button>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <SpotlightCard className="p-6">
        <h2 className="text-base font-bold text-white">Request Waiver / Exception</h2>
        <form onSubmit={handleSubmit} className="mt-4 grid gap-3 sm:grid-cols-5">
          <select value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
            {assignments.map((a) => (
              <option className="bg-[#0e131f]" key={a.id} value={a.id}>{a.person_name} — {a.project_name}</option>
            ))}
          </select>
          <input required placeholder="rule_key" value={ruleKey} onChange={(e) => setRuleKey(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white" />
          <select value={waiverType} onChange={(e) => setWaiverType(e.target.value as "temporary_extension" | "permanent_exemption")} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
            <option className="bg-[#0e131f]" value="temporary_extension">Temporary Extension</option>
            <option className="bg-[#0e131f]" value="permanent_exemption">Permanent Exemption</option>
          </select>
          <div className="flex gap-2">
            <input required placeholder="Justification" value={justification} onChange={(e) => setJustification(e.target.value)} className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
            {waiverType === "temporary_extension" && (
              <input type="number" value={days} onChange={(e) => setDays(e.target.value)} className="w-16 rounded-xl border border-white/15 bg-white/5 px-2 py-2 text-sm text-white" />
            )}
          </div>
          <button type="submit" className="rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 px-4 py-2 text-sm font-bold text-slate-950 hover:brightness-105">
            Submit Request
          </button>
        </form>
      </SpotlightCard>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <SpotlightCard className="p-6">
          <h2 className="text-base font-bold text-white">Waiver Queue</h2>
          <div className="mt-4 space-y-2.5">
            {waivers.length === 0 ? (
              <p className="text-sm text-slate-400">No waiver requests yet.</p>
            ) : (
              waivers.map((w) => (
                <div key={w.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div>
                    <span className="font-mono font-bold text-indigo-300">{w.rule_key}</span> · <span className="text-slate-300">{w.waiver_type.replaceAll("_", " ")}</span>
                    <p className="mt-0.5 text-slate-400">{w.justification}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <ComplianceBadge status={w.status} />
                    {w.status === "pending" && (
                      <>
                        <button type="button" onClick={() => void api.decideWaiver(w.id, "approved").then(load)} className="rounded-lg bg-emerald-400 px-2.5 py-1 font-bold text-slate-950">Approve</button>
                        <button type="button" onClick={() => void api.decideWaiver(w.id, "rejected").then(load)} className="rounded-lg border border-rose-500/40 px-2.5 py-1 font-bold text-rose-300">Reject</button>
                      </>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </SpotlightCard>

        <SpotlightCard className="p-6">
          <h2 className="text-base font-bold text-white">Remediation Tasks & Escalations</h2>
          <div className="mt-4 space-y-2.5">
            {tasks.length === 0 ? (
              <p className="text-sm text-slate-400">No remediation tasks.</p>
            ) : (
              tasks.map((t) => (
                <div key={t.id} className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div>
                    <span className="font-mono font-bold text-indigo-300">[{t.clause_ref}]</span> <span className="font-semibold text-white">{t.title}</span>
                    <p className="mt-0.5 text-slate-400">Due {t.due_at.slice(0, 10)} · Escalation L{t.escalation_level}</p>
                  </div>
                  <ComplianceBadge status={t.status} />
                </div>
              ))
            )}
          </div>
        </SpotlightCard>
      </div>

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
