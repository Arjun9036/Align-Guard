"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { api, AssignmentItem, NotificationItem, PersonItem } from "@/lib/api-client";

export default function SelfServiceChecklistPage() {
  const [persons, setPersons] = useState<PersonItem[]>([]);
  const [assignments, setAssignments] = useState<AssignmentItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [selectedPersonId, setSelectedPersonId] = useState("");

  useEffect(() => {
    void Promise.all([api.getPersons(), api.getAssignments(), api.getNotifications()]).then(([p, a, n]) => {
      setPersons(p);
      setAssignments(a);
      setNotifications(n);
      if (p.length > 0) setSelectedPersonId(p[0].id);
    });
  }, []);

  const myAssignments = assignments.filter((a) => a.person_id === selectedPersonId);
  const selectedPerson = persons.find((p) => p.id === selectedPersonId);
  const myNotifications = notifications.filter((n) => !selectedPerson || n.recipient_email === selectedPerson.email);

  return (
    <AppShell
      title="Personal Compliance Checklist"
      subtitle="View active project obligations, deadlines, and personalized notifications"
      actions={
        <Link href="/evidence" className="rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs hover:brightness-105">
          Upload Evidence
        </Link>
      }
    >
      <SpotlightCard className="mb-6 max-w-md p-4">
        <label htmlFor="chk-person" className="block text-[10px] font-bold uppercase tracking-widest text-slate-400">
          Viewing As Personnel
        </label>
        <select
          id="chk-person"
          value={selectedPersonId}
          onChange={(e) => setSelectedPersonId(e.target.value)}
          className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm font-medium text-white"
        >
          {persons.map((p) => (
            <option className="bg-[#0e131f]" key={p.id} value={p.id}>
              {p.full_name} ({p.person_type})
            </option>
          ))}
        </select>
      </SpotlightCard>

      <div className="grid gap-6 lg:grid-cols-2">
        <SpotlightCard className="p-6">
          <h2 className="text-base font-bold text-white">My Project Assignments & Tasks</h2>
          <div className="mt-4 space-y-3">
            {myAssignments.length === 0 ? (
              <p className="text-sm text-slate-400">No project assignments for this person.</p>
            ) : (
              myAssignments.map((a) => (
                <div key={a.id} className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold text-white">{a.project_name}</span>
                    <ComplianceBadge status={a.status} />
                  </div>
                  {a.open_tasks.length === 0 ? (
                    <p className="mt-2 font-medium text-emerald-400">All compliance requirements satisfied.</p>
                  ) : (
                    <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                      {a.open_tasks.map((t) => (
                        <li key={t.id}>
                          <strong className="font-mono text-indigo-300">[{t.clause_ref}]</strong> {t.title} — Due {t.due_at.slice(0, 10)}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))
            )}
          </div>
        </SpotlightCard>

        <SpotlightCard className="p-6">
          <h2 className="text-base font-bold text-white">My Compliance Inbox</h2>
          <div className="mt-4 space-y-3">
            {myNotifications.length === 0 ? (
              <p className="text-sm text-slate-400">No messages for this user.</p>
            ) : (
              myNotifications.map((n) => (
                <div key={n.id} className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                  <p className="font-bold text-white">{n.subject}</p>
                  <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-black/40 p-3 font-sans text-slate-300">{n.body}</pre>
                </div>
              ))
            )}
          </div>
        </SpotlightCard>
      </div>
    </AppShell>
  );
}
