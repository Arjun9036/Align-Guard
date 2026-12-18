"""Policy document, immutable version, and structured rule models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PolicyDocument(Base):
    __tablename__ = "policy_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scope_type: Mapped[str] = mapped_column(String(30), nullable=False)  # company | client | project
    scope_id: Mapped[str] = mapped_column(String(64), nullable=False)  # "company" or client_id/project_id
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    versions: Mapped[list["PolicyVersion"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="PolicyVersion.version_number"
    )


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("policy_documents.id"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft | in_review | active | superseded | rejected
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    diff_summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    appropriateness_report_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document: Mapped["PolicyDocument"] = relationship(back_populates="versions")
    rules: Mapped[list["PolicyRule"]] = relationship(back_populates="policy_version", cascade="all, delete-orphan")


class PolicyRule(Base):
    __tablename__ = "policy_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    policy_version_id: Mapped[str] = mapped_column(ForeignKey("policy_versions.id"), nullable=False)
    rule_key: Mapped[str] = mapped_column(String(100), nullable=False)  # Stable logical key across versions
    clause_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source_excerpt: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(60), default="security")
    severity: Mapped[str] = mapped_column(String(30), default="provisional")  # hard_blocker | provisional | advisory
    condition_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    evidence_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    validity_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grace_period_days: Mapped[int] = mapped_column(Integer, default=14)
    grandfathering_mode: Mapped[str] = mapped_column(String(40), default="none")  # none | existing_staff_exempt | waiver_required
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, default=False)

    policy_version: Mapped["PolicyVersion"] = relationship(back_populates="rules")
