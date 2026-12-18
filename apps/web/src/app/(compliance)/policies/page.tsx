"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { FileText, Layers, Sparkles, Upload } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, ClientItem, PolicyVersionItem, ProjectSummary } from "@/lib/api-client";

const CLAUSE_PRESETS = [
  { label: "+ AWS SAA Cert (21d)", clause: "All engineers must hold AWS SAA certification within 21 days." },
  { label: "+ SOC2 Training (14d)", clause: "Personnel must complete SOC2 security training within 14 days." },
  { label: "+ EU Residency", clause: "All project engineers must operate from EU data residency location." },
  { label: "⚠ Test Unsafe HR Clause", clause: "All engineers must have adequate experience and agree to unpaid overtime." },
];

export default function CompliancePoliciesPage() {
  const [policies, setPolicies] = useState<PolicyVersionItem[]>([]);
  const [clients, setClients] = useState<ClientItem[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [layerFilter, setLayerFilter] = useState<"all" | "company" | "client" | "project">("all");

  const [mode, setMode] = useState<"text" | "file">("text");
  const [scope, setScope] = useState<"company" | "client" | "project">("project");
  const [scopeId, setScopeId] = useState("");
  const [title, setTitle] = useState("FinBank Cloud Migration SOW Policy");
  const [rawText, setRawText] = useState(
    "All engineers must hold AWS SAA certification within 21 days.\nPersonnel must complete SOC2 security training within 14 days."
  );
  const [file, setFile] = useState<File | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [pol, cl, pr] = await Promise.all([api.getPolicies(), api.getClients(), api.getProjects()]);
      setPolicies(pol);
      setClients(cl);
      setProjects(pr);
      if (!scopeId && pr.length > 0) setScopeId(pr[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load policies");
    }
  }, [scopeId]);

  useEffect(() => {
    void load();
  }, [load]);

  function handleScopeChange(nextScope: "company" | "client" | "project") {
    setScope(nextScope);
    if (nextScope === "company") setScopeId("company");
    else if (nextScope === "client") setScopeId(clients[0]?.id || "");
    else setScopeId(projects[0]?.id || "");
  }

  function appendPreset(clause: string) {
    setMode("text");
    setRawText((prev) => (prev.trim() ? `${prev.trim()}\n${clause}` : clause));
  }

  async function handleIngest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const targetId = scope === "company" ? "company" : scopeId;
    try {
      if (mode === "file") {
        if (!file) {
          setError("Please select a .pdf, .docx, .md, or .txt file.");
          return;
        }
        const fd = new FormData();
        fd.append("scope_type", scope);
        fd.append("scope_id", targetId);
        fd.append("title", title);
        fd.append("file", file);
        await api.ingestPolicyFile(fd);
      } else {
        await api.ingestPolicy({ scope_type: scope, scope_id: targetId, title, raw_text: rawText });
      }
      setToast("Policy extracted & audited by AI. Open HITL Review Queue to approve.");
      setTimeout(() => setToast(null), 3500);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Policy ingestion failed");
    }
  }

  const visiblePolicies = policies.filter((p) => layerFilter === "all" || p.scope_type === layerFilter);

  return (
    <AppShell
      title="3-Layer Policy Studio"
      subtitle="Author clauses or upload PDF/DOCX documents with AI extraction and conflict auditing"
      actions={
        <Link href="/reviews" className="rounded-xl bg-amber-400 px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs hover:bg-amber-300">
          Open HITL Review Queue
        </Link>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <SpotlightCard className="p-6 lg:col-span-5" glowColor="rgba(52, 211, 153, 0.14)">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold text-white">Ingest Policy Draft</h2>
            <div className="glass-pill flex rounded-xl border border-white/10 p-0.5 text-xs">
              <button type="button" onClick={() => setMode("text")} className={`rounded-lg px-2.5 py-1 font-semibold ${mode === "text" ? "bg-white text-slate-950" : "text-slate-400"}`}>
                Text
              </button>
              <button type="button" onClick={() => setMode("file")} className={`rounded-lg px-2.5 py-1 font-semibold ${mode === "file" ? "bg-white text-slate-950" : "text-slate-400"}`}>
                PDF / DOCX
              </button>
            </div>
          </div>

          <form onSubmit={handleIngest} className="mt-4 space-y-4">
            <div>
              <label htmlFor="studio-layer" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Hierarchy Layer</label>
              <select id="studio-layer" value={scope} onChange={(e) => handleScopeChange(e.target.value as "company" | "client" | "project")} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
                <option className="bg-[#0e131f]" value="company">Layer 1: Company Baseline</option>
                <option className="bg-[#0e131f]" value="client">Layer 2: Client MSA</option>
                <option className="bg-[#0e131f]" value="project">Layer 3: Project SOW</option>
              </select>
            </div>

            <div>
              <label htmlFor="studio-target" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Target Scope</label>
              {scope === "company" ? (
                <input id="studio-target" disabled value="Global Organization" className="mt-1.5 w-full rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-slate-400" />
              ) : scope === "client" ? (
                <select id="studio-target" value={scopeId} onChange={(e) => setScopeId(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
                  {clients.map((c) => <option className="bg-[#0e131f]" key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              ) : (
                <select id="studio-target" value={scopeId} onChange={(e) => setScopeId(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
                  {projects.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              )}
            </div>

            <div>
              <label htmlFor="studio-title" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Document Title</label>
              <input id="studio-title" required value={title} onChange={(e) => setTitle(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white" />
            </div>

            {mode === "text" ? (
              <div>
                <div className="flex items-center justify-between">
                  <label htmlFor="studio-text" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Policy Clauses</label>
                  <span className="inline-flex items-center gap-1 text-[10px] text-emerald-400">
                    <Sparkles className="h-3 w-3" /> Quick Presets
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {CLAUSE_PRESETS.map((preset) => (
                    <button
                      key={preset.label}
                      type="button"
                      onClick={() => appendPreset(preset.clause)}
                      className="rounded-lg border border-white/10 bg-white/5 px-2 py-1 text-[10px] font-semibold text-slate-300 transition hover:border-emerald-400/50 hover:text-white"
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
                <textarea id="studio-text" rows={5} value={rawText} onChange={(e) => setRawText(e.target.value)} className="mt-2 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white" />
              </div>
            ) : (
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-white/15 bg-white/[0.03] p-7 text-center transition hover:border-emerald-400/50">
                <FileText className="h-7 w-7 text-indigo-400" />
                <span className="mt-2 text-xs font-semibold text-white">
                  {file ? file.name : "Select .pdf, .docx, .md, or .txt policy document"}
                </span>
                <input type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] || null)} className="sr-only" />
              </label>
            )}

            <button type="submit" className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-[0_0_20px_rgba(52,211,153,0.2)] hover:brightness-105">
              <Upload className="h-4 w-4" />
              Extract & Run Appropriateness Audit
            </button>
          </form>
        </SpotlightCard>

        <SpotlightCard className="p-6 lg:col-span-7" glowColor="rgba(129, 140, 248, 0.14)">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-indigo-400" />
              <h2 className="text-base font-bold text-white">Policy Registry ({visiblePolicies.length})</h2>
            </div>
            <div className="flex gap-1 text-xs">
              {(["all", "company", "client", "project"] as const).map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setLayerFilter(f)}
                  className={`rounded-lg px-2.5 py-1 font-semibold capitalize ${
                    layerFilter === f ? "bg-white text-slate-950" : "bg-white/5 text-slate-400 hover:bg-white/10"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-4 space-y-3">
            {visiblePolicies.map((pv) => (
              <div key={pv.id} className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-widest text-indigo-400">
                      {pv.scope_type} · v{pv.version_number}
                    </span>
                    <h3 className="text-sm font-bold text-white">{pv.title}</h3>
                  </div>
                  <ComplianceBadge status={pv.status} />
                </div>
                <p className="mt-1 text-xs text-slate-400">{pv.diff_summary_json?.summary}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {pv.rules.map((r) => (
                    <span key={r.rule_key} className="rounded-lg border border-white/10 bg-black/30 px-2.5 py-1 text-[11px] font-medium text-slate-200">
                      <strong className="font-mono text-indigo-300">{r.clause_ref}</strong> {r.title}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </SpotlightCard>
      </div>

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
