"""Project assignments, evidence records, and deterministic evaluation snapshots."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProjectAssignment(Base):
    __tablename__ = "project_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    person_id: Mapped[str] = mapped_column(ForeignKey("persons.id"), nullable=False)
    entry_channel: Mapped[str] = mapped_column(String(40), default="applicant_application")  # applicant_application | manager_assignment
    assigned_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(40), default="applied"
    )  # applied | provisional | compliant | remediation_pending | non_compliant | blocked
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    person_id: Mapped[str] = mapped_column(ForeignKey("persons.id"), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(80), nullable=False)
    document_uri: Mapped[str] = mapped_column(String(500), default="")
    verification_status: Mapped[str] = mapped_column(
        String(30), default="verified"
    )  # pending | verified | rejected | expired
    verified_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ComplianceEvaluation(Base):
    __tablename__ = "compliance_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assignment_id: Mapped[str] = mapped_column(ForeignKey("project_assignments.id"), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), default="initial_gate")  # initial_gate | policy_change | scheduled_check | manual
    policy_version_stack_json: Mapped[list] = mapped_column(JSON, default=list)
    overall_status: Mapped[str] = mapped_column(String(30), nullable=False)  # COMPLIANT | PROVISIONAL | BLOCKED | NON_COMPLIANT
    rule_results_json: Mapped[list] = mapped_column(JSON, default=list)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
