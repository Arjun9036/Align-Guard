"""Evidence Vault, Waiver Requests, Expiry Monitoring, and SLA Escalation service."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models.compliance import EvidenceRecord, ProjectAssignment
from db.models.governance import RemediationTask, WaiverRequest
from db.models.organization import Person, Project
from services.assignment_service import evaluate_assignment
from services.audit_service import record_audit_event
from services.notification_service import dispatch_notification


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def add_evidence_and_reevaluate(
    db: Session,
    *,
    person_id: str,
    evidence_type: str,
    document_uri: str,
    verification_status: str = "verified",
    verified_by: str | None = "Compliance Ops",
    validity_days: int | None = 365,
) -> dict:
    """Record new evidence in the vault and re-evaluate all active assignments for the person."""
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=validity_days)) if validity_days else None

    record = EvidenceRecord(
        person_id=person_id,
        evidence_type=evidence_type,
        document_uri=document_uri,
        verification_status=verification_status,
        verified_by=verified_by,
        issued_at=now,
        expires_at=expires_at,
    )
    db.add(record)
    db.flush()

    record_audit_event(
        db,
        actor_id=verified_by or person_id,
        actor_type="user",
        action="evidence_recorded",
        entity_type="EvidenceRecord",
        entity_id=record.id,
        payload={"person_id": person_id, "evidence_type": evidence_type, "status": verification_status},
    )

    assignments = db.scalars(select(ProjectAssignment).where(ProjectAssignment.person_id == person_id)).all()
    reevaluated = []
    for assignment in assignments:
        # Close matching remediation tasks if verified
        if verification_status == "verified":
            tasks = db.scalars(
                select(RemediationTask).where(
                    RemediationTask.assignment_id == assignment.id,
                    RemediationTask.status.in_(["open", "overdue"]),
                )
            ).all()
            res = evaluate_assignment(db, assignment=assignment, trigger_type="manual", is_existing_staff=True, now=now)
            failed_keys = {g["rule_key"] for g in res["gaps"]}
            for t in tasks:
                if t.rule_key not in failed_keys:
                    t.status = "completed"
            reevaluated.append(res)

    db.commit()
    return {
        "evidence_id": record.id,
        "evidence_type": record.evidence_type,
        "verification_status": record.verification_status,
        "expires_at": record.expires_at.isoformat() if record.expires_at else None,
        "reevaluated_assignments": reevaluated,
    }


def create_waiver_request(
    db: Session,
    *,
    assignment_id: str,
    rule_key: str,
    waiver_type: str,
    justification: str,
    requested_by: str,
    extension_days: int | None = 30,
) -> WaiverRequest:
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=extension_days)
        if waiver_type == "temporary_extension" and extension_days
        else None
    )
    waiver = WaiverRequest(
        assignment_id=assignment_id,
        rule_key=rule_key,
        waiver_type=waiver_type,
        justification=justification,
        requested_by=requested_by,
        expires_at=expires_at,
        status="pending",
    )
    db.add(waiver)
    db.flush()
    record_audit_event(
        db,
        actor_id=requested_by,
        actor_type="user",
        action="waiver_requested",
        entity_type="WaiverRequest",
        entity_id=waiver.id,
        payload={"assignment_id": assignment_id, "rule_key": rule_key, "waiver_type": waiver_type},
    )
    db.commit()
    return waiver


def decide_waiver_request(db: Session, *, waiver_id: str, approved_by: str, decision: str) -> dict:
    waiver = db.get(WaiverRequest, waiver_id)
    if not waiver:
        raise ValueError(f"WaiverRequest '{waiver_id}' not found")

    waiver.status = decision
    waiver.approved_by = approved_by

    record_audit_event(
        db,
        actor_id=approved_by,
        actor_type="user",
        action=f"waiver_{decision}",
        entity_type="WaiverRequest",
        entity_id=waiver.id,
        payload={"rule_key": waiver.rule_key, "assignment_id": waiver.assignment_id},
    )

    assignment = db.get(ProjectAssignment, waiver.assignment_id)
    eval_result = None
    if assignment and decision == "approved":
        tasks = db.scalars(
            select(RemediationTask).where(
                RemediationTask.assignment_id == assignment.id,
                RemediationTask.rule_key == waiver.rule_key,
                RemediationTask.status.in_(["open", "overdue"]),
            )
        ).all()
        for t in tasks:
            t.status = "waived"
        eval_result = evaluate_assignment(db, assignment=assignment, trigger_type="manual", is_existing_staff=True)

    db.commit()
    return {
        "waiver_id": waiver.id,
        "status": waiver.status,
        "approved_by": waiver.approved_by,
        "evaluation": eval_result,
    }


def run_monitoring_sweep(db: Session, *, now: datetime | None = None) -> dict:
    """
    Workflow 4: Continuous Monitoring, Expiry & Escalations:
    - Detect expiring evidence (within 30 days) and expired evidence.
    - Detect overdue RemediationTasks -> escalate to PM/AM & mark assignment non_compliant.
    """
    sweep_time = _utc(now) or datetime.now(timezone.utc)
    expiring_alerts: list[dict] = []
    escalations: list[dict] = []

    # 1. Evidence expiry sweep
    evidences = db.scalars(select(EvidenceRecord).where(EvidenceRecord.verification_status == "verified")).all()
    for ev in evidences:
        exp = _utc(ev.expires_at)
        if not exp:
            continue
        days_left = (exp - sweep_time).days
        person = db.get(Person, ev.person_id)
        if days_left < 0:
            ev.verification_status = "expired"
            expiring_alerts.append({"person": person.full_name if person else ev.person_id, "evidence_type": ev.evidence_type, "status": "expired"})
        elif days_left in (30, 14, 7, 1) or days_left <= 30:
            expiring_alerts.append(
                {"person": person.full_name if person else ev.person_id, "evidence_type": ev.evidence_type, "days_left": days_left}
            )
            if person:
                dispatch_notification(
                    db,
                    recipient_email=person.email,
                    recipient_role=person.person_type,
                    channel="email",
                    subject=f"[Renewal Reminder] {ev.evidence_type} expires in {days_left} day(s)",
                    body=f"Your {ev.evidence_type} expires on {exp.date().isoformat()}. Please upload a renewal.",
                    related_entity_id=ev.id,
                )

    # 2. Overdue RemediationTasks -> escalate
    open_tasks = db.scalars(select(RemediationTask).where(RemediationTask.status == "open")).all()
    for task in open_tasks:
        due = _utc(task.due_at)
        if due and due < sweep_time:
            task.status = "overdue"
            task.escalation_level += 1
            assignment = db.get(ProjectAssignment, task.assignment_id)
            if assignment:
                assignment.status = "non_compliant"
                project = db.get(Project, assignment.project_id)
                person = db.get(Person, assignment.person_id)
                msg = (
                    f"SLA Risk: {person.full_name if person else assignment.person_id} missed deadline "
                    f"for [{task.clause_ref}] {task.title} on '{project.name if project else assignment.project_id}'."
                )
                dispatch_notification(
                    db,
                    recipient_email="pm-escalations@company.com",
                    recipient_role="manager",
                    channel="slack",
                    subject=f"[ESCALATION L{task.escalation_level}] Overdue Compliance Task",
                    body=msg,
                    related_entity_id=task.id,
                )
                record_audit_event(
                    db,
                    actor_id="escalation_monitor",
                    actor_type="system",
                    action="compliance_deadline_breached",
                    entity_type="RemediationTask",
                    entity_id=task.id,
                    payload={"assignment_id": assignment.id, "escalation_level": task.escalation_level},
                )
                escalations.append({"task_id": task.id, "rule_key": task.rule_key, "message": msg})

    db.commit()
    return {
        "swept_at": sweep_time.isoformat(),
        "expiring_evidence_alerts": expiring_alerts,
        "overdue_escalations": escalations,
    }
