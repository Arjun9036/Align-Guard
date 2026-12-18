"""Evidence Vault, Waiver Requests, Expiry Monitoring, and SLA Escalation service."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models.compliance import EvidenceRecord, ProjectAssignment
from db.models.governance import NotificationLog, RemediationTask, WaiverRequest
from db.models.organization import Person, Project
from core.vocabulary import evidence_types_satisfying
from services.assignment_service import detect_existing_staff, evaluate_assignment
from services.audit_service import record_audit_event
from services.notification_service import dispatch_notification


# Renewal reminders go out once per window: first sweep inside 30d, 14d, 7d, and 1d of expiry.
REMINDER_WINDOWS = (30, 14, 7, 1)

# Roles allowed to mark evidence as verified (everyone else submits for review)
EVIDENCE_REVIEWER_ROLES = {"compliance", "manager", "admin"}


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _reevaluate_person(db: Session, person_id: str, *, now: datetime, trigger: str) -> list[dict]:
    """Re-run the deterministic gate for every assignment of a person (closes/creates tasks as needed)."""
    results = []
    for assignment in db.scalars(select(ProjectAssignment).where(ProjectAssignment.person_id == person_id)).all():
        results.append(evaluate_assignment(db, assignment=assignment, trigger_type=trigger, now=now))
    return results


def add_evidence_and_reevaluate(
    db: Session,
    *,
    person_id: str,
    evidence_type: str,
    document_uri: str,
    verification_status: str = "pending",
    verified_by: str | None = None,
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

    # Only verified evidence can change compliance; pending evidence waits for a reviewer.
    # (evaluate_assignment closes tasks whose rule now passes.)
    reevaluated = (
        _reevaluate_person(db, person_id, now=now, trigger="evidence_verified")
        if verification_status == "verified"
        else []
    )

    db.commit()
    return {
        "evidence_id": record.id,
        "evidence_type": record.evidence_type,
        "verification_status": record.verification_status,
        "expires_at": record.expires_at.isoformat() if record.expires_at else None,
        "reevaluated_assignments": reevaluated,
    }


def review_evidence(db: Session, *, evidence_id: str, decision: str, reviewer: str, notes: str = "") -> dict:
    """Human verification step: a reviewer verifies or rejects submitted evidence, then re-evaluates."""
    record = db.get(EvidenceRecord, evidence_id)
    if not record:
        raise ValueError(f"EvidenceRecord '{evidence_id}' not found")
    if decision not in ("verified", "rejected"):
        raise ValueError("decision must be 'verified' or 'rejected'")

    now = datetime.now(timezone.utc)
    previous = record.verification_status
    record.verification_status = decision
    record.verified_by = reviewer
    record_audit_event(
        db,
        actor_id=reviewer,
        actor_type="user",
        action=f"evidence_{decision}",
        entity_type="EvidenceRecord",
        entity_id=record.id,
        payload={
            "person_id": record.person_id,
            "evidence_type": record.evidence_type,
            "previous_status": previous,
            "notes": notes,
        },
    )
    reevaluated = _reevaluate_person(db, record.person_id, now=now, trigger=f"evidence_{decision}")
    person = db.get(Person, record.person_id)
    if decision == "rejected" and person:
        dispatch_notification(
            db,
            recipient_email=person.email,
            recipient_role=person.person_type,
            channel="email",
            subject=f"[Action Required] Your {record.evidence_type} evidence was rejected",
            body=(
                f"Your submitted {record.evidence_type} could not be verified"
                + (f": {notes}" if notes else ".")
                + " Please upload a valid document in the AlignGuard Evidence Vault."
            ),
            related_entity_id=record.id,
        )
    db.commit()
    return {
        "evidence_id": record.id,
        "evidence_type": record.evidence_type,
        "verification_status": record.verification_status,
        "verified_by": record.verified_by,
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
        eval_result = evaluate_assignment(db, assignment=assignment, trigger_type="waiver_approved")

    db.commit()
    return {
        "waiver_id": waiver.id,
        "status": waiver.status,
        "approved_by": waiver.approved_by,
        "evaluation": eval_result,
    }


def _has_later_valid_evidence(db: Session, ev: EvidenceRecord, now: datetime) -> bool:
    """True if the person already holds a verified, unexpired renewal that outlasts this record."""
    exp = _utc(ev.expires_at)
    for other in db.scalars(
        select(EvidenceRecord).where(
            EvidenceRecord.person_id == ev.person_id,
            EvidenceRecord.id != ev.id,
            EvidenceRecord.verification_status == "verified",
            EvidenceRecord.evidence_type.in_(evidence_types_satisfying(ev.evidence_type)),
        )
    ).all():
        other_exp = _utc(other.expires_at)
        if other_exp is None or (other_exp > now and (exp is None or other_exp > exp)):
            return True
    return False


def _reminder_already_sent(db: Session, evidence_id: str, window: int) -> bool:
    return (
        db.scalar(
            select(NotificationLog.id).where(
                NotificationLog.related_entity_id == evidence_id,
                NotificationLog.subject.like(f"[Renewal Reminder T-{window}]%"),
            )
        )
        is not None
    )


def run_monitoring_sweep(db: Session, *, now: datetime | None = None) -> dict:
    """
    Workflow 4: Continuous Monitoring, Expiry & Escalations:
    - Expiring evidence: one reminder per window (30/14/7/1 days), never repeated on later sweeps.
    - Expired evidence: mark expired and re-evaluate the person's assignments right away.
    - Overdue RemediationTasks: re-check first (the rule may have been removed, waived, or met),
      then escalate to PM/AM and mark the assignment non-compliant (staff) or blocked (applicants).
    """
    sweep_time = _utc(now) or datetime.now(timezone.utc)
    expiring_alerts: list[dict] = []
    escalations: list[dict] = []
    reminders_sent = 0
    people_to_reevaluate: set[str] = set()

    # 1. Evidence expiry sweep
    evidences = db.scalars(select(EvidenceRecord).where(EvidenceRecord.verification_status == "verified")).all()
    for ev in evidences:
        exp = _utc(ev.expires_at)
        if not exp:
            continue
        days_left = (exp - sweep_time).days
        person = db.get(Person, ev.person_id)
        person_label = person.full_name if person else ev.person_id
        if exp <= sweep_time:
            ev.verification_status = "expired"
            people_to_reevaluate.add(ev.person_id)
            expiring_alerts.append({"person": person_label, "evidence_type": ev.evidence_type, "status": "expired"})
            record_audit_event(
                db,
                actor_id="expiry_monitor",
                actor_type="system",
                action="evidence_expired",
                entity_type="EvidenceRecord",
                entity_id=ev.id,
                payload={"person_id": ev.person_id, "evidence_type": ev.evidence_type},
            )
            if person and not _has_later_valid_evidence(db, ev, sweep_time):
                dispatch_notification(
                    db,
                    recipient_email=person.email,
                    recipient_role=person.person_type,
                    channel="email",
                    subject=f"[Expired] {ev.evidence_type} expired on {exp.date().isoformat()}",
                    body=f"Your {ev.evidence_type} expired on {exp.date().isoformat()}. Please upload a renewal now.",
                    related_entity_id=ev.id,
                )
            continue

        if days_left > REMINDER_WINDOWS[0]:
            continue
        expiring_alerts.append({"person": person_label, "evidence_type": ev.evidence_type, "days_left": days_left})
        window = min(w for w in REMINDER_WINDOWS if days_left <= w) if days_left >= 1 else 1
        if person and not _reminder_already_sent(db, ev.id, window) and not _has_later_valid_evidence(db, ev, sweep_time):
            dispatch_notification(
                db,
                recipient_email=person.email,
                recipient_role=person.person_type,
                channel="email",
                subject=f"[Renewal Reminder T-{window}] {ev.evidence_type} expires in {days_left} day(s)",
                body=f"Your {ev.evidence_type} expires on {exp.date().isoformat()}. Please upload a renewal.",
                related_entity_id=ev.id,
            )
            db.flush()  # make the reminder visible to the de-duplication check
            reminders_sent += 1

    for person_id in people_to_reevaluate:
        _reevaluate_person(db, person_id, now=sweep_time, trigger="evidence_expired")

    # 2. Overdue RemediationTasks -> re-check, then escalate
    rechecked: set[str] = set()
    open_tasks = db.scalars(select(RemediationTask).where(RemediationTask.status == "open")).all()
    for task in open_tasks:
        due = _utc(task.due_at)
        if not due or due >= sweep_time:
            continue
        assignment = db.get(ProjectAssignment, task.assignment_id)
        if assignment is None:
            continue
        person = db.get(Person, assignment.person_id)
        # Decide staff vs newcomer BEFORE the re-check: a newcomer who never passed the gate stays
        # "blocked" and is never promoted to staff (which would make them eligible for grandfathering).
        is_staff = detect_existing_staff(person, assignment)
        if assignment.id not in rechecked:
            # Closes the task if its rule was removed, downgraded, waived, grandfathered, or is now met
            evaluate_assignment(
                db, assignment=assignment, trigger_type="deadline_check", is_existing_staff=is_staff, now=sweep_time
            )
            rechecked.add(assignment.id)
        if task.status != "open":
            continue

        task.status = "overdue"
        task.escalation_level += 1
        project = db.get(Project, assignment.project_id)
        assignment.status = "non_compliant" if is_staff else "blocked"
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
        "reminders_sent": reminders_sent,
        "overdue_escalations": escalations,
    }
