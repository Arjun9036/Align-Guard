"""Strict Pydantic schemas for AI Agent inputs and structured JSON outputs."""

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedRuleDTO(BaseModel):
    rule_key: str
    clause_ref: str
    title: str
    description: str = ""
    source_excerpt: str = ""
    category: Literal[
        "identity",
        "background_check",
        "certification",
        "training",
        "location",
        "legal_nda",
        "device_security",
        "tooling",
    ] = "security"
    severity: Literal["hard_blocker", "provisional", "advisory"] = "provisional"
    condition_json: dict = Field(default_factory=dict)
    evidence_type: str | None = None
    validity_days: int | None = None
    grace_period_days: int = 14
    grandfathering_mode: Literal["none", "existing_staff_exempt", "waiver_required"] = "none"
    is_ambiguous: bool = False


class PolicyExtractionResponse(BaseModel):
    rules: list[ExtractedRuleDTO]
    extraction_notes: list[str] = Field(default_factory=list)


class AppropriatenessFinding(BaseModel):
    severity: Literal["critical", "warning", "info"]
    finding_type: Literal["baseline_conflict", "legal_hr_risk", "contradiction", "ambiguity", "feasibility_risk"]
    rule_key: str
    clause_ref: str
    conflicting_rule_ref: str | None = None
    message: str
    recommendation: str
    source: Literal["rules", "ai"] = "rules"  # deterministic check vs. LLM reviewer


class AppropriatenessReport(BaseModel):
    overall_recommendation: Literal["approve", "approve_with_caution", "require_revision", "block_activation"]
    findings: list[AppropriatenessFinding] = Field(default_factory=list)
    summary: str


class NotificationBundle(BaseModel):
    employee_subject: str
    employee_message: str
    pm_summary_bullet_points: list[str] = Field(default_factory=list)
