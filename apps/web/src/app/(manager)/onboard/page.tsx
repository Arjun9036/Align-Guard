"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ArrowRight, Building2, CalendarRange, CheckCircle2, FileCheck2, Sparkles, UserCheck, Users } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, ClientOnboardResponse } from "@/lib/api-client";

const INITIAL_CLAUSE_CHIPS = [
  { label: "+ Signed Client NDA", text: "All personnel must sign the client NDA before onboarding." },
  { label: "+ Background Check", text: "All engineers must pass a background check verification." },
  { label: "+ SOC2 Training (14d)", text: "Personnel must complete SOC2 security training within 14 days." },
  { label: "+ MDM Device (14d)", text: "Project requires enrolled MDM encrypted laptop within 14 days." },
  { label: "+ EU Residency", text: "All project engineers must operate from EU data residency location." },
];

export default function AdminClientOnboardingPage() {
  const [companyName, setCompanyName] = useState("");
  const [industry, setIndustry] = useState("FinTech Payments");
  const [projectName, setProjectName] = useState("");
  const [projectDesc, setProjectDesc] = useState("");
  const [durationMonths, setDurationMonths] = useState("18");
  const [msaTitle, setMsaTitle] = useState("");
  const [msaText, setMsaText] = useState("");
  const [policyTitle, setPolicyTitle] = useState("Initial Project SOW Policy");
  const [policyText, setPolicyText] = useState(
    "All personnel must sign the client NDA before onboarding.\nPersonnel must complete SOC2 security training within 14 days.\nProject requires enrolled MDM encrypted laptop within 14 days."
  );
  const [autoActivate, setAutoActivate] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ClientOnboardResponse | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function loadDemoScenario() {
    setCompanyName("NovaPay Technologies");
    setIndustry("FinTech Payments");
    setProjectName("NovaPay Real-Time Settlement Gateway");
    setProjectDesc("1 year 6 months regulated settlement engine & clearing API modernization.");
    setDurationMonths("18");
    setMsaTitle("NovaPay Master Services Agreement (MSA)");
    setMsaText("All personnel must sign the client NDA before onboarding.\nAll engineers must pass a background check verification.");
    setPolicyTitle("NovaPay Settlement SOW Policy");
    setPolicyText(
      "Personnel must complete SOC2 security training within 14 days.\nProject requires enrolled MDM encrypted laptop within 14 days."
    );
    setAutoActivate(true);
    setToast("Loaded 18-month NovaPay demo case!");
    setTimeout(() => setToast(null), 2600);
  }

  async function handleOnboard(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.onboardClient({
        company_name: companyName,
        industry,
        project_name: projectName,
        project_description: projectDesc,
        duration_months: Number(durationMonths) || 18,
        msa_policy_title: msaTitle.trim() || undefined,
        msa_policy_text: msaText.trim() || undefined,
        project_policy_title: policyTitle,
        project_policy_text: policyText,
        auto_activate: autoActivate,
      });
      setResult(res);
      setToast(`Onboarded ${res.client.name} — ${res.project.name} (${res.project.duration_months} mos)`);
      setTimeout(() => setToast(null), 3500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Onboarding failed (requires Admin, Manager, or Compliance role)");
    } finally {
      setSubmitting(false);
    }
  }

  const months = Math.max(1, Number(durationMonths) || 18);
  const yearsPart = Math.floor(months / 12);
  const remMonths = months % 12;
  const durationLabel = `${yearsPart > 0 ? `${yearsPart} yr${yearsPart > 1 ? "s" : ""} ` : ""}${remMonths > 0 ? `${remMonths} mo${remMonths > 1 ? "s" : ""}` : ""}`.trim();

  return (
    <AppShell
      title="Incoming Client & Project Onboarding"
      subtitle="Admin studio to register new client companies, contract durations, and initial project policy statements"
      actions={
        <button
          type="button"
          onClick={loadDemoScenario}
          className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/30 bg-emerald-500/15 px-3.5 py-2 text-xs font-bold text-emerald-300 transition hover:bg-emerald-500/25"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Load 18-Month Demo Case (NovaPay)
        </button>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {/* Engagement Lifecycle Preview Banner */}
      <SpotlightCard className="mb-6 p-5" glowColor="rgba(99, 102, 241, 0.16)">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <CalendarRange className="h-4 w-4 text-emerald-400" />
            Engagement Compliance Lifecycle ({durationLabel || `${months} mos`})
          </div>
          <span className="rounded-lg bg-white/5 px-2.5 py-1 font-mono text-[11px] font-bold text-indigo-300 ring-1 ring-white/10">
            {months} Months Total
          </span>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-3 text-xs">
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3">
            <span className="font-mono text-[10px] font-bold text-emerald-300">MONTH 1 · KICKOFF</span>
            <p className="mt-1 font-bold text-white">Initial Policies & Day-1 Screening</p>
            <p className="mt-0.5 text-slate-300">Draft initial SOW/MSA statements, screen applicants & assign compliant staff.</p>
          </div>
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3">
            <span className="font-mono text-[10px] font-bold text-amber-300">MONTH {Math.min(months, 8)} · MID-PROJECT DRIFT</span>
            <p className="mt-1 font-bold text-white">Client Policy Update (v1 → v2)</p>
            <p className="mt-0.5 text-slate-300">Appropriateness Agent audits changes; active staff get timed remediation notices.</p>
          </div>
          <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3">
            <span className="font-mono text-[10px] font-bold text-indigo-300">MONTH {months} · CONTINUOUS</span>
            <p className="mt-1 font-bold text-white">Evidence Renewals & Audit Trail</p>
            <p className="mt-0.5 text-slate-300">Automated expiry alerts, waivers, and immutable compliance records.</p>
          </div>
        </div>
      </SpotlightCard>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Onboarding Form */}
        <SpotlightCard className="p-6 lg:col-span-7" glowColor="rgba(52, 211, 153, 0.16)">
          <form onSubmit={handleOnboard} className="space-y-5">
            <div>
              <h2 className="text-base font-bold text-white">1. Incoming Company & Project Details</h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="ob-company" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                    Company Name
                  </label>
                  <input
                    id="ob-company"
                    required
                    placeholder="e.g., NovaPay Technologies"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500"
                  />
                </div>
                <div>
                  <label htmlFor="ob-industry" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                    Industry
                  </label>
                  <input
                    id="ob-industry"
                    required
                    placeholder="e.g., FinTech Payments"
                    value={industry}
                    onChange={(e) => setIndustry(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white"
                  />
                </div>
                <div>
                  <label htmlFor="ob-project" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                    Project Name
                  </label>
                  <input
                    id="ob-project"
                    required
                    placeholder="e.g., NovaPay Settlement Gateway"
                    value={projectName}
                    onChange={(e) => setProjectName(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500"
                  />
                </div>
                <div>
                  <label htmlFor="ob-duration" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                    Project Duration (Months)
                  </label>
                  <input
                    id="ob-duration"
                    type="number"
                    min={1}
                    max={120}
                    required
                    value={durationMonths}
                    onChange={(e) => setDurationMonths(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white tabular-nums"
                  />
                </div>
              </div>
              <input
                placeholder="Project description (optional)"
                value={projectDesc}
                onChange={(e) => setProjectDesc(e.target.value)}
                className="mt-3 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500"
              />
            </div>

            <div className="border-t border-white/10 pt-4">
              <h2 className="text-base font-bold text-white">2. Optional Client MSA Policy (Layer 2)</h2>
              <div className="mt-3 space-y-2.5">
                <input
                  placeholder="Client MSA title (e.g., NovaPay MSA)"
                  value={msaTitle}
                  onChange={(e) => setMsaTitle(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500"
                />
                <textarea
                  rows={2}
                  placeholder="Optional master client clauses (e.g., NDA & Background Check)..."
                  value={msaText}
                  onChange={(e) => setMsaText(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500"
                />
              </div>
            </div>

            <div className="border-t border-white/10 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-white">3. Initial Project Policy Statements (Layer 3 · v1)</h2>
                <span className="text-[11px] text-emerald-400">Click chips to append</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {INITIAL_CLAUSE_CHIPS.map((c) => (
                  <button
                    key={c.label}
                    type="button"
                    onClick={() => setPolicyText((prev) => (prev.trim() ? `${prev.trim()}\n${c.text}` : c.text))}
                    className="rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:border-emerald-400/50 hover:text-white"
                  >
                    {c.label}
                  </button>
                ))}
              </div>
              <input
                required
                placeholder="Initial SOW policy title"
                value={policyTitle}
                onChange={(e) => setPolicyTitle(e.target.value)}
                className="mt-3 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white"
              />
              <textarea
                required
                rows={4}
                value={policyText}
                onChange={(e) => setPolicyText(e.target.value)}
                className="mt-2.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white"
              />
            </div>

            <label className="flex items-center gap-2.5 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-xs text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={autoActivate}
                onChange={(e) => setAutoActivate(e.target.checked)}
                className="h-4 w-4 rounded accent-emerald-400"
              />
              <span>
                <strong>Auto-activate v1 policies</strong> immediately if the Appropriateness Agent passes all checks (otherwise send to HITL Review Queue).
              </span>
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-4 py-3 text-sm font-bold text-slate-950 shadow-[0_0_24px_rgba(52,211,153,0.25)] hover:brightness-105 disabled:opacity-60"
            >
              <Building2 className="h-4 w-4" />
              {submitting ? "Onboarding Company & Auditing Policies..." : "Onboard Company & Initialize Project Policy"}
            </button>
          </form>
        </SpotlightCard>

        {/* Right Live Output Panel */}
        <SpotlightCard className="p-6 lg:col-span-5" glowColor="rgba(34, 211, 238, 0.16)">
          {result ? (
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-3 border-b border-white/10 pb-4">
                <div>
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-widest text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Onboarded Successfully
                  </span>
                  <h2 className="mt-1 text-xl font-bold text-white">{result.client.name}</h2>
                  <p className="text-xs text-slate-400">
                    {result.project.name} · {result.project.duration_months} months
                  </p>
                </div>
                <ComplianceBadge status={result.project_policy.status} />
              </div>

              {result.msa_policy && (
                <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-sky-300">Layer 2 · {result.msa_policy.title}</span>
                    <ComplianceBadge status={result.msa_policy.status} />
                  </div>
                  <p className="mt-1 text-slate-400">{result.msa_policy.rules.length} rule(s) extracted</p>
                </div>
              )}

              <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-indigo-300">Layer 3 · {result.project_policy.title} (v{result.project_policy.version_number})</span>
                  <ComplianceBadge status={result.project_policy.status} />
                </div>
                <div className="mt-3 space-y-2">
                  {result.project_policy.rules.map((r) => (
                    <div key={r.rule_key} className="flex items-center justify-between rounded-xl border border-white/10 bg-black/30 px-3 py-2">
                      <div>
                        <span className="font-mono text-[10px] font-bold text-indigo-300">{r.clause_ref}</span>{" "}
                        <span className="font-semibold text-white">{r.title}</span>
                      </div>
                      <ComplianceBadge status={r.severity} />
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2 pt-2">
                <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Next Demo Steps</p>
                <Link
                  href="/screening"
                  className="flex items-center justify-between rounded-xl bg-white px-4 py-2.5 text-xs font-bold text-slate-950 hover:bg-slate-200"
                >
                  <span className="inline-flex items-center gap-2"><UserCheck className="h-4 w-4" /> Step 2: Screen Applicants for {result.project.name}</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <Link
                  href="/projects"
                  className="flex items-center justify-between rounded-xl border border-white/15 bg-white/5 px-4 py-2.5 text-xs font-semibold text-white hover:bg-white/10"
                >
                  <span className="inline-flex items-center gap-2"><Users className="h-4 w-4" /> Step 3: Assign Team & Inspect Graph</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <Link
                  href="/"
                  className="flex items-center justify-between rounded-xl border border-emerald-400/30 bg-emerald-500/15 px-4 py-2.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/25"
                >
                  <span className="inline-flex items-center gap-2"><FileCheck2 className="h-4 w-4" /> Step 4: Simulate Month-8 Policy Change</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          ) : (
            <div className="flex h-full flex-col items-center justify-center py-12 text-center">
              <Building2 className="mb-3 h-10 w-10 text-slate-500" />
              <h3 className="text-sm font-bold text-white">Ready to Onboard an Incoming Client</h3>
              <p className="mt-1.5 max-w-xs text-xs text-slate-400">
                Fill out the company, 18-month engagement, and initial policy statements—or click{" "}
                <strong className="text-emerald-300">Load 18-Month Demo Case</strong> above to prefill NovaPay Technologies.
              </p>
            </div>
          )}
        </SpotlightCard>
      </div>

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
