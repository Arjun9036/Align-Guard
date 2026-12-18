"""Durable workflow job for Workflow 3: Policy Change Impact, Re-evaluation & Notification."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.llm_client import llm_mode
from agents.notification_agent import compose_remediation_notification
from config import settings
from db.models.compliance import ComplianceEvaluation, ProjectAssignment
from db.models.organization import Person, Project
from services.assignment_service import detect_existing_staff, evaluate_assignment
from services.audit_service import record_audit_event
from services.notification_service import dispatch_notification

# Every assignment that can be affected by a policy change (rule removals can also UNBLOCK people)
REEVALUATED_STATUSES = ["applied", "compliant", "provisional", "remediation_pending", "non_compliant", "blocked"]


def _parse_utc(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _previous_gap_keys(db: Session, assignment_id: str) -> set[str]:
    """Rule keys that were already failing (blocking/provisional) before this policy change."""
    latest = db.scalar(
        select(ComplianceEvaluation)
        .where(ComplianceEvaluation.assignment_id == assignment_id)
        .order_by(ComplianceEvaluation.evaluated_at.desc())
    )
    if latest is None:
        return set()
    return {
        r["rule_key"]
        for r in (latest.rule_results_json or [])
        if r.get("status") == "FAIL" and r.get("severity") in ("hard_blocker", "provisional")
    }


def _pct(part: int, whole: int) -> int:
    return round(part * 100 / whole) if whole else 100


def run_policy_change_impact(
    db: Session,
    *,
    scope_type: str,
    scope_id: str,
    diff_summary: dict,
    now: datetime | None = None,
) -> dict:
    """
    Triggered whenever a PolicyVersion transitions to active:
    1. Locate all affected projects (single project, all projects under a client, or all projects).
    2. Re-evaluate every assignment on those projects, remembering each person's status beforehand.
    3. Notify ONLY people who gained a new gap from this change (no repeat notices for known gaps).
    4. Return a PM impact summary: staff compliance before vs after, newly impacted people, SLA risk.
    """
    eval_time = now or datetime.now(timezone.utc)

    if scope_type == "project":
        projects = db.scalars(select(Project).where(Project.id == scope_id)).all()
    elif scope_type == "client":
        projects = db.scalars(select(Project).where(Project.client_id == scope_id)).all()
    else:
        projects = db.scalars(select(Project)).all()

    total_evaluated = 0
    staff_total = staff_compliant_before = staff_compliant_after = 0
    resolved_count = 0
    pending_notices: list[dict] = []

    # Phase 1 (DB): deterministic re-evaluation with before/after snapshots
    for project in projects:
        assignments = db.scalars(
            select(ProjectAssignment).where(
                ProjectAssignment.project_id == project.id,
                ProjectAssignment.status.in_(REEVALUATED_STATUSES),
            )
        ).all()

        for assignment in assignments:
            total_evaluated += 1
            person = db.get(Person, assignment.person_id)
            was_staff = detect_existing_staff(person, assignment)
            prev_status = assignment.status
            prev_gaps = _previous_gap_keys(db, assignment.id)

            res = evaluate_assignment(
                db,
                assignment=assignment,
                trigger_type="policy_change",
                is_existing_staff=was_staff,
                now=eval_time,
            )

            if was_staff:
                staff_total += 1
                staff_compliant_before += int(prev_status == "compliant")
                staff_compliant_after += int(res["assignment_status"] == "compliant")

            current_gaps = {g["rule_key"] for g in res["gaps"]}
            if prev_gaps - current_gaps:
                resolved_count += 1
            new_gap_keys = current_gaps - prev_gaps
            if not new_gap_keys:
                continue

            # The notice is about THIS change: only the new gaps and their own deadline
            earliest_due = min(
                (_parse_utc(t["due_at"]) for t in res["remediation_tasks"] if t["rule_key"] in new_gap_keys),
                default=eval_time + timedelta(days=14),
            )
            pending_notices.append(
                {
                    "assignment": assignment,
                    "person": person,
                    "project": project,
                    "res": res,
                    "was_staff": was_staff,
                    "new_gap_keys": new_gap_keys,
                    "due_at": earliest_due,
                }
            )

    # Phase 2 (no DB): draft notices. With an LLM enabled this runs in parallel so approving a
    # policy that affects many people does not block the request for minutes.
    def _compose(item: dict):
        return compose_remediation_notification(
            person_name=item["res"]["person_name"],
            project_name=item["project"].name,
            gaps=[g for g in item["res"]["gaps"] if g["rule_key"] in item["new_gap_keys"]],
            due_at=item["due_at"],
            policy_diff_summary=diff_summary.get("summary"),
        )

    if len(pending_notices) > 1 and llm_mode()["ai_enabled"]:
        with ThreadPoolExecutor(max_workers=max(1, settings.llm_notification_workers)) as pool:
            bundles = list(pool.map(_compose, pending_notices))
    else:
        bundles = [_compose(item) for item in pending_notices]

    # Phase 3 (DB): dispatch and build the PM summary
    impacted_staff: list[dict] = []
    pm_summaries: list[str] = []
    hard_blocker_hit = False
    for item, bundle in zip(pending_notices, bundles):
        person = item["person"]
        res = item["res"]
        dispatch_notification(
            db,
            recipient_email=person.email if person else "unknown@company.com",
            recipient_role=person.person_type if person else "employee",
            channel="email",
            subject=bundle.employee_subject,
            body=bundle.employee_message,
            related_entity_id=item["assignment"].id,
        )
        pm_summaries.extend(bundle.pm_summary_bullet_points)
        new_gaps = [g for g in res["gaps"] if g["rule_key"] in item["new_gap_keys"]]
        hard_blocker_hit = hard_blocker_hit or any(g["severity"] == "hard_blocker" for g in new_gaps)
        impacted_staff.append(
            {
                "assignment_id": item["assignment"].id,
                "person_name": res["person_name"],
                "person_type": res["person_type"],
                "is_existing_staff": item["was_staff"],
                "project_name": item["project"].name,
                "new_status": res["overall_status"],
                "gaps": res["gaps"],
                "new_gap_rule_keys": sorted(item["new_gap_keys"]),
                "notification_subject": bundle.employee_subject,
                "due_at": item["due_at"].isoformat(),
            }
        )

    if hard_blocker_hit:
        sla_risk = "high"
    elif impacted_staff:
        sla_risk = "medium"
    else:
        sla_risk = "low"

    result = {
        "total_evaluated": total_evaluated,
        "impacted_count": len(impacted_staff),
        "resolved_count": resolved_count,
        "staff_evaluated": staff_total,
        "staff_compliance_before_pct": _pct(staff_compliant_before, staff_total),
        "staff_compliance_after_pct": _pct(staff_compliant_after, staff_total),
        "sla_risk": sla_risk,
        "impacted_staff": impacted_staff,
        "pm_summary": pm_summaries,
        "diff_summary": diff_summary,
    }

    record_audit_event(
        db,
        actor_id="change_impact_agent",
        actor_type="agent",
        action="policy_change_impact_completed",
        entity_type=scope_type,
        entity_id=scope_id,
        payload={
            "total_evaluated": total_evaluated,
            "impacted_count": len(impacted_staff),
            "resolved_count": resolved_count,
            "staff_compliance_before_pct": result["staff_compliance_before_pct"],
            "staff_compliance_after_pct": result["staff_compliance_after_pct"],
            "sla_risk": sla_risk,
            "diff_summary": diff_summary.get("summary"),
        },
    )
    db.flush()
    return result
