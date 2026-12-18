/** Typed REST client for AlignGuard FastAPI backend with persisted RBAC session. */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";
const TOKEN_KEY = "alignguard_jwt";
const ROLE_KEY = "alignguard_role";

export function getStoredRole(): string {
  if (typeof window === "undefined") return "admin";
  return window.localStorage.getItem(ROLE_KEY) || "admin";
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAuthSession(token: string | null, role: string) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(ROLE_KEY, role);
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const token = getStoredToken();
  const role = getStoredRole();

  const headers: Record<string, string> = {
    "X-AlignGuard-Role": role,
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...((init?.headers as Record<string, string>) || {}),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export interface DashboardSummary {
  clients_count: number;
  projects_count: number;
  persons_count: number;
  assignments_count: number;
  compliance_rate_pct: number;
  pending_policy_reviews: number;
  pending_waivers: number;
  open_remediation_tasks: number;
  overdue_tasks: number;
}

export interface ClientItem {
  id: string;
  name: string;
  industry: string;
}

export interface ProjectSummary {
  id: string;
  client_id: string;
  client_name: string;
  name: string;
  description: string;
  duration_months: number;
  status: string;
  total_assigned: number;
  compliant_count: number;
  health_pct: number;
}

export interface ClientOnboardResponse {
  client: ClientItem;
  project: ProjectSummary;
  msa_policy: PolicyVersionItem | null;
  project_policy: PolicyVersionItem;
}

export interface PersonItem {
  id: string;
  full_name: string;
  email: string;
  person_type: "applicant" | "employee";
  role_title: string;
  attributes_json: Record<string, unknown>;
}

export interface AssignmentItem {
  id: string;
  project_id: string;
  project_name: string;
  person_id: string;
  person_name: string;
  person_type: string;
  entry_channel: "applicant_application" | "manager_assignment";
  assigned_by: string | null;
  status: string;
  assigned_at: string;
  open_tasks: Array<{
    id: string;
    rule_key: string;
    clause_ref: string;
    title: string;
    instructions: string;
    severity: string;
    status: string;
    due_at: string;
    escalation_level: number;
    evidence_type?: string | null;
  }>;
}

export interface EvaluationResponse {
  assignment_id: string;
  person_name: string;
  entry_channel: string;
  assignment_status: string;
  overall_status: "COMPLIANT" | "PROVISIONAL" | "BLOCKED";
  rule_results: Array<{
    rule_key: string;
    clause_ref: string;
    title: string;
    severity: string;
    status: string;
    reason: string;
    remediation_hint?: string | null;
  }>;
  gaps: Array<{
    rule_key: string;
    clause_ref: string;
    title: string;
    severity: string;
    reason: string;
    remediation_hint?: string | null;
  }>;
}

export interface EffectivePolicyStack {
  project_id: string;
  version_stack: Array<{
    document_id: string;
    title: string;
    scope_type: string;
    version_id: string;
    version_number: number;
  }>;
  compiled_rules: Array<{
    rule_key: string;
    clause_ref: string;
    title: string;
    scope_type: string;
    severity: string;
    grace_period_days: number;
    grandfathering_mode: string;
    evidence_type: string | null;
  }>;
}

export interface PolicyVersionItem {
  id: string;
  document_id: string;
  title: string;
  scope_type: string;
  scope_id: string;
  version_number: number;
  status: string;
  effective_at: string | null;
  approved_by?: string | null;
  diff_summary_json: {
    summary?: string;
    added?: Array<{ rule_key: string; title: string; severity: string }>;
    removed?: Array<{ rule_key: string; title: string }>;
    tightened?: Array<{ rule_key: string; title: string }>;
  } | null;
  appropriateness_report_json: {
    overall_recommendation: string;
    summary: string;
    findings: Array<{
      severity: string;
      finding_type: string;
      clause_ref: string;
      message: string;
      recommendation: string;
    }>;
  } | null;
  rules: Array<{
    rule_key: string;
    clause_ref: string;
    title: string;
    severity: string;
    grace_period_days: number;
  }>;
}

export interface EvidenceItem {
  id: string;
  person_id: string;
  person_name: string;
  evidence_type: string;
  document_uri: string;
  verification_status: string;
  verified_by: string | null;
  issued_at: string;
  expires_at: string | null;
}

export interface TaskItem {
  id: string;
  assignment_id: string;
  rule_key: string;
  clause_ref: string;
  title: string;
  instructions: string;
  severity: string;
  status: string;
  due_at: string;
  escalation_level: number;
}

export interface WaiverItem {
  id: string;
  assignment_id: string;
  rule_key: string;
  waiver_type: string;
  justification: string;
  requested_by: string;
  approved_by: string | null;
  status: string;
  expires_at: string | null;
}

export interface NotificationItem {
  id: string;
  recipient_email: string;
  recipient_role: string;
  channel: string;
  subject: string;
  body: string;
  sent_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_id: string;
  actor_type: string;
  action: string;
  entity_type: string;
  entity_id: string;
  payload_json: Record<string, unknown>;
  created_at: string;
}

export const api = {
  login: (payload: { user_id: string; full_name: string; role: string }) =>
    request<{ access_token: string; user: { user_id: string; full_name: string; role: string } }>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSummary: () => request<DashboardSummary>("/dashboard/summary"),
  getClients: () => request<ClientItem[]>("/clients"),
  createClient: (payload: { name: string; industry: string }) =>
    request<ClientItem>("/clients", { method: "POST", body: JSON.stringify(payload) }),
  onboardClient: (payload: {
    company_name: string;
    industry: string;
    project_name: string;
    project_description: string;
    duration_months: number;
    msa_policy_title?: string;
    msa_policy_text?: string;
    project_policy_title: string;
    project_policy_text: string;
    auto_activate: boolean;
  }) =>
    request<ClientOnboardResponse>("/clients/onboard", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getProjects: () => request<ProjectSummary[]>("/projects"),
  createProject: (payload: { client_id: string; name: string; description: string; duration_months?: number }) =>
    request<ProjectSummary>("/projects", { method: "POST", body: JSON.stringify(payload) }),
  getPersons: () => request<PersonItem[]>("/persons"),
  createPerson: (payload: {
    full_name: string;
    email: string;
    person_type: "applicant" | "employee";
    role_title: string;
    attributes_json: Record<string, unknown>;
  }) =>
    request<PersonItem>("/persons", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAssignments: () => request<AssignmentItem[]>("/assignments"),
  evaluateAssignment: (payload: {
    project_id: string;
    person_id: string;
    entry_channel: "applicant_application" | "manager_assignment";
    assigned_by?: string;
  }) =>
    request<EvaluationResponse>("/assignments/evaluate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPolicies: () => request<PolicyVersionItem[]>("/policies"),
  getEffectiveProjectPolicy: (projectId: string) =>
    request<EffectivePolicyStack>(`/policies/project/${projectId}/effective`),
  ingestPolicy: (payload: {
    scope_type: "company" | "client" | "project";
    scope_id: string;
    title: string;
    raw_text: string;
  }) =>
    request<{ version: PolicyVersionItem }>("/policies/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  ingestPolicyFile: (formData: FormData) =>
    request<{ version: PolicyVersionItem }>("/policies/ingest-file", {
      method: "POST",
      body: formData,
    }),
  decidePolicy: (versionId: string, decision: "approve" | "reject", approvedBy = "Compliance Lead", notes = "") =>
    request<{ version: PolicyVersionItem; impact: Record<string, unknown> | null }>(
      `/policies/${versionId}/decision`,
      {
        method: "POST",
        body: JSON.stringify({ decision, approved_by: approvedBy, notes }),
      }
    ),
  getEvidence: (personId?: string) =>
    request<EvidenceItem[]>(personId ? `/evidence?person_id=${encodeURIComponent(personId)}` : "/evidence"),
  submitEvidence: (payload: {
    person_id: string;
    evidence_type: string;
    validity_days?: number;
    verification_status?: "pending" | "verified";
  }) =>
    request<Record<string, unknown>>("/evidence", {
      method: "POST",
      body: JSON.stringify({ verification_status: "pending", ...payload }),
    }),
  reviewEvidence: (evidenceId: string, decision: "verified" | "rejected", notes = "") =>
    request<Record<string, unknown>>(`/evidence/${evidenceId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, notes }),
    }),
  uploadEvidenceFile: (formData: FormData) =>
    request<Record<string, unknown>>("/evidence/upload", {
      method: "POST",
      body: formData,
    }),
  getTasks: () => request<TaskItem[]>("/tasks"),
  getWaivers: () => request<WaiverItem[]>("/waivers"),
  requestWaiver: (payload: {
    assignment_id: string;
    rule_key: string;
    waiver_type: "temporary_extension" | "permanent_exemption";
    justification: string;
    requested_by: string;
    extension_days?: number;
  }) =>
    request<WaiverItem>("/waivers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  decideWaiver: (waiverId: string, decision: "approved" | "rejected") =>
    request<Record<string, unknown>>(`/waivers/${waiverId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, approved_by: "Account Sponsor" }),
    }),
  runSweep: () => request<Record<string, unknown>>("/monitoring/sweep", { method: "POST" }),
  getNotifications: () => request<NotificationItem[]>("/notifications"),
  getAuditLogs: () => request<AuditLogItem[]>("/audit-logs"),
};
