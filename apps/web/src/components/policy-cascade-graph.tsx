"use client";

import React, { useMemo, useState } from "react";
import { Building2, FolderGit2, Layers, Shield, UserCheck, ZoomIn, ZoomOut } from "lucide-react";
import { AssignmentItem, EffectivePolicyStack } from "@/lib/api-client";
import { ComplianceBadge } from "@/components/compliance-badge";

type Selection =
  | { type: "all" }
  | { type: "layer"; layer: "company" | "client" | "project" }
  | { type: "rule"; ruleKey: string }
  | { type: "person"; assignmentId: string };

export function PolicyCascadeGraph({
  stack,
  assignments = [],
  selectedLayer,
  onSelectLayer,
  onSelectAssignment,
}: {
  stack: EffectivePolicyStack | null;
  assignments?: AssignmentItem[];
  selectedLayer: "all" | "company" | "client" | "project";
  onSelectLayer: (layer: "all" | "company" | "client" | "project") => void;
  onSelectAssignment?: (a: AssignmentItem) => void;
}) {
  const [selection, setSelection] = useState<Selection>({ type: "all" });
  const [zoom, setZoom] = useState<number>(100);

  const rules = stack?.compiled_rules || [];
  const layers: Array<{ key: "company" | "client" | "project"; title: string; icon: React.ReactNode }> = [
    { key: "company", title: "Company Baseline", icon: <Shield className="h-3.5 w-3.5 text-emerald-400" /> },
    { key: "client", title: "Client MSA", icon: <Building2 className="h-3.5 w-3.5 text-sky-400" /> },
    { key: "project", title: "Project SOW", icon: <FolderGit2 className="h-3.5 w-3.5 text-indigo-400" /> },
  ];

  // Fixed SVG coordinate system (960 x dynamic height) for crisp Bézier lines
  const rowCount = Math.max(3, rules.length, assignments.length);
  const svgHeight = Math.max(260, rowCount * 68 + 24);
  const colX = { layer: 16, rule: 325, person: 670 };
  const nodeW = { layer: 215, rule: 255, person: 265 };

  const layerPositions = useMemo(() => {
    const gap = (svgHeight - 40) / 3;
    return Object.fromEntries(
      layers.map((l, idx) => [l.key, { x: colX.layer, y: 24 + idx * gap + (gap - 52) / 2, h: 52 }])
    ) as Record<"company" | "client" | "project", { x: number; y: number; h: number }>;
  }, [svgHeight]);

  const rulePositions = useMemo(() => {
    const count = Math.max(1, rules.length);
    const gap = (svgHeight - 24) / count;
    return rules.map((r, idx) => ({
      rule: r,
      x: colX.rule,
      y: 12 + idx * gap + (gap - 52) / 2,
      h: 52,
    }));
  }, [rules, svgHeight]);

  const personPositions = useMemo(() => {
    const count = Math.max(1, assignments.length);
    const gap = (svgHeight - 24) / count;
    return assignments.map((a, idx) => ({
      assignment: a,
      x: colX.person,
      y: 12 + idx * gap + (gap - 52) / 2,
      h: 52,
    }));
  }, [assignments, svgHeight]);

  if (!stack) return null;

  const activeLayer = selection.type === "layer" ? selection.layer : selectedLayer;

  function isRuleHighlighted(ruleKey: string, scopeType: string): boolean {
    if (selection.type === "rule") return selection.ruleKey === ruleKey;
    if (selection.type === "layer") return selection.layer === scopeType;
    if (selection.type === "person") return true;
    if (activeLayer !== "all") return activeLayer === scopeType;
    return true;
  }

  function isPersonHighlighted(a: AssignmentItem): boolean {
    if (selection.type === "person") return selection.assignmentId === a.id;
    if (selection.type === "rule") {
      return true;
    }
    return true;
  }

  const traceSummary = (() => {
    if (selection.type === "rule") {
      const r = rules.find((item) => item.rule_key === selection.ruleKey);
      const failing = assignments.filter((a) => a.open_tasks.some((t) => t.rule_key === selection.ruleKey));
      return r
        ? `Tracing [${r.clause_ref}] ${r.title} (${r.scope_type.toUpperCase()}) → Governs ${assignments.length} staff (${failing.length} currently non-compliant).`
        : "";
    }
    if (selection.type === "person") {
      const a = assignments.find((item) => item.id === selection.assignmentId);
      return a
        ? `Tracing ${a.person_name} (${a.status.toUpperCase()}) → Subject to ${rules.length} compiled rules (${a.open_tasks.length} failing).`
        : "";
    }
    if (activeLayer !== "all") {
      const count = rules.filter((r) => r.scope_type === activeLayer).length;
      return `Showing ${count} rule(s) inherited from ${activeLayer.toUpperCase()} layer across ${assignments.length} assigned staff.`;
    }
    return `Showing full inheritance graph: 3 policy layers → ${rules.length} compiled rules → ${assignments.length} assigned staff.`;
  })();

  return (
    <div className="rounded-2xl border border-white/10 bg-[#0e131f] p-6">
      {/* Header & Zoom Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
            <Layers className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">Interactive Policy-to-Workforce Dependency Graph</h2>
            <p className="text-xs text-slate-400">
              Click any Layer, Rule, or Staff node to trace inheritance & compliance impact
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-white/10 bg-[#141b2d] p-0.5 text-xs">
            <button
              type="button"
              aria-label="Zoom out"
              onClick={() => setZoom((z) => Math.max(80, z - 10))}
              className="rounded px-2 py-1 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-2 font-mono text-[11px] text-slate-300 tabular-nums">{zoom}%</span>
            <button
              type="button"
              aria-label="Zoom in"
              onClick={() => setZoom((z) => Math.min(120, z + 10))}
              className="rounded px-2 py-1 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
          </div>
          <button
            type="button"
            onClick={() => {
              setSelection({ type: "all" });
              onSelectLayer("all");
            }}
            className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10"
          >
            Reset Trace
          </button>
        </div>
      </div>

      {/* Interactive SVG Node-Link Canvas */}
      <div className="mt-5 overflow-x-auto rounded-2xl border border-white/10 bg-[#080c15] p-3">
        <div
          style={{ width: `${955 * (zoom / 100)}px`, height: `${svgHeight * (zoom / 100)}px` }}
          className="relative mx-auto transition-all duration-200"
        >
          <svg
            viewBox={`0 0 955 ${svgHeight}`}
            className="h-full w-full overflow-visible"
          >
            {/* Layer -> Rule Edges */}
            {rulePositions.map(({ rule, x, y, h }) => {
              const lp = layerPositions[rule.scope_type as "company" | "client" | "project"];
              if (!lp) return null;
              const startX = lp.x + nodeW.layer;
              const startY = lp.y + lp.h / 2;
              const endX = x;
              const endY = y + h / 2;
              const midX = (startX + endX) / 2;
              const highlighted = isRuleHighlighted(rule.rule_key, rule.scope_type);
              const stroke =
                rule.scope_type === "company"
                  ? "#34d399"
                  : rule.scope_type === "client"
                    ? "#38bdf8"
                    : "#818cf8";
              return (
                <path
                  key={`e-l-${rule.rule_key}`}
                  d={`M ${startX} ${startY} C ${midX} ${startY}, ${midX} ${endY}, ${endX} ${endY}`}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={highlighted ? 2.2 : 1}
                  strokeOpacity={highlighted ? 0.72 : 0.12}
                  className={highlighted ? "animate-flow-dash" : undefined}
                />
              );
            })}

            {/* Rule -> Person Edges */}
            {rulePositions.map(({ rule, x, y, h }) =>
              personPositions.map(({ assignment, x: px, y: py, h: ph }) => {
                const startX = x + nodeW.rule;
                const startY = y + h / 2;
                const endX = px;
                const endY = py + ph / 2;
                const midX = (startX + endX) / 2;
                const hasGap = assignment.open_tasks.some((t) => t.rule_key === rule.rule_key);
                const activeEdge =
                  (selection.type === "rule" && selection.ruleKey === rule.rule_key) ||
                  (selection.type === "person" && selection.assignmentId === assignment.id) ||
                  (selection.type === "all" && activeLayer === "all") ||
                  (activeLayer !== "all" && rule.scope_type === activeLayer);

                return (
                  <path
                    key={`e-p-${rule.rule_key}-${assignment.id}`}
                    d={`M ${startX} ${startY} C ${midX} ${startY}, ${midX} ${endY}, ${endX} ${endY}`}
                    fill="none"
                    stroke={hasGap ? "#fb7185" : "#34d399"}
                    strokeWidth={hasGap && activeEdge ? 2.4 : activeEdge ? 1.5 : 0.8}
                    strokeOpacity={activeEdge ? (hasGap ? 0.9 : 0.35) : 0.06}
                    className={hasGap && activeEdge ? "animate-flow-dash" : undefined}
                  />
                );
              })
            )}

            {/* Layer Nodes */}
            {layers.map((layer) => {
              const pos = layerPositions[layer.key];
              const isSelected = activeLayer === layer.key;
              const count = rules.filter((r) => r.scope_type === layer.key).length;
              return (
                <foreignObject key={layer.key} x={pos.x} y={pos.y} width={nodeW.layer} height={pos.h}>
                  <button
                    type="button"
                    onClick={() => {
                      const next = isSelected ? "all" : layer.key;
                      setSelection(next === "all" ? { type: "all" } : { type: "layer", layer: next });
                      onSelectLayer(next);
                    }}
                    className={`flex h-full w-full items-center justify-between rounded-xl border px-3 text-left transition ${
                      isSelected
                        ? "border-emerald-400 bg-emerald-500/15 ring-1 ring-emerald-400/40"
                        : "border-white/15 bg-[#141b2d] hover:border-white/30"
                    }`}
                  >
                    <span className="flex items-center gap-2 truncate">
                      {layer.icon}
                      <span className="truncate text-xs font-bold text-white">{layer.title}</span>
                    </span>
                    <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-200">
                      {count}
                    </span>
                  </button>
                </foreignObject>
              );
            })}

            {/* Rule Nodes */}
            {rulePositions.map(({ rule, x, y, h }) => {
              const highlighted = isRuleHighlighted(rule.rule_key, rule.scope_type);
              const selected = selection.type === "rule" && selection.ruleKey === rule.rule_key;
              const dot =
                rule.severity === "hard_blocker"
                  ? "bg-rose-400"
                  : rule.severity === "provisional"
                    ? "bg-amber-400"
                    : "bg-sky-400";
              return (
                <foreignObject key={rule.rule_key} x={x} y={y} width={nodeW.rule} height={h}>
                  <button
                    type="button"
                    onClick={() =>
                      setSelection(selected ? { type: "all" } : { type: "rule", ruleKey: rule.rule_key })
                    }
                    className={`flex h-full w-full items-center justify-between gap-2 rounded-xl border px-3 text-left transition ${
                      selected
                        ? "border-indigo-400 bg-indigo-500/20 ring-1 ring-indigo-400/40"
                        : highlighted
                          ? "border-white/15 bg-[#141b2d] hover:border-white/35"
                          : "border-white/5 bg-[#0e131f] opacity-40"
                    }`}
                  >
                    <span className="min-w-0">
                      <span className="flex items-center gap-1.5">
                        <span className={`h-2 w-2 rounded-full ${dot}`} />
                        <span className="font-mono text-[10px] font-bold text-indigo-300">{rule.clause_ref}</span>
                      </span>
                      <span className="block truncate text-xs font-bold text-white">{rule.title}</span>
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-slate-400">{rule.grace_period_days}d</span>
                  </button>
                </foreignObject>
              );
            })}

            {/* Person Nodes */}
            {personPositions.map(({ assignment, x, y, h }) => {
              const highlighted = isPersonHighlighted(assignment);
              const selected = selection.type === "person" && selection.assignmentId === assignment.id;
              return (
                <foreignObject key={assignment.id} x={x} y={y} width={nodeW.person} height={h}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelection(selected ? { type: "all" } : { type: "person", assignmentId: assignment.id });
                      onSelectAssignment?.(assignment);
                    }}
                    className={`flex h-full w-full items-center justify-between gap-2 rounded-xl border px-3 text-left transition ${
                      selected
                        ? "border-emerald-400 bg-emerald-500/15 ring-1 ring-emerald-400/40"
                        : highlighted
                          ? "border-white/15 bg-[#141b2d] hover:border-white/35"
                          : "border-white/5 bg-[#0e131f] opacity-40"
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <UserCheck className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span className="truncate text-xs font-bold text-white">{assignment.person_name}</span>
                    </span>
                    <ComplianceBadge status={assignment.status} />
                  </button>
                </foreignObject>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Trace Summary Footer */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/10 bg-[#141b2d] px-4 py-2.5 text-xs">
        <span className="font-medium text-slate-200">{traceSummary}</span>
        <span className="flex items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-400" /> Satisfied</span>
          <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-rose-400" /> Failing Gap</span>
        </span>
      </div>
    </div>
  );
}
