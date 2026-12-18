"""Durable workflow job for Workflow 3: Policy Change Impact, Re-evaluation & Notification."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.notification_agent import compose_remediation_notification
from db.models.compliance import ProjectAssignment
from db.models.organization import Person, Project
from services.assignment_service import evaluate_assignment
from services.audit_service import record_audit_event
from services.notification_service import dispatch_notification


def _parse_utc(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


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
    2. Re-evaluate every active/provisional/compliant ProjectAssignment on those projects.
    3. Generate personalized notifications + PM executive summary for newly non-compliant staff.
    """
    eval_time = now or datetime.now(timezone.utc)

    if scope_type == "project":
        projects = db.scalars(select(Project).where(Project.id == scope_id)).all()
    elif scope_type == "client":
        projects = db.scalars(select(Project).where(Project.client_id == scope_id)).all()
    else:
        projects = db.scalars(select(Project)).all()

    impacted_staff: list[dict] = []
    pm_summaries: list[str] = []
    total_evaluated = 0

    for project in projects:
        assignments = db.scalars(
            select(ProjectAssignment).where(
                ProjectAssignment.project_id == project.id,
                ProjectAssignment.status.in_(["compliant", "provisional", "remediation_pending", "non_compliant"]),
            )
        ).all()

        for assignment in assignments:
            total_evaluated += 1
            res = evaluate_assignment(
                db,
                assignment=assignment,
                trigger_type="policy_change",
                is_existing_staff=True,
                now=eval_time,
            )

            if res["gaps"]:
                person = db.get(Person, assignment.person_id)
                earliest_due = min(
                    (_parse_utc(t["due_at"]) for t in res["remediation_tasks"]),
                    default=eval_time + timedelta(days=14),
                )
                bundle = compose_remediation_notification(
                    person_name=res["person_name"],
                    project_name=project.name,
                    gaps=res["gaps"],
                    due_at=earliest_due,
                    policy_diff_summary=diff_summary.get("summary"),
                )

                dispatch_notification(
                    db,
                    recipient_email=person.email if person else "unknown@company.com",
                    recipient_role=person.person_type if person else "employee",
                    channel="email",
                    subject=bundle.employee_subject,
                    body=bundle.employee_message,
                    related_entity_id=assignment.id,
                )

                pm_summaries.extend(bundle.pm_summary_bullet_points)
                impacted_staff.append(
                    {
                        "assignment_id": assignment.id,
                        "person_name": res["person_name"],
                        "project_name": project.name,
                        "new_status": res["overall_status"],
                        "gaps": res["gaps"],
                        "notification_subject": bundle.employee_subject,
                        "due_at": earliest_due.isoformat(),
                    }
                )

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
            "diff_summary": diff_summary.get("summary"),
        },
    )
    db.flush()

    return {
        "total_evaluated": total_evaluated,
        "impacted_count": len(impacted_staff),
        "impacted_staff": impacted_staff,
        "pm_summary": pm_summaries,
        "diff_summary": diff_summary,
    }
