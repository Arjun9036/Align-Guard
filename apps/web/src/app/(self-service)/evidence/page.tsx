"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calendar, FileCheck, Upload } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplianceBadge } from "@/components/compliance-badge";
import { SpotlightCard } from "@/components/spotlight-card";
import { ToastBanner } from "@/components/toast-banner";
import { api, EvidenceItem, PersonItem } from "@/lib/api-client";

export default function EvidenceVaultPage() {
  const [persons, setPersons] = useState<PersonItem[]>([]);
  const [records, setRecords] = useState<EvidenceItem[]>([]);
  const [personId, setPersonId] = useState("");
  const [evidenceType, setEvidenceType] = useState("aws_saa_cert");
  const [file, setFile] = useState<File | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [ppl, ev] = await Promise.all([api.getPersons(), api.getEvidence()]);
      setPersons(ppl);
      setRecords(ev);
      if (!personId && ppl.length > 0) setPersonId(ppl[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evidence vault");
    }
  }, [personId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!personId) return;
    setError(null);
    try {
      if (file) {
        const fd = new FormData();
        fd.append("person_id", personId);
        fd.append("evidence_type", evidenceType);
        fd.append("validity_days", "365");
        fd.append("file", file);
        await api.uploadEvidenceFile(fd);
      } else {
        await api.submitEvidence({ person_id: personId, evidence_type: evidenceType, validity_days: 365 });
      }
      setFile(null);
      setToast(`'${evidenceType}' submitted - pending reviewer verification`);
      setTimeout(() => setToast(null), 3200);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evidence upload failed");
    }
  }

  async function handleReview(evidenceId: string, decision: "verified" | "rejected") {
    setError(null);
    setReviewingId(evidenceId);
    try {
      await api.reviewEvidence(evidenceId, decision);
      setToast(
        decision === "verified"
          ? "Evidence verified - assignments re-evaluated & tasks closed"
          : "Evidence rejected - person notified to resubmit"
      );
      setTimeout(() => setToast(null), 3200);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed (requires Compliance or Manager role)");
    } finally {
      setReviewingId(null);
    }
  }

  function computeRemainingPct(issuedIso: string, expiresIso: string | null): { daysLeft: number | null; pct: number } {
    if (!expiresIso) return { daysLeft: null, pct: 100 };
    const now = Date.now();
    const start = new Date(issuedIso).getTime();
    const end = new Date(expiresIso).getTime();
    const daysLeft = Math.ceil((end - now) / (1000 * 60 * 60 * 24));
    const total = Math.max(1, end - start);
    const pct = Math.max(0, Math.min(100, Math.round(((end - now) / total) * 100)));
    return { daysLeft, pct };
  }

  return (
    <AppShell title="Evidence Vault" subtitle="Upload certificates, NDAs, and training proofs with live expiration telemetry">
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <SpotlightCard className="p-6">
        <h2 className="text-base font-bold text-white">Upload Credential</h2>
        <p className="mt-1 text-xs text-slate-400">
          Uploads stay <span className="font-semibold text-amber-300">pending</span> until a Compliance or Manager reviewer verifies them below.
        </p>
        <form onSubmit={handleUpload} className="mt-4 grid gap-4 sm:grid-cols-4">
          <select value={personId} onChange={(e) => setPersonId(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
            {persons.map((p) => <option className="bg-[#0e131f]" key={p.id} value={p.id}>{p.full_name}</option>)}
          </select>
          <select value={evidenceType} onChange={(e) => setEvidenceType(e.target.value)} className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm text-white">
            <option className="bg-[#0e131f]" value="aws_saa_cert">AWS SAA Certification</option>
            <option className="bg-[#0e131f]" value="soc2_training">SOC2 Security Training</option>
            <option className="bg-[#0e131f]" value="mdm_enrolled">MDM Device Enrollment</option>
            <option className="bg-[#0e131f]" value="nda_signed">Signed Client NDA</option>
            <option className="bg-[#0e131f]" value="bg_check_standard">Standard Background Check</option>
            <option className="bg-[#0e131f]" value="bg_check_tier2">Enhanced (Tier 2) Background Check</option>
          </select>
          <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} className="rounded-xl border border-white/15 bg-white/5 p-1.5 text-xs text-slate-300" />
          <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 px-4 py-2 text-sm font-bold text-slate-950 hover:brightness-105">
            <Upload className="h-4 w-4" />
            Submit for Verification
          </button>
        </form>
      </SpotlightCard>

      <section className="mt-6">
        <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-slate-300">Credential Vault ({records.length})</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {records.map((r) => {
            const { daysLeft, pct } = computeRemainingPct(r.issued_at, r.expires_at);
            const barColor =
              daysLeft === null || daysLeft > 30 ? "bg-emerald-400" : daysLeft > 0 ? "bg-amber-400" : "bg-rose-400";
            return (
              <SpotlightCard key={r.id} className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/5 text-indigo-300 ring-1 ring-white/10">
                      <FileCheck className="h-4 w-4" />
                    </span>
                    <div>
                      <p className="text-sm font-bold text-white">{r.person_name}</p>
                      <p className="font-mono text-[11px] text-indigo-300">{r.evidence_type}</p>
                    </div>
                  </div>
                  <ComplianceBadge status={r.verification_status} />
                </div>

                <div className="mt-4">
                  <div className="flex justify-between text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Calendar className="h-3 w-3" /> {r.issued_at.slice(0, 10)}
                    </span>
                    <span className="font-mono font-semibold text-slate-200 tabular-nums">
                      {daysLeft === null ? "Perpetual" : daysLeft <= 0 ? "Expired" : `${daysLeft}d remaining`}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                    <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>

                {r.verification_status === "pending" && (
                  <div className="mt-4 flex gap-2">
                    <button
                      type="button"
                      disabled={reviewingId === r.id}
                      onClick={() => void handleReview(r.id, "verified")}
                      className="flex-1 rounded-lg bg-emerald-400/90 px-3 py-1.5 text-xs font-bold text-slate-950 hover:brightness-105 disabled:opacity-50"
                    >
                      Verify
                    </button>
                    <button
                      type="button"
                      disabled={reviewingId === r.id}
                      onClick={() => void handleReview(r.id, "rejected")}
                      className="flex-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-bold text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </SpotlightCard>
            );
          })}
        </div>
      </section>

      <ToastBanner message={toast} onDismiss={() => setToast(null)} />
    </AppShell>
  );
}
