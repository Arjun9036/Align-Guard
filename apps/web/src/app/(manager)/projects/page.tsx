"use client";

import React, { useCallback, useEffect, useState } from "react";
import { GripVertical, Plus, Users } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { AssignmentInspectorDrawer } from "@/components/assignment-inspector-drawer";
import { ComplianceBadge } from "@/components/compliance-badge";
import { ComplianceRing } from "@/components/compliance-ring";
import { PolicyCascadeGraph } from "@/components/policy-cascade-graph";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import {
  api,
  AssignmentItem,
  ClientItem,
  EffectivePolicyStack,
  PersonItem,
  ProjectSummary,
} from "@/lib/api-client";

export default function ManagerProjectsPage() {
  const [clients, setClients] = useState<ClientItem[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [persons, setPersons] = useState<PersonItem[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [selectedPersonId, setSelectedPersonId] = useState("");
  const [stack, setStack] = useState<EffectivePolicyStack | null>(null);
  const [layerFilter, setLayerFilter] = useState<"all" | "company" | "client" | "project">("all");
  const [inspected, setInspected] = useState<AssignmentItem | null>(null);
  const [dragOverBoard, setDragOverBoard] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [newClientName, setNewClientName] = useState("");
  const [newProjectClientId, setNewProjectClientId] = useState("");
  const [newProjectName, setNewProjectName] = useState("");

  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [cl, pr, ppl, assign] = await Promise.all([
        api.getClients(),
        api.getProjects(),
        api.getPersons(),
        api.getAssignments(),
      ]);
      setClients(cl);
      setProjects(pr);
      setPersons(ppl);
      setAssignments(assign);
      if (!newProjectClientId && cl.length > 0) setNewProjectClientId(cl[0].id);
      const projId = selectedProjectId || pr[0]?.id || "";
      if (!selectedProjectId && pr.length > 0) setSelectedProjectId(pr[0].id);
      const emps = ppl.filter((p) => p.person_type === "employee");
      const pool = emps.length ? emps : ppl;
      if (pool.length > 0 && !pool.some((p) => p.id === selectedPersonId)) {
        setSelectedPersonId(pool[0].id);
      }
      if (projId) setStack(await api.getEffectiveProjectPolicy(projId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    }
  }, [newProjectClientId, selectedPersonId, selectedProjectId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!selectedProjectId) return;
    void api.getEffectiveProjectPolicy(selectedProjectId).then(setStack).catch(() => undefined);
  }, [selectedProjectId]);

  async function assignPersonToSelectedProject(personId: string) {
    if (!selectedProjectId || !personId) return;
    setError(null);
    try {
      const res = await api.evaluateAssignment({
        project_id: selectedProjectId,
        person_id: personId,
        entry_channel: "manager_assignment",
        assigned_by: "Alex Morgan (PM)",
      });
      setToast(`${res.person_name} assigned: ${res.overall_status}`);
      setTimeout(() => setToast(null), 3200);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assignment failed");
    }
  }

  async function handleCreateClient(e: React.FormEvent) {
    e.preventDefault();
    if (!newClientName.trim()) return;
    try {
      const created = await api.createClient({ name: newClientName, industry: "Enterprise" });
      setNewClientName("");
      setNewProjectClientId(created.id);
      setToast(`Client '${created.name}' created`);
      setTimeout(() => setToast(null), 3000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create client");
    }
  }

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    if (!newProjectClientId || !newProjectName.trim()) return;
    try {
      const created = await api.createProject({
        client_id: newProjectClientId,
        name: newProjectName,
        description: "",
      });
      setNewProjectName("");
      setSelectedProjectId(created.id);
      setShowCreate(false);
      setToast(`Project '${created.name}' created`);
      setTimeout(() => setToast(null), 3000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    }
  }

  const employees = persons.filter((p) => p.person_type === "employee");
  const pool = employees.length ? employees : persons;
  const projectAssignments = assignments.filter((a) => !selectedProjectId || a.project_id === selectedProjectId);
  const assignedIds = new Set(projectAssignments.map((a) => a.person_id));
  const unassignedBench = pool.filter((p) => !assignedIds.has(p.id));

  const kanbanCols = [
    {
      title: "Compliant & Active",
      dot: "bg-emerald-400 shadow-[0_0_8px_#34d399]",
      items: projectAssignments.filter((a) => a.status === "compliant"),
    },
    {
      title: "Provisional / Grace Window",
      dot: "bg-amber-400 shadow-[0_0_8px_#fbbf24]",
      items: projectAssignments.filter((a) => a.status === "provisional" || a.status === "remediation_pending"),
    },
    {
      title: "Blocked / Non-Compliant",
      dot: "bg-rose-400 shadow-[0_0_8px_#fb7185]",
      items: projectAssignments.filter((a) => a.status === "blocked" || a.status === "non_compliant"),
    },
  ];

  return (
    <AppShell
      title="Projects, Dependency Graph & Staffing Board"
      subtitle="Drag employees onto the staffing board or trace rule inheritance across the live graph"
      actions={
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs hover:bg-slate-200"
        >
          <Plus className="h-3.5 w-3.5" />
          New Client / Project
        </button>
      }
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {showCreate && (
        <SpotlightCard className="mb-6 p-5">
          <div className="grid gap-4 lg:grid-cols-2">
            <form onSubmit={handleCreateClient} className="space-y-3">
              <h2 className="text-sm font-bold text-white">Create New Client</h2>
              <div className="flex gap-2">
                <input required placeholder="Client name" value={newClientName} onChange={(e) => setNewClientName(e.target.value)} className="flex-1 rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
                <button type="submit" className="rounded-xl bg-white px-4 py-2 text-xs font-bold text-slate-950">Add Client</button>
              </div>
            </form>
            <form onSubmit={handleCreateProject} className="space-y-3">
              <h2 className="text-sm font-bold text-white">Create New Project</h2>
              <div className="grid gap-2 sm:grid-cols-3">
                <select value={newProjectClientId} onChange={(e) => setNewProjectClientId(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-2.5 py-2 text-sm text-white">
                  {clients.map((c) => <option className="bg-[#0e131f]" key={c.id} value={c.id}>{c.name}</option>)}
                </select>
                <input required placeholder="Project name" value={newProjectName} onChange={(e) => setNewProjectName(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-slate-500" />
                <button type="submit" className="rounded-xl bg-emerald-400 px-4 py-2 text-xs font-bold text-slate-950">Create</button>
              </div>
            </form>
          </div>
        </SpotlightCard>
      )}

      {/* Project Selector Cards */}
      <section className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {projects.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => setSelectedProjectId(p.id)}
            className={`glass-panel flex items-center justify-between gap-3 rounded-3xl border p-5 text-left transition ${
              selectedProjectId === p.id
                ? "border-emerald-400/60 ring-1 ring-emerald-400/30"
                : "border-white/10 hover:border-white/25"
            }`}
          >
            <div className="min-w-0">
              <p className="text-[10px] font-bold uppercase tracking-widest text-indigo-400">
                {p.client_name} · {p.duration_months || 18} mos
              </p>
              <h2 className="mt-1 truncate text-sm font-bold text-white">{p.name}</h2>
              <p className="mt-1 text-xs text-slate-400 tabular-nums">{p.compliant_count} / {p.total_assigned} compliant</p>
            </div>
            <ComplianceRing percentage={p.health_pct} size={54} strokeWidth={5} />
          </button>
        ))}
      </section>

      {/* Assign Employee Bar + Draggable Bench */}
      <SpotlightCard className="mb-6 space-y-4 p-5">
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="mgr-proj" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Selected Project
            </label>
            <select
              id="mgr-proj"
              value={selectedProjectId}
              onChange={(e) => setSelectedProjectId(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm font-medium text-white"
            >
              {projects.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.name} ({p.client_name})</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="mgr-emp" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Employee
            </label>
            <select
              id="mgr-emp"
              value={selectedPersonId}
              onChange={(e) => setSelectedPersonId(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm font-medium text-white"
            >
              {pool.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.full_name} — {p.role_title}</option>)}
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="button"
              onClick={() => void assignPersonToSelectedProject(selectedPersonId)}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-cyan-400 to-indigo-400 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-[0_0_20px_rgba(52,211,153,0.2)] hover:brightness-105"
            >
              <Users className="h-4 w-4" />
              Assign Project to Employee
            </button>
          </div>
        </div>

        {unassignedBench.length > 0 && (
          <div className="border-t border-white/10 pt-3">
            <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Unassigned Employee Bench — Drag onto the Staffing Board below (or click to assign)
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {unassignedBench.map((emp) => (
                <div
                  key={emp.id}
                  draggable
                  onDragStart={(e) => e.dataTransfer.setData("text/plain", emp.id)}
                  onClick={() => void assignPersonToSelectedProject(emp.id)}
                  className="inline-flex cursor-grab items-center gap-2 rounded-xl border border-white/15 bg-white/[0.04] px-3 py-1.5 text-xs font-semibold text-white transition hover:border-emerald-400/60 hover:bg-white/[0.08] active:cursor-grabbing"
                >
                  <GripVertical className="h-3.5 w-3.5 text-slate-500" />
                  <span>{emp.full_name}</span>
                  <span className="text-[10px] text-slate-400">{emp.role_title}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </SpotlightCard>

      {/* Staffing Kanban Board */}
      <section
        className={`mb-6 rounded-3xl border p-4 transition ${
          dragOverBoard ? "border-emerald-400 bg-emerald-500/5 ring-2 ring-emerald-400/30" : "border-transparent"
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOverBoard(true);
        }}
        onDragLeave={() => setDragOverBoard(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOverBoard(false);
          const droppedPersonId = e.dataTransfer.getData("text/plain");
          if (droppedPersonId) void assignPersonToSelectedProject(droppedPersonId);
        }}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300">Project Staffing Board</h2>
          <span className="text-xs text-slate-400">
            {dragOverBoard ? "Drop to run Compliance Gate!" : "Click any card to inspect gaps & resolve inline"}
          </span>
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          {kanbanCols.map((col) => (
            <SpotlightCard key={col.title} className="p-4">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <span className="inline-flex items-center gap-2 text-xs font-bold text-white">
                  <span className={`h-2.5 w-2.5 rounded-full ${col.dot}`} />
                  {col.title}
                </span>
                <span className="rounded-full bg-white/10 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-300 tabular-nums">
                  {col.items.length}
                </span>
              </div>
              <div className="mt-3 space-y-2.5">
                {col.items.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">No personnel in this column</p>
                ) : (
                  col.items.map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      onClick={() => setInspected(a)}
                      className="w-full rounded-2xl border border-white/10 bg-white/[0.03] p-3.5 text-left transition hover:border-emerald-400/50 hover:bg-white/[0.07]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold text-white">{a.person_name}</span>
                        <ComplianceBadge status={a.status} />
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400 capitalize">{a.entry_channel.replaceAll("_", " ")}</p>
                      {a.open_tasks.length > 0 && (
                        <p className="mt-2 rounded-lg bg-amber-500/15 px-2.5 py-1 text-[11px] font-medium text-amber-300 ring-1 ring-amber-400/20">
                          {a.open_tasks.length} gap(s) · next due {a.open_tasks[0].due_at.slice(0, 10)}
                        </p>
                      )}
                    </button>
                  ))
                )}
              </div>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* Interactive SVG Policy-to-Workforce Dependency Graph */}
      <PolicyCascadeGraph
        stack={stack}
        assignments={projectAssignments}
        selectedLayer={layerFilter}
        onSelectLayer={setLayerFilter}
        onSelectAssignment={(a) => setInspected(a)}
      />

      <AssignmentInspectorDrawer
        assignment={inspected}
        person={persons.find((p) => p.id === inspected?.person_id)}
        onClose={() => setInspected(null)}
        onUpdated={(msg) => {
          setToast(msg);
          setTimeout(() => setToast(null), 3200);
          void load();
        }}
      />
      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
