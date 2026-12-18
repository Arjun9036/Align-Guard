"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, CheckCircle2, Columns2, MapPin, Plus, Search, ShieldAlert, Sparkles, UserCheck, XCircle } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, AssignmentItem, EvaluationResponse, PersonItem, ProjectSummary } from "@/lib/api-client";

export default function RecruiterScreeningPage() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [persons, setPersons] = useState<PersonItem[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [mode, setMode] = useState<"single" | "compare">("single");
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [selectedPersonId, setSelectedPersonId] = useState("");
  const [comparePersonBId, setComparePersonBId] = useState("");
  const [gateResult, setGateResult] = useState<EvaluationResponse | null>(null);
  const [compareResults, setCompareResults] = useState<[EvaluationResponse, EvaluationResponse] | null>(null);
  const [search, setSearch] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [loc, setLoc] = useState("EU");
  const [exp, setExp] = useState("3");
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [proj, ppl, assign] = await Promise.all([api.getProjects(), api.getPersons(), api.getAssignments()]);
      setProjects(proj);
      setPersons(ppl);
      setAssignments(assign);
      if (!selectedProjectId && proj.length > 0) setSelectedProjectId(proj[0].id);
      const applicants = ppl.filter((p) => p.person_type === "applicant");
      const pool = applicants.length ? applicants : ppl;
      if (pool.length > 0 && !pool.some((p) => p.id === selectedPersonId)) {
        setSelectedPersonId(pool[0].id);
      }
      if (pool.length > 1 && !pool.some((p) => p.id === comparePersonBId)) {
        setComparePersonBId(pool[1].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load screening workbench");
    }
  }, [comparePersonBId, selectedPersonId, selectedProjectId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleScreen() {
    if (!selectedProjectId || !selectedPersonId) return;
    setError(null);
    try {
      const res = await api.evaluateAssignment({
        project_id: selectedProjectId,
        person_id: selectedPersonId,
        entry_channel: "applicant_application",
        assigned_by: "Recruiter Workbench",
      });
      setGateResult(res);
      setToast(`Screening verdict for ${res.person_name}: ${res.overall_status}`);
      setTimeout(() => setToast(null), 3200);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Screening failed");
    }
  }

  async function handleCompare() {
    if (!selectedProjectId || !selectedPersonId || !comparePersonBId) return;
    setError(null);
    try {
      const [resA, resB] = await Promise.all([
        api.evaluateAssignment({
          project_id: selectedProjectId,
          person_id: selectedPersonId,
          entry_channel: "applicant_application",
          assigned_by: "Recruiter Compare",
        }),
        api.evaluateAssignment({
          project_id: selectedProjectId,
          person_id: comparePersonBId,
          entry_channel: "applicant_application",
          assigned_by: "Recruiter Compare",
        }),
      ]);
      setCompareResults([resA, resB]);
      setToast(`Compared ${resA.person_name} vs ${resB.person_name}`);
      setTimeout(() => setToast(null), 3200);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed");
    }
  }

  async function handleCreateApplicant(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createPerson({
        full_name: name,
        email,
        person_type: "applicant",
        role_title: "Candidate Engineer",
        attributes_json: { location: loc, years_experience: Number(exp) || 0 },
      });
      setSelectedPersonId(created.id);
      setGateResult(null);
      setShowAdd(false);
      setName("");
      setEmail("");
      setToast(`Added applicant ${created.full_name}`);
      setTimeout(() => setToast(null), 3000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add applicant");
    }
  }

  const applicants = persons.filter((p) => p.person_type === "applicant");
  const allPool = applicants.length ? applicants : persons;
  const pool = allPool.filter(
    (p) => !search.trim() || p.full_name.toLowerCase().includes(search.toLowerCase()) || p.role_title.toLowerCase().includes(search.toLowerCase())
  );
  const selectedPerson = persons.find((p) => p.id === selectedPersonId);
  const latestAssignment = assignments.find(
    (a) => a.person_id === selectedPersonId && a.project_id === selectedProjectId
  );

  return (
    <AppShell
      title="Applicant Screening Workbench"
      subtitle="Evaluate candidates or compare two applicants side by side against 3-layer project policies"
      actions={
        <div className="flex items-center gap-2">
          <div className="glass-pill flex rounded-xl border border-white/10 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setMode("single")}
              className={`rounded-lg px-3 py-1.5 font-semibold transition ${mode === "single" ? "bg-white text-slate-950" : "text-slate-400 hover:text-white"}`}
            >
              Single Gate
            </button>
            <button
              type="button"
              onClick={() => setMode("compare")}
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-semibold transition ${mode === "compare" ? "bg-white text-slate-950" : "text-slate-400 hover:text-white"}`}
            >
              <Columns2 className="h-3.5 w-3.5" />
              Compare Two
            </button>
          </div>
          <button
            type="button"
            onClick={() => setShowAdd((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs hover:bg-slate-200"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Applicant
          </button>
        </div>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {showAdd && (
        <SpotlightCard className="mb-6 p-5" glowColor="rgba(52, 211, 153, 0.14)">
          <form onSubmit={handleCreateApplicant} className="grid gap-3 sm:grid-cols-5">
            <input required placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
            <input required type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
            <input placeholder="Location (EU / US)" value={loc} onChange={(e) => setLoc(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
            <input type="number" placeholder="Years exp" value={exp} onChange={(e) => setExp(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
            <button type="submit" className="rounded-xl bg-emerald-400 px-4 py-2 text-sm font-bold text-slate-950 hover:bg-emerald-300">
              Save Applicant
            </button>
          </form>
        </SpotlightCard>
      )}

      {mode === "compare" ? (
        <div className="space-y-6">
          <SpotlightCard className="p-6">
            <div className="grid gap-4 sm:grid-cols-4">
              <div>
                <label htmlFor="cmp-proj" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Target Project</label>
                <select id="cmp-proj" value={selectedProjectId} onChange={(e) => setSelectedProjectId(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white">
                  {projects.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="cmp-a" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Candidate A</label>
                <select id="cmp-a" value={selectedPersonId} onChange={(e) => setSelectedPersonId(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white">
                  {allPool.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.full_name}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="cmp-b" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">Candidate B</label>
                <select id="cmp-b" value={comparePersonBId} onChange={(e) => setComparePersonBId(e.target.value)} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white">
                  {allPool.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.full_name}</option>)}
                </select>
              </div>
              <div className="flex items-end">
                <button type="button" onClick={() => void handleCompare()} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-4 py-2.5 text-sm font-bold text-slate-950">
                  <Columns2 className="h-4 w-4" />
                  Compare Candidates
                </button>
              </div>
            </div>
          </SpotlightCard>

          {compareResults && (
            <div className="grid gap-6 lg:grid-cols-2">
              {compareResults.map((res) => {
                const passed = res.rule_results.filter((r) => r.status === "PASS" || r.status === "WAIVED").length;
                const matchPct = res.rule_results.length ? Math.round((passed / res.rule_results.length) * 100) : 100;
                return (
                  <SpotlightCard key={res.person_name} className="p-6">
                    <div className="flex items-center justify-between border-b border-white/10 pb-4">
                      <div>
                        <h2 className="text-lg font-bold text-white">{res.person_name}</h2>
                        <p className="font-mono text-xs text-emerald-300 tabular-nums">{matchPct}% rule fit · {res.gaps.length} gap(s)</p>
                      </div>
                      <ComplianceBadge status={res.overall_status} />
                    </div>
                    <div className="mt-4 space-y-2.5">
                      {res.rule_results.map((r) => (
                        <div key={r.rule_key} className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-3 text-xs">
                          <div>
                            <span className="font-mono font-bold text-indigo-300">{r.clause_ref}</span>{" "}
                            <span className="font-semibold text-white">{r.title}</span>
                            <p className="mt-0.5 text-slate-400">{r.reason}</p>
                          </div>
                          <ComplianceBadge status={r.status} />
                        </div>
                      ))}
                    </div>
                  </SpotlightCard>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <>
          <SpotlightCard className="mb-6 p-3" glowColor="rgba(99, 102, 241, 0.14)">
            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
              {[
                { num: "1", label: "Candidate Profile", active: !!selectedPerson },
                { num: "2", label: "3-Layer Policy Stack", active: !!selectedProjectId },
                { num: "3", label: "Evidence Vault Check", active: !!gateResult },
                { num: "4", label: gateResult ? `Verdict: ${gateResult.overall_status}` : "Gate Decision", active: !!gateResult },
              ].map((step, i) => (
                <div key={step.num} className={`flex items-center justify-between rounded-xl px-3 py-2 ${step.active ? "bg-emerald-500/15 text-white ring-1 ring-emerald-400/30" : "bg-white/[0.03] text-slate-400"}`}>
                  <span className="flex items-center gap-2 font-semibold">
                    <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold ${step.active ? "bg-emerald-400 text-slate-950" : "bg-white/10 text-slate-400"}`}>
                      {step.num}
                    </span>
                    {step.label}
                  </span>
                  {i < 3 && <ArrowRight className="hidden h-3.5 w-3.5 text-slate-600 sm:block" />}
                </div>
              ))}
            </div>
          </SpotlightCard>

          <div className="grid gap-6 lg:grid-cols-12">
            {/* Left Roster */}
            <SpotlightCard className="p-5 lg:col-span-5" glowColor="rgba(56, 189, 248, 0.14)">
              <h2 className="text-xs font-bold uppercase tracking-widest text-slate-400">Candidate Roster ({pool.length})</h2>
              <div className="relative mt-3">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search applicants..."
                  className="w-full rounded-xl border border-white/10 bg-white/[0.04] py-2 pl-9 pr-3 text-xs text-white placeholder:text-slate-500 focus:border-emerald-400 focus:outline-none"
                />
              </div>

              <div className="mt-4 space-y-2.5">
                {pool.map((person) => {
                  const active = person.id === selectedPersonId;
                  const existing = assignments.find((a) => a.person_id === person.id && a.project_id === selectedProjectId);
                  const expYears = person.attributes_json?.years_experience;
                  const location = person.attributes_json?.location;
                  return (
                    <button
                      key={person.id}
                      type="button"
                      onClick={() => {
                        setSelectedPersonId(person.id);
                        setGateResult(null);
                      }}
                      className={`w-full rounded-2xl border p-4 text-left transition ${
                        active
                          ? "border-emerald-400/60 bg-emerald-500/10 ring-1 ring-emerald-400/30"
                          : "border-white/10 bg-white/[0.03] hover:border-white/25"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-white">{person.full_name}</p>
                          <p className="text-xs text-slate-400">{person.role_title}</p>
                        </div>
                        {existing ? (
                          <ComplianceBadge status={existing.status} />
                        ) : (
                          <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-slate-300">Unscreened</span>
                        )}
                      </div>
                      <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-slate-300">
                        {location !== undefined && (
                          <span className="inline-flex items-center gap-1 rounded-md bg-white/5 px-2 py-0.5 ring-1 ring-white/10">
                            <MapPin className="h-3 w-3 text-indigo-400" /> {String(location)}
                          </span>
                        )}
                        {expYears !== undefined && (
                          <span className="inline-flex items-center gap-1 rounded-md bg-white/5 px-2 py-0.5 ring-1 ring-white/10">
                            <Sparkles className="h-3 w-3 text-emerald-400" /> {String(expYears)} yrs exp
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            </SpotlightCard>

            {/* Right Simulator */}
            <section className="space-y-5 lg:col-span-7">
              <SpotlightCard className="p-6">
                <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-4">
                  <div>
                    <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Selected Candidate</p>
                    <h2 className="mt-0.5 text-lg font-bold text-white">{selectedPerson?.full_name || "Select a candidate"}</h2>
                    <p className="text-xs text-slate-400">{selectedPerson?.email}</p>
                  </div>
                  {latestAssignment && <ComplianceBadge status={latestAssignment.status} />}
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  <div className="sm:col-span-2">
                    <label htmlFor="wb-project" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
                      Target Project Stack
                    </label>
                    <select
                      id="wb-project"
                      value={selectedProjectId}
                      onChange={(e) => {
                        setSelectedProjectId(e.target.value);
                        setGateResult(null);
                      }}
                      className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm font-medium text-white"
                    >
                      {projects.map((p) => (
                        <option className="bg-[#0e131f]" key={p.id} value={p.id}>
                          {p.name} ({p.client_name})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <button
                      type="button"
                      onClick={() => void handleScreen()}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-[0_0_20px_rgba(52,211,153,0.25)] transition hover:brightness-105"
                    >
                      <UserCheck className="h-4 w-4" />
                      Screen Applicant
                    </button>
                  </div>
                </div>
              </SpotlightCard>

              {gateResult ? (
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="space-y-4"
                >
                  <div
                    className={`rounded-3xl border p-5 backdrop-blur-md ${
                      gateResult.overall_status === "COMPLIANT"
                        ? "border-emerald-500/40 bg-emerald-500/10"
                        : gateResult.overall_status === "PROVISIONAL"
                          ? "border-amber-500/40 bg-amber-500/10"
                          : "border-rose-500/40 bg-rose-500/10"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-3">
                        {gateResult.overall_status === "COMPLIANT" ? (
                          <CheckCircle2 className="h-6 w-6 text-emerald-400" />
                        ) : gateResult.overall_status === "PROVISIONAL" ? (
                          <ShieldAlert className="h-6 w-6 text-amber-400" />
                        ) : (
                          <XCircle className="h-6 w-6 text-rose-400" />
                        )}
                        <div>
                          <h3 className="text-base font-bold text-white">
                            {gateResult.overall_status === "COMPLIANT"
                              ? "Proceed Directly to Onboarding"
                              : gateResult.overall_status === "PROVISIONAL"
                                ? "Conditional Proceed (Timed Remediation Created)"
                                : "Blocked — Hard-Blocker Requirements Missing"}
                          </h3>
                          <p className="text-xs text-slate-300">
                            {gateResult.rule_results.length} rule(s) evaluated · {gateResult.gaps.length} gap(s) flagged
                          </p>
                        </div>
                      </div>
                      <ComplianceBadge status={gateResult.overall_status} />
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    {gateResult.rule_results.map((r) => (
                      <SpotlightCard key={r.rule_key} className="p-4">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-xs font-bold text-indigo-300">{r.clause_ref}</span>
                          <ComplianceBadge status={r.status} />
                        </div>
                        <p className="mt-2 text-sm font-bold text-white">{r.title}</p>
                        <p className="mt-1 text-xs text-slate-400">{r.reason}</p>
                        <div className="mt-3 flex items-center justify-between border-t border-white/10 pt-2">
                          <ComplianceBadge status={r.severity} />
                          {r.status === "FAIL" && (
                            <Link href="/waivers" className="text-[11px] font-semibold text-indigo-400 hover:underline">
                              Request Waiver →
                            </Link>
                          )}
                        </div>
                      </SpotlightCard>
                    ))}
                  </div>
                </motion.div>
              ) : (
                <SpotlightCard className="border-dashed p-10 text-center">
                  <UserCheck className="mx-auto mb-2 h-7 w-7 text-slate-500" />
                  <p className="text-sm font-semibold text-slate-200">Ready to evaluate {selectedPerson?.full_name}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Click <strong>Screen Applicant</strong> to run the deterministic rule engine with clause citations.
                  </p>
                </SpotlightCard>
              )}
            </section>
          </div>
        </>
      )}

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
