"use client";

import React, { useEffect, useState } from "react";
import { GitCompare, Mail } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { api, AssignmentItem, NotificationItem, PolicyVersionItem } from "@/lib/api-client";

export default function ChangeImpactPage() {
  const [policies, setPolicies] = useState<PolicyVersionItem[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  useEffect(() => {
    void Promise.all([api.getPolicies(), api.getAssignments(), api.getNotifications()]).then(([p, a, n]) => {
      setPolicies(p);
      setAssignments(a);
      setNotifications(n);
    });
  }, []);

  const updatedVersions = policies.filter((p) => p.version_number > 1 && p.status === "active");
  const impacted = assignments.filter((a) => a.open_tasks.length > 0);

  return (
    <AppShell title="Policy Change Impact" subtitle="Version diffs, impacted project personnel, and outbound remediation notices">
      <div className="grid gap-6 lg:grid-cols-2">
        <SpotlightCard className="p-6" glowColor="rgba(129, 140, 248, 0.14)">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-indigo-400" />
            <h2 className="text-base font-bold text-white">Activated Policy Updates (v2+)</h2>
          </div>
          <div className="mt-4 space-y-3">
            {updatedVersions.length === 0 ? (
              <p className="text-sm text-slate-400">No mid-project policy updates activated yet.</p>
            ) : (
              updatedVersions.map((pv) => (
                <div key={pv.id} className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">{pv.title} (v{pv.version_number})</span>
                    <ComplianceBadge status={pv.status} />
                  </div>
                  <p className="mt-1 text-slate-400">{pv.diff_summary_json?.summary}</p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {pv.diff_summary_json?.added?.map((r) => (
                      <span key={r.rule_key} className="rounded-lg border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 font-medium text-emerald-300">
                        + {r.title}
                      </span>
                    ))}
                    {pv.diff_summary_json?.tightened?.map((r) => (
                      <span key={r.rule_key} className="rounded-lg border border-amber-400/30 bg-amber-500/15 px-2 py-0.5 font-medium text-amber-300">
                        ~ {r.title}
                      </span>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </SpotlightCard>

        <SpotlightCard className="p-6" glowColor="rgba(251, 191, 36, 0.14)">
          <h2 className="text-base font-bold text-white">Personnel Requiring Remediation ({impacted.length})</h2>
          <div className="mt-4 space-y-3">
            {impacted.length === 0 ? (
              <p className="text-sm text-slate-400">All assigned personnel are currently compliant.</p>
            ) : (
              impacted.map((a) => (
                <div key={a.id} className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">{a.person_name} · {a.project_name}</span>
                    <ComplianceBadge status={a.status} />
                  </div>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                    {a.open_tasks.map((t) => (
                      <li key={t.id}>
                        <strong className="font-mono text-indigo-300">[{t.clause_ref}]</strong> {t.title} — Due {t.due_at.slice(0, 10)}
                      </li>
                    ))}
                  </ul>
                </div>
              ))
            )}
          </div>
        </SpotlightCard>
      </div>

      <SpotlightCard className="mt-6 p-6" glowColor="rgba(52, 211, 153, 0.14)">
        <div className="flex items-center gap-2">
          <Mail className="h-4 w-4 text-emerald-400" />
          <h2 className="text-base font-bold text-white">Dispatched Remediation & Escalation Notices</h2>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {notifications.length === 0 ? (
            <p className="text-sm text-slate-400">No notifications dispatched yet.</p>
          ) : (
            notifications.map((n) => (
              <div key={n.id} className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                <div className="flex items-center justify-between font-bold text-white">
                  <span>{n.subject}</span>
                  <span className="rounded-md bg-white/10 px-2 py-0.5 text-[10px] uppercase text-slate-300">{n.channel}</span>
                </div>
                <p className="mt-0.5 text-slate-400">To: {n.recipient_email}</p>
                <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-black/40 p-3 font-sans text-slate-300">{n.body}</pre>
              </div>
            ))
          )}
        </div>
      </SpotlightCard>
    </AppShell>
  );
}
