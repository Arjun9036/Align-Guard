"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { AssignmentItem, PolicyVersionItem, ProjectSummary } from "@/lib/api-client";
import { SpotlightCard } from "@/components/spotlight-card";

const RADAR_AXES = [
  { key: "legal_nda", label: "Legal / NDA" },
  { key: "background_check", label: "BG Check" },
  { key: "security_training", label: "Security" },
  { key: "cloud_certification", label: "Cloud Cert" },
  { key: "device_mdm", label: "Device MDM" },
  { key: "work_location", label: "Residency" },
];

export function ComplianceTelemetry({
  projects,
  assignments,
  policies,
}: {
  projects: ProjectSummary[];
  assignments: AssignmentItem[];
  policies: PolicyVersionItem[];
}) {
  const [hoveredAxis, setHoveredAxis] = useState<string | null>(null);

  const activeRules = policies.filter((p) => p.status === "active").flatMap((p) => p.rules);
  const hardBlockers = activeRules.filter((r) => r.severity === "hard_blocker").length;
  const provisional = activeRules.filter((r) => r.severity === "provisional").length;
  const advisory = activeRules.filter((r) => r.severity === "advisory").length;
  const totalRules = Math.max(1, hardBlockers + provisional + advisory);

  // Compute live radar compliance score per domain based on open tasks across assignments
  const totalAssign = Math.max(1, assignments.length);
  const domainScores = RADAR_AXES.map((axis) => {
    const failing = assignments.filter((a) =>
      a.open_tasks.some(
        (t) =>
          t.rule_key === axis.key ||
          (axis.key === "legal_nda" && t.rule_key.includes("nda")) ||
          (axis.key === "cloud_certification" && t.rule_key.includes("cert"))
      )
    ).length;
    const score = Math.max(28, Math.round(((totalAssign - failing) / totalAssign) * 100));
    return { ...axis, score, failing };
  });

  // Hexagonal SVG radar geometry (240x210)
  const cx = 120;
  const cy = 105;
  const maxR = 68;
  const radarPoints = domainScores.map((d, i) => {
    const angle = (Math.PI * 2 * i) / domainScores.length - Math.PI / 2;
    const r = (d.score / 100) * maxR;
    return {
      ...d,
      x: cx + r * Math.cos(angle),
      y: cy + r * Math.sin(angle),
      lx: cx + (maxR + 24) * Math.cos(angle),
      ly: cy + (maxR + 18) * Math.sin(angle),
    };
  });

  const polygonStr = radarPoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const chartData = projects.slice(0, 5);

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      {/* Left: 6-Axis Compliance Radar */}
      <SpotlightCard className="p-6 lg:col-span-5" glowColor="rgba(52, 211, 153, 0.16)" delay={0.05}>
        <div className="flex items-center justify-between">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-widest text-emerald-400">Policy Domain Coverage</p>
            <h3 className="mt-0.5 text-sm font-bold text-white">6-Axis Compliance Radar</h3>
          </div>
          <span className="rounded-lg bg-white/5 px-2.5 py-1 font-mono text-[11px] font-bold text-slate-300 ring-1 ring-white/10">
            {hoveredAxis
              ? `${domainScores.find((d) => d.key === hoveredAxis)?.label}: ${domainScores.find((d) => d.key === hoveredAxis)?.score}%`
              : "Hover node"}
          </span>
        </div>

        <div className="mt-2 flex items-center justify-center">
          <svg viewBox="0 0 240 210" className="h-52 w-full max-w-[270px] overflow-visible">
            <defs>
              <linearGradient id="radarFill" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="rgba(52, 211, 153, 0.42)" />
                <stop offset="100%" stopColor="rgba(99, 102, 241, 0.35)" />
              </linearGradient>
            </defs>

            {/* Concentric Hex Rings */}
            {[0.35, 0.68, 1].map((scale) => {
              const pts = RADAR_AXES.map((_, i) => {
                const angle = (Math.PI * 2 * i) / RADAR_AXES.length - Math.PI / 2;
                return `${(cx + maxR * scale * Math.cos(angle)).toFixed(1)},${(cy + maxR * scale * Math.sin(angle)).toFixed(1)}`;
              }).join(" ");
              return <polygon key={scale} points={pts} fill="none" stroke="rgba(148,163,184,0.16)" strokeWidth="1" />;
            })}

            {/* Spoke lines */}
            {RADAR_AXES.map((_, i) => {
              const angle = (Math.PI * 2 * i) / RADAR_AXES.length - Math.PI / 2;
              return (
                <line
                  key={i}
                  x1={cx}
                  y1={cy}
                  x2={cx + maxR * Math.cos(angle)}
                  y2={cy + maxR * Math.sin(angle)}
                  stroke="rgba(148,163,184,0.14)"
                  strokeWidth="1"
                />
              );
            })}

            {/* Animated Compliance Polygon */}
            <motion.polygon
              initial={{ opacity: 0, scale: 0.7 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
              style={{ transformOrigin: `${cx}px ${cy}px` }}
              points={polygonStr}
              fill="url(#radarFill)"
              stroke="#34d399"
              strokeWidth="2"
            />

            {/* Interactive Vertices & Labels */}
            {radarPoints.map((pt) => (
              <g
                key={pt.key}
                onMouseEnter={() => setHoveredAxis(pt.key)}
                onMouseLeave={() => setHoveredAxis(null)}
                className="cursor-pointer"
              >
                <circle cx={pt.x} cy={pt.y} r={hoveredAxis === pt.key ? 5.5 : 3.5} fill="#34d399" stroke="#05070c" strokeWidth="1.5" />
                <text
                  x={pt.lx}
                  y={pt.ly}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  className="fill-slate-400 text-[9px] font-semibold uppercase tracking-wider"
                >
                  {pt.label}
                </text>
              </g>
            ))}
          </svg>
        </div>
      </SpotlightCard>

      {/* Right: Project Spectrum + Severity Split */}
      <SpotlightCard className="p-6 lg:col-span-7" glowColor="rgba(99, 102, 241, 0.16)" delay={0.1}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-widest text-indigo-400">Live Engine Telemetry</p>
            <h3 className="mt-0.5 text-sm font-bold text-white">Engagement Health & Rule Composition</h3>
          </div>
          <span className="rounded-lg bg-white/5 px-2.5 py-1 font-mono text-xs font-bold text-emerald-400 ring-1 ring-white/10 tabular-nums">
            {activeRules.length} Active Rules
          </span>
        </div>

        <div className="mt-5 grid gap-6 sm:grid-cols-2">
          {/* Project Bar Spectrum */}
          <div>
            <p className="text-[11px] font-semibold text-slate-400">Compliance by Engagement</p>
            <div className="mt-3 flex h-36 items-end gap-3 border-b border-white/10 pb-2">
              {chartData.length === 0 ? (
                <p className="m-auto text-xs text-slate-500">No projects</p>
              ) : (
                chartData.map((proj, idx) => {
                  const barColor =
                    proj.health_pct >= 80
                      ? "from-emerald-400 via-teal-400 to-cyan-300"
                      : proj.health_pct >= 50
                        ? "from-amber-400 to-yellow-300"
                        : "from-rose-500 to-pink-400";
                  return (
                    <div key={proj.id} className="flex h-full flex-1 flex-col items-center justify-end gap-1.5">
                      <span className="font-mono text-[10px] font-bold text-slate-200 tabular-nums">{proj.health_pct}%</span>
                      <div className="flex w-full max-w-[42px] flex-1 items-end rounded-t-xl bg-white/5 p-0.5 ring-1 ring-inset ring-white/5">
                        <motion.div
                          initial={{ height: 0 }}
                          animate={{ height: `${Math.max(14, proj.health_pct)}%` }}
                          transition={{ duration: 0.65, delay: idx * 0.08, ease: [0.16, 1, 0.3, 1] }}
                          className={`w-full rounded-t-lg bg-gradient-to-t ${barColor} shadow-[0_0_14px_rgba(52,211,153,0.22)]`}
                        />
                      </div>
                      <span className="w-full truncate text-center text-[10px] font-semibold text-slate-400" title={proj.name}>
                        {proj.name.split(" ")[0]}
                      </span>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Severity Composition */}
          <div className="flex flex-col justify-between">
            <p className="text-[11px] font-semibold text-slate-400">Compiled Rule Gates</p>
            <div className="mt-3 space-y-3.5">
              {[
                { label: "Hard Blockers (Day-1)", count: hardBlockers, pct: Math.round((hardBlockers / totalRules) * 100), color: "from-rose-500 to-pink-400" },
                { label: "Provisional (Grace Period)", count: provisional, pct: Math.round((provisional / totalRules) * 100), color: "from-amber-400 to-orange-400" },
                { label: "Advisory Signals", count: advisory, pct: Math.round((advisory / totalRules) * 100), color: "from-sky-400 to-indigo-400" },
              ].map((b) => (
                <div key={b.label}>
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-300">{b.label}</span>
                    <span className="font-mono font-bold text-white tabular-nums">
                      {b.count} · {b.pct}%
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-white/10">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${b.pct}%` }}
                      transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
                      className={`h-full rounded-full bg-gradient-to-r ${b.color}`}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </SpotlightCard>
    </div>
  );
}
