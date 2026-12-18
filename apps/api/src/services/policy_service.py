"""Policy Ingestion, Appropriateness Review (HITL), Versioning, and Activation service."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.appropriateness_agent import evaluate_policy_appropriateness
from agents.extraction_agent import extract_rules_from_text
from core.policy_compiler import CompiledRule, compute_policy_diff
from db.models.organization import Project
from db.models.policy import PolicyDocument, PolicyRule, PolicyVersion
from schemas.agent_outputs import ExtractedRuleDTO
from services.audit_service import record_audit_event
from workflows.policy_change_job import run_policy_change_impact


class PolicyStateError(Exception):
    """Raised when a policy decision is not allowed in the version's current state (HTTP 409)."""


def _rules_to_dicts(rules: list[PolicyRule]) -> list[dict]:
    return [
        {
            "id": r.id,
            "rule_key": r.rule_key,
            "clause_ref": r.clause_ref,
            "title": r.title,
            "description": r.description,
            "source_excerpt": r.source_excerpt,
            "category": r.category,
            "severity": r.severity,
            "condition_json": r.condition_json,
            "evidence_type": r.evidence_type,
            "validity_days": r.validity_days,
            "grace_period_days": r.grace_period_days,
            "grandfathering_mode": r.grandfathering_mode,
            "is_ambiguous": r.is_ambiguous,
        }
        for r in rules
    ]


def _load_parent_and_existing_rules(db: Session, scope_type: str, scope_id: str) -> tuple[list[CompiledRule], list[CompiledRule]]:
    """Gather active baseline/MSA rules and existing project rules for appropriateness auditing."""
    baseline_rules: list[CompiledRule] = []
    existing_rules: list[CompiledRule] = []

    docs = db.scalars(select(PolicyDocument)).all()
    client_id = None
    if scope_type == "project":
        proj = db.get(Project, scope_id)
        client_id = proj.client_id if proj else None

    for doc in docs:
        active_ver = db.scalar(
            select(PolicyVersion)
            .where(PolicyVersion.document_id == doc.id, PolicyVersion.status == "active")
            .order_by(PolicyVersion.version_number.desc())
        )
        if not active_ver:
            continue

        for r in active_ver.rules:
            cr = CompiledRule(
                id=r.id,
                policy_version_id=active_ver.id,
                scope_type=doc.scope_type,
                scope_id=doc.scope_id,
                rule_key=r.rule_key,
                clause_ref=r.clause_ref,
                title=r.title,
                description=r.description,
                category=r.category,
                severity=r.severity,
                condition_json=r.condition_json,
                evidence_type=r.evidence_type,
                validity_days=r.validity_days,
                grace_period_days=r.grace_period_days,
                grandfathering_mode=r.grandfathering_mode,
                is_ambiguous=r.is_ambiguous,
            )
            if doc.scope_type == "company" or (doc.scope_type == "client" and doc.scope_id == client_id):
                baseline_rules.append(cr)
            if doc.scope_type == scope_type and doc.scope_id == scope_id:
                existing_rules.append(cr)

    return baseline_rules, existing_rules


def ingest_policy_draft(
    db: Session,
    *,
    scope_type: str,
    scope_id: str,
    title: str,
    raw_text: str,
    rules_override: list[ExtractedRuleDTO] | None = None,
    auto_activate: bool = False,
) -> dict:
    """
    Create or version a PolicyDocument:
    1. Extract structured PolicyRules (or use explicit structured override).
    2. Compute diff against currently active version (if updating).
    3. Run Policy Appropriateness Agent -> generate AppropriatenessReport.
    4. Put in 'in_review' (HITL) unless auto_activate=True and report has no critical issues.
    """
    doc = db.scalar(
        select(PolicyDocument).where(
            PolicyDocument.scope_type == scope_type,
            PolicyDocument.scope_id == scope_id,
            PolicyDocument.title == title,
        )
    )
    if not doc:
        doc = PolicyDocument(scope_type=scope_type, scope_id=scope_id, title=title)
        db.add(doc)
        db.flush()

    latest_ver = db.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.document_id == doc.id)
        .order_by(PolicyVersion.version_number.desc())
    )
    next_num = (latest_ver.version_number + 1) if latest_ver else 1

    active_ver = db.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.document_id == doc.id, PolicyVersion.status == "active")
        .order_by(PolicyVersion.version_number.desc())
    )

    extracted = rules_override if rules_override is not None else extract_rules_from_text(raw_text).rules
    parent_rules, existing_rules = _load_parent_and_existing_rules(db, scope_type, scope_id)

    report = evaluate_policy_appropriateness(
        proposed_scope_type=scope_type,
        proposed_rules=extracted,
        parent_baseline_rules=parent_rules,
        existing_project_rules=existing_rules,
    )

    old_rule_dicts = _rules_to_dicts(active_ver.rules) if active_ver else []
    new_rule_dicts = [r.model_dump() for r in extracted]
    diff_summary = compute_policy_diff(old_rule_dicts, new_rule_dicts) if active_ver else {
        "added": [{"rule_key": r["rule_key"], "title": r["title"], "severity": r["severity"]} for r in new_rule_dicts],
        "removed": [],
        "modified": [],
        "tightened": [],
        "summary": f"Initial policy version ({len(new_rule_dicts)} rules)",
    }

    version = PolicyVersion(
        document_id=doc.id,
        version_number=next_num,
        raw_text=raw_text,
        status="in_review",
        diff_summary_json=diff_summary,
        appropriateness_report_json=report.model_dump(),
    )
    db.add(version)
    db.flush()

    for r in extracted:
        db.add(
            PolicyRule(
                policy_version_id=version.id,
                rule_key=r.rule_key,
                clause_ref=r.clause_ref,
                title=r.title,
                description=r.description,
                source_excerpt=r.source_excerpt,
                category=r.category,
                severity=r.severity,
                condition_json=r.condition_json,
                evidence_type=r.evidence_type,
                validity_days=r.validity_days,
                grace_period_days=r.grace_period_days,
                grandfathering_mode=r.grandfathering_mode,
                is_ambiguous=r.is_ambiguous,
            )
        )

    record_audit_event(
        db,
        actor_id="appropriateness_agent",
        actor_type="agent",
        action="policy_draft_audited",
        entity_type="PolicyVersion",
        entity_id=version.id,
        payload={
            "scope_type": scope_type,
            "scope_id": scope_id,
            "version_number": next_num,
            "recommendation": report.overall_recommendation,
            "findings_count": len(report.findings),
        },
    )
    db.flush()

    impact_result = None
    if auto_activate and report.overall_recommendation != "block_activation":
        impact_result = approve_and_activate_policy(db, version_id=version.id, approved_by="System Seed")

    db.commit()
    db.refresh(version)

    return {
        "version": serialize_policy_version(db, version),
        "impact": impact_result,
    }


def approve_and_activate_policy(
    db: Session,
    *,
    version_id: str,
    approved_by: str,
    decision: str = "approve",
    notes: str = "",
) -> dict | None:
    """Human-in-the-loop approval & activation, triggering Change Impact re-evaluation if an update."""
    version = db.get(PolicyVersion, version_id)
    if not version:
        raise ValueError(f"PolicyVersion '{version_id}' not found")

    # Only drafts awaiting review can be decided. This makes the endpoint safe against double-clicks
    # and retries (no duplicate re-evaluation or duplicate notices) and stops a rejected or superseded
    # version from being re-activated.
    if version.status != "in_review":
        raise PolicyStateError(
            f"PolicyVersion v{version.version_number} is '{version.status}'; only 'in_review' drafts can be decided."
        )
    if decision not in ("approve", "reject"):
        raise PolicyStateError(f"Unknown decision '{decision}' (use 'approve' or 'reject').")

    doc = version.document
    report = version.appropriateness_report_json or {}
    is_override = decision == "approve" and report.get("overall_recommendation") == "block_activation"
    if is_override and not (notes or "").strip():
        raise PolicyStateError(
            "The Appropriateness Agent recommended blocking this draft. "
            "Approving it is a human override and requires justification notes."
        )

    if decision == "reject":
        version.status = "rejected"
        version.approved_by = approved_by
        record_audit_event(
            db,
            actor_id=approved_by,
            actor_type="user",
            action="policy_version_rejected",
            entity_type="PolicyVersion",
            entity_id=version.id,
            payload={"notes": notes},
        )
        db.commit()
        return {"status": "rejected"}

    previous_active = db.scalar(
        select(PolicyVersion).where(
            PolicyVersion.document_id == doc.id,
            PolicyVersion.status == "active",
            PolicyVersion.id != version.id,
        )
    )
    if previous_active and previous_active.version_number > version.version_number:
        raise PolicyStateError(
            f"A newer version (v{previous_active.version_number}) is already active; "
            f"v{version.version_number} is stale. Re-submit the changes as a new draft."
        )
    if previous_active:
        previous_active.status = "superseded"

    now = datetime.now(timezone.utc)
    version.status = "active"
    version.effective_at = now
    version.approved_by = approved_by

    record_audit_event(
        db,
        actor_id=approved_by,
        actor_type="user",
        action="policy_version_activated",
        entity_type="PolicyVersion",
        entity_id=version.id,
        payload={
            "document_title": doc.title,
            "version_number": version.version_number,
            "notes": notes,
            "human_override_of_block": is_override,
        },
    )
    db.flush()

    impact = run_policy_change_impact(
        db,
        scope_type=doc.scope_type,
        scope_id=doc.scope_id,
        diff_summary=version.diff_summary_json or {},
        now=now,
    )
    db.commit()
    return impact


def serialize_policy_version(db: Session, version: PolicyVersion) -> dict:
    doc = version.document
    return {
        "id": version.id,
        "document_id": doc.id,
        "title": doc.title,
        "scope_type": doc.scope_type,
        "scope_id": doc.scope_id,
        "version_number": version.version_number,
        "status": version.status,
        "effective_at": version.effective_at.isoformat() if version.effective_at else None,
        "diff_summary_json": version.diff_summary_json,
        "appropriateness_report_json": version.appropriateness_report_json,
        "approved_by": version.approved_by,
        "rules": _rules_to_dicts(version.rules),
    }
