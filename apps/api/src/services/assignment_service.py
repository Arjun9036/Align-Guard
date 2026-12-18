"""Assignment & Compliance Gate service (Applicant Application + Manager Employee Assignment)."""

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.policy_compiler import CompiledRule, compile_effective_policy_stack
from core.rule_engine import evaluate_person_against_rules
from db.models.compliance import ComplianceEvaluation, EvidenceRecord, ProjectAssignment
from db.models.governance import RemediationTask, WaiverRequest
from db.models.organization import Person, Project
from db.models.policy import PolicyDocument, PolicyVersion
from services.audit_service import record_audit_event


# Assignment statuses meaning the person is actually working on the project (vs. still being screened)
ACTIVE_STAFF_STATUSES = {"compliant", "provisional", "remediation_pending", "non_compliant"}


def detect_existing_staff(person: Person | None, assignment: ProjectAssignment) -> bool:
    """Applicants are never 'existing staff'; employees are once their assignment was allowed to proceed."""
    if person is None or person.person_type == "applicant":
        return False
    return assignment.status in ACTIVE_STAFF_STATUSES


def _rule_signature(rule) -> str:
    return json.dumps(
        {"condition": rule.condition_json, "severity": rule.severity, "evidence_type": rule.evidence_type},
        sort_keys=True,
        default=str,
    )


def _rule_introduced_dates(db: Session, doc: PolicyDocument, active_ver: PolicyVersion) -> dict[str, datetime | None]:
    """
    For each rule in the active version, find when its CURRENT requirement first became effective.
    A rule carried unchanged from v1 into v2 keeps v1's date, so grandfathering only applies to
    requirements that are genuinely new or changed after a person was assigned.
    """
    older_versions = db.scalars(
        select(PolicyVersion)
        .where(
            PolicyVersion.document_id == doc.id,
            PolicyVersion.version_number < active_ver.version_number,
            PolicyVersion.status.in_(["superseded", "active"]),
            PolicyVersion.effective_at.is_not(None),
        )
        .order_by(PolicyVersion.version_number.desc())
    ).all()

    dates: dict[str, datetime | None] = {}
    for rule in active_ver.rules:
        introduced = active_ver.effective_at
        signature = _rule_signature(rule)
        for older in older_versions:
            match = next((r for r in older.rules if r.rule_key == rule.rule_key), None)
            if match is None or _rule_signature(match) != signature:
                break
            introduced = older.effective_at
        dates[rule.id] = introduced
    return dates


def load_effective_project_rules(db: Session, project_id: str) -> tuple[list[CompiledRule], list[dict], dict[str, datetime | None]]:
    """Load and compile the active 3-layer policy stack for a project."""
    project = db.get(Project, project_id)
    if not project:
        raise ValueError(f"Project '{project_id}' not found")

    docs = db.scalars(
        select(PolicyDocument).where(
            ((PolicyDocument.scope_type == "company") & (PolicyDocument.scope_id == "company"))
            | ((PolicyDocument.scope_type == "client") & (PolicyDocument.scope_id == project.client_id))
            | ((PolicyDocument.scope_type == "project") & (PolicyDocument.scope_id == project.id))
        )
    ).all()

    layered_rules: list[CompiledRule] = []
    version_stack: list[dict] = []
    version_eff_dates: dict[str, datetime | None] = {}

    for doc in docs:
        active_ver = db.scalar(
            select(PolicyVersion)
            .where(PolicyVersion.document_id == doc.id, PolicyVersion.status == "active")
            .order_by(PolicyVersion.version_number.desc())
        )
        if not active_ver:
            continue

        version_stack.append(
            {
                "document_id": doc.id,
                "title": doc.title,
                "scope_type": doc.scope_type,
                "version_id": active_ver.id,
                "version_number": active_ver.version_number,
            }
        )
        version_eff_dates[active_ver.id] = active_ver.effective_at
        version_eff_dates.update(_rule_introduced_dates(db, doc, active_ver))

        for r in active_ver.rules:
            layered_rules.append(
                CompiledRule(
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
            )

    return compile_effective_policy_stack(layered_rules), version_stack, version_eff_dates


def _sync_remediation_tasks(
    db: Session,
    *,
    assignment_id: str,
    gaps: list[dict],
    now: datetime,
) -> list[RemediationTask]:
    """Create open RemediationTasks for failed rules if not already open."""
    existing_open = db.scalars(
        select(RemediationTask).where(
            RemediationTask.assignment_id == assignment_id,
            RemediationTask.status.in_(["open", "overdue"]),
        )
    ).all()
    open_keys = {t.rule_key: t for t in existing_open}
    created_or_active: list[RemediationTask] = []

    for gap in gaps:
        if gap["rule_key"] in open_keys:
            created_or_active.append(open_keys[gap["rule_key"]])
            continue
        grace = max(0, int(gap.get("grace_period_days") or 0))
        due_at = now + timedelta(days=grace)
        task = RemediationTask(
            assignment_id=assignment_id,
            rule_id=gap["rule_id"],
            rule_key=gap["rule_key"],
            clause_ref=gap["clause_ref"],
            title=gap["title"],
            instructions=gap.get("remediation_hint") or gap["reason"],
            severity=gap["severity"],
            status="open",
            due_at=due_at,
        )
        db.add(task)
        created_or_active.append(task)

    return created_or_active


def _close_resolved_tasks(db: Session, *, assignment_id: str, verdict) -> tuple[int, set[str]]:
    """
    Close open/overdue tasks that no longer apply:
    - rule now passes -> completed; rule waived/grandfathered -> waived;
    - rule removed from the effective policy, or downgraded to advisory (non-blocking) -> cancelled.
    Without this, such a task would later go overdue and escalate the person.
    Returns (closed_count, rule keys of tasks that are still overdue).
    """
    status_by_key = {r.rule_key: r.status for r in verdict.rule_results}
    failing = {g.rule_key for g in verdict.gaps}
    closed = 0
    still_overdue: set[str] = set()
    open_tasks = db.scalars(
        select(RemediationTask).where(
            RemediationTask.assignment_id == assignment_id,
            RemediationTask.status.in_(["open", "overdue"]),
        )
    ).all()
    for task in open_tasks:
        if task.rule_key in failing:
            if task.status == "overdue":
                still_overdue.add(task.rule_key)
            continue
        result = status_by_key.get(task.rule_key)
        if result == "PASS":
            task.status = "completed"
        elif result in ("WAIVED", "GRANDFATHERED"):
            task.status = "waived"
        else:
            task.status = "cancelled"  # rule removed, or now advisory-only (never escalated)
        closed += 1
    return closed, still_overdue


def evaluate_assignment(
    db: Session,
    *,
    assignment: ProjectAssignment,
    trigger_type: str = "initial_gate",
    is_existing_staff: bool | None = None,
    now: datetime | None = None,
) -> dict:
    """
    Run deterministic compliance evaluation for an assignment and persist snapshot + tasks.
    `is_existing_staff=None` auto-detects from the person type and current assignment status.
    """
    eval_time = now or datetime.now(timezone.utc)
    person = db.get(Person, assignment.person_id)
    if not person:
        raise ValueError(f"Person '{assignment.person_id}' not found")
    if is_existing_staff is None:
        is_existing_staff = detect_existing_staff(person, assignment)

    compiled_rules, version_stack, eff_dates = load_effective_project_rules(db, assignment.project_id)
    evidences = db.scalars(select(EvidenceRecord).where(EvidenceRecord.person_id == person.id)).all()
    waivers = db.scalars(select(WaiverRequest).where(WaiverRequest.assignment_id == assignment.id)).all()

    verdict = evaluate_person_against_rules(
        rules=compiled_rules,
        person_attributes=person.attributes_json or {},
        evidence_records=[
            {
                "evidence_type": e.evidence_type,
                "verification_status": e.verification_status,
                "expires_at": e.expires_at,
            }
            for e in evidences
        ],
        active_waivers=[
            {
                "rule_key": w.rule_key,
                "waiver_type": w.waiver_type,
                "status": w.status,
                "approved_by": w.approved_by,
                "expires_at": w.expires_at,
            }
            for w in waivers
        ],
        is_existing_staff=is_existing_staff,
        assigned_at=assignment.assigned_at,
        rule_effective_dates=eff_dates,
        now=eval_time,
    )

    if verdict.overall_status == "COMPLIANT":
        assignment.status = "compliant"
    elif verdict.overall_status == "PROVISIONAL":
        assignment.status = "remediation_pending" if is_existing_staff else "provisional"
    else:
        assignment.status = "non_compliant" if is_existing_staff else "blocked"

    closed_count, still_overdue = _close_resolved_tasks(db, assignment_id=assignment.id, verdict=verdict)
    if still_overdue:
        # A missed deadline that is still unresolved keeps the escalated status; a later
        # re-evaluation (e.g. another evidence expiring) must not quietly downgrade it.
        assignment.status = "non_compliant" if is_existing_staff else "blocked"

    rule_results_dicts = [asdict(r) for r in verdict.rule_results]
    gaps_dicts = [asdict(g) for g in verdict.gaps]

    evaluation = ComplianceEvaluation(
        assignment_id=assignment.id,
        trigger_type=trigger_type,
        policy_version_stack_json=version_stack,
        overall_status=verdict.overall_status,
        rule_results_json=rule_results_dicts,
        evaluated_at=eval_time,
    )
    db.add(evaluation)

    tasks = []
    if gaps_dicts:
        tasks = _sync_remediation_tasks(db, assignment_id=assignment.id, gaps=gaps_dicts, now=eval_time)

    record_audit_event(
        db,
        actor_id=assignment.assigned_by or "rule_engine",
        actor_type="system",
        action=f"compliance_evaluated:{trigger_type}",
        entity_type="ProjectAssignment",
        entity_id=assignment.id,
        payload={
            "person_id": person.id,
            "project_id": assignment.project_id,
            "entry_channel": assignment.entry_channel,
            "overall_status": verdict.overall_status,
            "gap_count": len(gaps_dicts),
            "tasks_closed": closed_count,
        },
    )
    db.flush()

    return {
        "assignment_id": assignment.id,
        "project_id": assignment.project_id,
        "person_id": person.id,
        "person_name": person.full_name,
        "person_type": person.person_type,
        "entry_channel": assignment.entry_channel,
        "assignment_status": assignment.status,
        "overall_status": verdict.overall_status,
        "policy_version_stack": version_stack,
        "rule_results": rule_results_dicts,
        "gaps": gaps_dicts,
        "remediation_tasks": [
            {
                "id": t.id,
                "rule_key": t.rule_key,
                "clause_ref": t.clause_ref,
                "title": t.title,
                "status": t.status,
                "due_at": t.due_at.isoformat(),
            }
            for t in tasks
        ],
    }


def create_or_evaluate_assignment(
    db: Session,
    *,
    project_id: str,
    person_id: str,
    entry_channel: str,
    assigned_by: str | None = None,
) -> dict:
    """
    Workflow 2 entry point supporting BOTH:
    - applicant_application (Recruiter/Applicant screening)
    - manager_assignment (Manager assigns Project to Employee)
    """
    project = db.get(Project, project_id)
    person = db.get(Person, person_id)
    if not project or not person:
        raise ValueError("Project or Person not found")

    existing = db.scalars(
        select(ProjectAssignment).where(
            ProjectAssignment.project_id == project_id,
            ProjectAssignment.person_id == person_id,
        )
    ).first()
    if existing:
        existing.entry_channel = entry_channel
        if assigned_by:
            existing.assigned_by = assigned_by
        assignment = existing
    else:
        assignment = ProjectAssignment(
            project_id=project_id,
            person_id=person_id,
            entry_channel=entry_channel,
            assigned_by=assigned_by or ("Manager" if entry_channel == "manager_assignment" else "Recruiter"),
            status="applied",
        )
        db.add(assignment)
        db.flush()

    record_audit_event(
        db,
        actor_id=assignment.assigned_by or "system",
        actor_type="user",
        action=f"assignment_initiated:{entry_channel}",
        entity_type="ProjectAssignment",
        entity_id=assignment.id,
        payload={"project_id": project_id, "person_id": person_id},
    )

    # A brand-new assignment is screened as a newcomer; re-running the gate on an existing one auto-detects.
    result = evaluate_assignment(
        db,
        assignment=assignment,
        trigger_type="initial_gate",
        is_existing_staff=None if existing else False,
    )
    db.commit()
    return result
