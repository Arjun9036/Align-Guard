"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Play, ShieldAlert, Sparkles, X, XCircle } from "lucide-react";
import { api, PolicyVersionItem, ProjectSummary } from "@/lib/api-client";
import { ComplianceBadge } from "@/components/compliance-badge";

interface SimLog {
  step: number;
  title: string;
  status: "done" | "blocked";
  detail: string;
}

export function LiveWorkflowSimulator({
  open,
  projects,
  policies = [],
  onClose,
  onCompleted,
}: {
  open: boolean;
  projects: ProjectSummary[];
  policies?: PolicyVersionItem[];
  onClose: () => void;
  onCompleted: (msg: string) => void;
}) {
  const [projectId, setProjectId] = useState(projects[0]?.id || "");
  const [scenario, setScenario] = useState<"aws_cert" | "unsafe_hr">("aws_cert");
  const [running, setRunning] = useState(false);
  const [logs, setLogs] = useState<SimLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const targetProjId = projectId || projects[0]?.id || "";
  const targetProj = projects.find((p) => p.id === targetProjId);

  async function runSimulation() {
    if (!targetProjId) return;
    setRunning(true);
    setError(null);
    setLogs([]);

    try {
      const clauseText =
        scenario === "aws_cert"
          ? "Project requires enrolled MDM device within 14 days.\nAll engineers must hold AWS SAA certification within 21 days."
          : "All engineers must have adequate experience and agree to unpaid overtime.";

      const existingDoc = policies.find(
        (p) => p.scope_type === "project" && p.scope_id === targetProjId && p.status === "active"
      );
      const policyTitle = existingDoc?.title || `${targetProj?.name || "Project"} SOW Policy`;

      // Step 1 & 2: Ingest & Appropriateness Audit
      const ingest = await api.ingestPolicy({
        scope_type: "project",
        scope_id: targetProjId,
        title: policyTitle,
        raw_text: clauseText,
      });

      const pv = ingest.version;
      const report = pv.appropriateness_report_json;

      setLogs([
        {
          step: 1,
          title: "Policy Extraction Agent",
          status: "done",
          detail: `Parsed ${pv.rules.length} structured rule(s) into PolicyVersion v${pv.version_number}.`,
        },
        {
          step: 2,
          title: "Policy Appropriateness Agent",
          status: report?.overall_recommendation === "block_activation" ? "blocked" : "done",
          detail: report?.summary || "Audit completed.",
        },
      ]);

      await new Promise((r) => setTimeout(r, 450));

      if (report?.overall_recommendation === "block_activation") {
        setLogs((prev) => [
          ...prev,
          {
            step: 3,
            title: "Safety Gate Blocked Activation",
            status: "blocked",
            detail: `Auto-blocked before impacting staff: ${report.findings[0]?.message || "Critical violation"}.`,
          },
        ]);
        onCompleted("Simulation caught unsafe clause via Appropriateness Agent!");
        return;
      }

      // Step 3 & 4: Approve & Re-evaluate Staff
      const decided = await api.decidePolicy(pv.id, "approve", "Simulator HITL");
      const impact = decided.impact as { impacted_count?: number; total_evaluated?: number } | null;

      setLogs((prev) => [
        ...prev,
        {
          step: 3,
          title: "HITL Approved & Policy Diff Computed",
          status: "done",
          detail: pv.diff_summary_json?.summary || "Version activated.",
        },
        {
          step: 4,
          title: "Change Impact & Notification Agent",
          status: "done",
          detail: `Re-evaluated ${impact?.total_evaluated ?? 0} assigned staff; ${impact?.impacted_count ?? 0} received tailored remediation deadlines & notices.`,
        },
      ]);

      onCompleted(`Live simulation complete (${impact?.impacted_count ?? 0} staff notified).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed (check Admin/Compliance role)");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 px-4 backdrop-blur-xs" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Live Workflow Simulator"
        onClick={(e) => e.stopPropagation()}
        className="animate-fade-in-up w-full max-w-2xl overflow-hidden rounded-3xl border border-white/15 bg-[#0e131f] text-slate-100 shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-white/10 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30">
              <Sparkles className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-base font-bold text-white">Live Policy Change Workflow Simulator</h2>
              <p className="text-xs text-slate-400">Execute Workflows 1 & 3 end-to-end against live project staff</p>
            </div>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-6">
          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="sim-proj" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                Target Project
              </label>
              <select
                id="sim-proj"
                value={targetProjId}
                onChange={(e) => setProjectId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-white/15 bg-[#141b2d] px-3 py-2 text-sm text-white"
              >
                {projects.map((p) => (
                  <option className="bg-[#0e131f]" key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="sim-scen" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                Simulation Scenario
              </label>
              <select
                id="sim-scen"
                value={scenario}
                onChange={(e) => setScenario(e.target.value as "aws_cert" | "unsafe_hr")}
                className="mt-1.5 w-full rounded-xl border border-white/15 bg-[#141b2d] px-3 py-2 text-sm text-white"
              >
                <option className="bg-[#0e131f]" value="aws_cert">Valid Update: Add AWS SAA Cert (21d Grace)</option>
                <option className="bg-[#0e131f]" value="unsafe_hr">Unsafe Clause: Unpaid Overtime + Ambiguity</option>
              </select>
            </div>
          </div>

          <button
            type="button"
            disabled={running}
            onClick={() => void runSimulation()}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-sm hover:brightness-105 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {running ? "Executing Pipeline..." : "Run Live Simulation"}
          </button>

          {logs.length > 0 && (
            <div className="space-y-2.5 rounded-2xl border border-white/10 bg-[#080c15] p-4">
              {logs.map((log) => (
                <div key={log.step} className="animate-fade-in-up flex items-start gap-3 rounded-xl border border-white/10 bg-[#141b2d] p-3 text-xs">
                  {log.status === "blocked" ? (
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                  ) : (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  )}
                  <div className="flex-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white">
                        Step {log.step}: {log.title}
                      </span>
                      <ComplianceBadge status={log.status === "blocked" ? "BLOCKED" : "PASS"} />
                    </div>
                    <p className="mt-1 text-slate-300">{log.detail}</p>
                  </div>
                </div>
              ))}
              {logs.length >= 4 && (
                <div className="pt-1">
                  <Link
                    href="/impact"
                    onClick={onClose}
                    className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-indigo-400/30 bg-indigo-500/15 px-3.5 py-2 text-xs font-bold text-indigo-200 hover:bg-indigo-500/25"
                  >
                    Open Change Impact & Dispatched Notices <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              )}
            </div>
          )}

          {logs.length === 0 && (
            <div className="flex items-center gap-2.5 rounded-xl border border-white/10 bg-[#141b2d] p-3 text-xs text-slate-400">
              <ShieldAlert className="h-4 w-4 text-indigo-400 shrink-0" />
              <span>
                Executes real API calls (`ingest` + `decision`) so you can immediately inspect updated staff tasks, notifications, and audit events.
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
