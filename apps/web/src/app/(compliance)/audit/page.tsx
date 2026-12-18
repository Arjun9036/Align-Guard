"use client";

import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { SpotlightCard } from "@/components/spotlight-card";
import { api, AuditLogItem } from "@/lib/api-client";

export default function AuditLogPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void api
      .getAuditLogs()
      .then(setLogs)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load audit logs"));
  }, []);

  const filtered = logs.filter((l) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      l.action.toLowerCase().includes(q) ||
      l.actor_id.toLowerCase().includes(q) ||
      l.entity_type.toLowerCase().includes(q)
    );
  });

  return (
    <AppShell title="Immutable Audit Ledger" subtitle="Append-only event timeline across policies, evaluations, waivers, and escalations">
      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : (
        <SpotlightCard className="p-6">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
            <div className="relative w-full max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                placeholder="Filter by action, actor, or entity..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-white/5 py-2 pl-9 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-emerald-400 focus:outline-none"
              />
            </div>
            <span className="rounded-full bg-white/10 px-3 py-1 font-mono text-xs font-bold text-slate-200 tabular-nums">
              {filtered.length} event(s)
            </span>
          </div>

          <ol className="relative space-y-3 border-l border-white/15 pl-5">
            {filtered.map((l) => (
              <li key={l.id} className="relative rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                <span className="absolute -left-[25px] top-4 h-2.5 w-2.5 rounded-full border-2 border-[#0e131f] bg-emerald-400 shadow-[0_0_8px_#34d399]" />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-bold text-emerald-300">{l.action}</span>
                    <span className="ml-2 text-slate-400">
                      by <strong className="text-slate-200">{l.actor_id}</strong> ({l.actor_type}) · {l.entity_type}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500">{l.created_at.slice(0, 19).replace("T", " ")}</span>
                </div>
                <pre className="mt-2 overflow-x-auto rounded-lg bg-black/40 p-2.5 font-mono text-[11px] text-slate-300">
                  {JSON.stringify(l.payload_json)}
                </pre>
              </li>
            ))}
          </ol>
        </SpotlightCard>
      )}
    </AppShell>
  );
}
