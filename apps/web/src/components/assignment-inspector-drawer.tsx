"use client";

import React, { useState } from "react";
import Link from "next/link";
import { CalendarClock, CheckCircle2, FileCheck2, Scale, ShieldCheck, Sparkles, X } from "lucide-react";
import { api, AssignmentItem, getStoredRole, PersonItem } from "@/lib/api-client";
import { ComplianceBadge } from "@/components/compliance-badge";

const RULE_TO_EVIDENCE: Record<string, string> = {
  nda_signed: "nda_signed",
  background_check: "bg_check_standard",
  security_training: "soc2_training",
  device_mdm: "mdm_enrolled",
  cloud_certification: "aws_saa_cert",
  cloud_certification_azure: "azure_cert",
  cloud_certification_gcp: "gcp_cert",
  iso27001_training: "iso27001_training",
  hipaa_training: "hipaa_training",
  work_authorization: "work_authorization",
};

export function AssignmentInspectorDrawer({
  assignment,
  person,
  onClose,
  onUpdated,
}: {
  assignment: AssignmentItem | null;
  person?: PersonItem | null;
  onClose: () => void;
  onUpdated?: (msg: string) => void;
}) {
  const [busyTaskId, setBusyTaskId] = useState<string | null>(null);
  const [drawerError, setDrawerError] = useState<string | null>(null);

  if (!assignment) return null;

  const attrs = person?.attributes_json || {};

  // Only reviewers can verify evidence; everyone else would just create a pending submission
  const canVerify = ["admin", "compliance", "manager"].includes(getStoredRole());

  async function handleQuickVerify(ruleKey: string, taskId: string, neededEvidence?: string | null) {
    if (!assignment) return;
    setBusyTaskId(taskId);
    setDrawerError(null);
    // Prefer the evidence the failing rule actually needs (e.g. bg_check_tier2), from the backend
    const evType = neededEvidence || RULE_TO_EVIDENCE[ruleKey] || ruleKey;
    try {
      // Reviewer action: the API only honours "verified" for Compliance/Manager/Admin roles
      const res = await api.submitEvidence({
        person_id: assignment.person_id,
        evidence_type: evType,
        validity_days: 365,
        verification_status: "verified",
      });
      onUpdated?.(
        res.verification_status === "verified"
          ? `Verified '${evType}' for ${assignment.person_name} and re-evaluated.`
          : `'${evType}' submitted for review (pending) - a Compliance reviewer must verify it.`
      );
      onClose();
    } catch (err) {
      setDrawerError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setBusyTaskId(null);
    }
  }

  async function handleQuickWaiver(ruleKey: string, taskId: string) {
    if (!assignment) return;
    setBusyTaskId(taskId);
    setDrawerError(null);
    try {
      await api.requestWaiver({
        assignment_id: assignment.id,
        rule_key: ruleKey,
        waiver_type: "temporary_extension",
        justification: "Requested via Inspector Drawer quick-action",
        requested_by: "Project Manager",
        extension_days: 30,
      });
      onUpdated?.(`Submitted 30-day waiver request for '${ruleKey}'.`);
      onClose();
    } catch (err) {
      setDrawerError(err instanceof Error ? err.message : "Waiver request failed");
    } finally {
      setBusyTaskId(null);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs" onClick={onClose}>
      <aside
        aria-label="Assignment Inspector"
        onClick={(e) => e.stopPropagation()}
        className="animate-slide-in-right flex h-full w-full max-w-lg flex-col justify-between border-l border-white/10 bg-[#0e131f] text-slate-100 shadow-2xl"
      >
        <div className="overflow-y-auto p-6">
          <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-5">
            <div>
              <div className="flex items-center gap-2">
                <span className="rounded-md bg-white/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-300">
                  {assignment.person_type}
                </span>
                <ComplianceBadge status={assignment.status} />
              </div>
              <h2 className="mt-2 text-xl font-bold text-white">{assignment.person_name}</h2>
              <p className="text-xs text-slate-400">
                {assignment.project_name} · via {assignment.entry_channel.replaceAll("_", " ")}
              </p>
            </div>
            <button
              type="button"
              aria-label="Close inspector"
              onClick={onClose}
              className="rounded-xl border border-white/10 bg-white/5 p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {drawerError && (
            <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {drawerError}
            </div>
          )}

          {/* Profile Attributes */}
          <div className="mt-5">
            <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Identity & Attributes</h3>
            <div className="mt-2 grid grid-cols-2 gap-2.5">
              <div className="rounded-xl border border-white/10 bg-[#141b2d] p-3">
                <span className="block text-[11px] text-slate-400">Role Title</span>
                <span className="mt-0.5 block text-xs font-bold text-white">{person?.role_title || "Engineer"}</span>
              </div>
              <div className="rounded-xl border border-white/10 bg-[#141b2d] p-3">
                <span className="block text-[11px] text-slate-400">Assigned At</span>
                <span className="mt-0.5 block font-mono text-xs font-bold text-white tabular-nums">
                  {assignment.assigned_at.slice(0, 10)}
                </span>
              </div>
              {Object.entries(attrs).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-white/10 bg-[#141b2d] p-3">
                  <span className="block text-[11px] capitalize text-slate-400">{k.replaceAll("_", " ")}</span>
                  <span className="mt-0.5 block text-xs font-bold text-white">{String(v)}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Open Remediation Tasks with 1-Click Actions */}
          <div className="mt-6">
            <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Open Compliance Gaps ({assignment.open_tasks.length})
            </h3>
            {assignment.open_tasks.length === 0 ? (
              <div className="mt-2 flex items-center gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-300">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>All policy obligations for this project are satisfied.</span>
              </div>
            ) : (
              <div className="mt-2 space-y-3">
                {assignment.open_tasks.map((t) => (
                  <div key={t.id} className="rounded-xl border border-white/10 bg-[#141b2d] p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-300">{t.clause_ref}</span>
                      <ComplianceBadge status={t.severity} />
                    </div>
                    <p className="mt-1.5 text-sm font-bold text-white">{t.title}</p>
                    <p className="mt-1 text-xs text-slate-400">{t.instructions}</p>
                    <div className="mt-2.5 flex items-center justify-between border-t border-white/10 pt-2 text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1 tabular-nums">
                        <CalendarClock className="h-3.5 w-3.5" />
                        Due {t.due_at.slice(0, 10)}
                      </span>
                      <span>Escalation L{t.escalation_level}</span>
                    </div>

                    {/* Inline 1-Click Remediation Buttons */}
                    <div className="mt-3 flex gap-2">
                      <button
                        type="button"
                        disabled={busyTaskId === t.id || !canVerify}
                        title={canVerify ? undefined : "Requires Compliance, Manager, or Admin role"}
                        onClick={() => void handleQuickVerify(t.rule_key, t.id, t.evidence_type)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-[11px] font-bold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        1-Click Verify Evidence
                      </button>
                      <button
                        type="button"
                        disabled={busyTaskId === t.id}
                        onClick={() => void handleQuickWaiver(t.rule_key, t.id)}
                        className="inline-flex items-center justify-center gap-1 rounded-lg border border-white/15 bg-white/5 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:bg-white/10 disabled:opacity-50"
                      >
                        <Sparkles className="h-3 w-3" />
                        30d Waiver
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-white/10 bg-[#090d16] p-4">
          <Link
            href="/evidence"
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-white px-3.5 py-2.5 text-xs font-bold text-slate-950 hover:bg-slate-200"
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            Open Evidence Vault
          </Link>
          <Link
            href="/waivers"
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-3.5 py-2.5 text-xs font-semibold text-white hover:bg-white/10"
          >
            <Scale className="h-3.5 w-3.5" />
            Waiver Console
          </Link>
        </div>
      </aside>
    </div>
  );
}
