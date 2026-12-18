"""API request and response Pydantic schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from schemas.agent_outputs import AppropriatenessReport, ExtractedRuleDTO


class PolicyIngestRequest(BaseModel):
    scope_type: Literal["company", "client", "project"]
    scope_id: str
    title: str
    raw_text: str
    rules_override: list[ExtractedRuleDTO] | None = None


class PolicyApprovalRequest(BaseModel):
    approved_by: str = "Compliance Reviewer"
    decision: Literal["approve", "reject"] = "approve"
    notes: str = ""


class PolicyVersionResponse(BaseModel):
    id: str
    document_id: str
    title: str
    scope_type: str
    scope_id: str
    version_number: int
    status: str
    effective_at: datetime | None
    diff_summary_json: dict | None
    appropriateness_report_json: dict | None
    rules: list[dict]


class AssignmentEvaluateRequest(BaseModel):
    project_id: str
    person_id: str
    entry_channel: Literal["applicant_application", "manager_assignment"] = "applicant_application"
    assigned_by: str | None = None


class EvidenceCreateRequest(BaseModel):
    person_id: str
    evidence_type: str
    document_uri: str = "vault://uploaded-doc.pdf"
    verification_status: Literal["pending", "verified", "rejected"] = "verified"
    verified_by: str | None = "Compliance Ops"
    validity_days: int | None = 365


class EvidenceReviewRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    notes: str = ""


class WaiverCreateRequest(BaseModel):
    assignment_id: str
    rule_key: str
    waiver_type: Literal["temporary_extension", "permanent_exemption"] = "temporary_extension"
    justification: str
    requested_by: str
    extension_days: int | None = 30


class WaiverDecisionRequest(BaseModel):
    approved_by: str = "Account Manager"
    decision: Literal["approved", "rejected"] = "approved"


class PersonCreateRequest(BaseModel):
    full_name: str
    email: str
    person_type: Literal["applicant", "employee"]
    role_title: str = "Cloud Engineer"
    attributes_json: dict = Field(default_factory=dict)


class ClientCreateRequest(BaseModel):
    name: str
    industry: str = "Technology"


class ProjectCreateRequest(BaseModel):
    client_id: str
    name: str
    description: str = ""
    duration_months: int = 18


class ClientOnboardRequest(BaseModel):
    company_name: str
    industry: str = "Technology"
    project_name: str
    project_description: str = ""
    duration_months: int = 18
    msa_policy_title: str | None = None
    msa_policy_text: str | None = None
    project_policy_title: str = "Initial Project SOW Policy"
    project_policy_text: str
    auto_activate: bool = True


class AppropriatenessCheckRequest(BaseModel):
    report: AppropriatenessReport | None = None
