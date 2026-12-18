"""Projects, Persons, Applicant Screening, and Manager Employee Assignment routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.security import AuthUser, get_current_user, require_roles
from db.models.compliance import ComplianceEvaluation, ProjectAssignment
from db.models.governance import RemediationTask, WaiverRequest
from db.models.organization import Client, Person, Project
from db.models.policy import PolicyVersion
from db.session import get_db
from schemas.api import (
    AssignmentEvaluateRequest,
    ClientCreateRequest,
    ClientOnboardRequest,
    PersonCreateRequest,
    ProjectCreateRequest,
)
from services.assignment_service import create_or_evaluate_assignment
from services.audit_service import record_audit_event
from services.policy_service import ingest_policy_draft

router = APIRouter(tags=["Projects & Assignments"])


@router.get("/dashboard/summary")
def dashboard_summary(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    clients = db.scalars(select(Client)).all()
    projects = db.scalars(select(Project)).all()
    persons = db.scalars(select(Person)).all()
    assignments = db.scalars(select(ProjectAssignment)).all()
    pending_reviews = db.scalars(select(PolicyVersion).where(PolicyVersion.status == "in_review")).all()
    pending_waivers = db.scalars(select(WaiverRequest).where(WaiverRequest.status == "pending")).all()
    open_tasks = db.scalars(select(RemediationTask).where(RemediationTask.status.in_(["open", "overdue"]))).all()
    overdue_tasks = [t for t in open_tasks if t.status == "overdue"]

    compliant = sum(1 for a in assignments if a.status == "compliant")
    compliance_rate = round((compliant / len(assignments)) * 100) if assignments else 100

    return {
        "clients_count": len(clients),
        "projects_count": len(projects),
        "persons_count": len(persons),
        "assignments_count": len(assignments),
        "compliance_rate_pct": compliance_rate,
        "pending_policy_reviews": len(pending_reviews),
        "pending_waivers": len(pending_waivers),
        "open_remediation_tasks": len(open_tasks),
        "overdue_tasks": len(overdue_tasks),
    }


@router.get("/clients")
def list_clients(db: Session = Depends(get_db)) -> list[dict]:
    clients = db.scalars(select(Client)).all()
    return [{"id": c.id, "name": c.name, "industry": c.industry} for c in clients]


@router.post("/clients")
def create_client(
    req: ClientCreateRequest,
    user: AuthUser = Depends(require_roles("manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    client = Client(name=req.name, industry=req.industry)
    db.add(client)
    db.flush()
    record_audit_event(
        db,
        actor_id=user.full_name,
        actor_type="user",
        action="client_created",
        entity_type="Client",
        entity_id=client.id,
        payload={"name": client.name, "industry": client.industry},
    )
    db.commit()
    db.refresh(client)
    return {"id": client.id, "name": client.name, "industry": client.industry}


@router.post("/clients/onboard")
def onboard_client_with_project_and_policies(
    req: ClientOnboardRequest,
    user: AuthUser = Depends(require_roles("admin", "manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    """
    Admin 1-stop onboarding for a new incoming company:
    1. Create Client + Project (with duration_months).
    2. Optionally ingest Layer 2 Client MSA policies.
    3. Ingest Layer 3 Initial Project SOW policy statements (audited by Appropriateness Agent).
    """
    client = Client(name=req.company_name, industry=req.industry)
    db.add(client)
    db.flush()

    project = Project(
        client_id=client.id,
        name=req.project_name,
        description=req.project_description,
        duration_months=max(1, req.duration_months),
    )
    db.add(project)
    db.flush()

    record_audit_event(
        db,
        actor_id=user.full_name,
        actor_type="user",
        action="client_onboarded",
        entity_type="Client",
        entity_id=client.id,
        payload={
            "company_name": client.name,
            "project_name": project.name,
            "duration_months": project.duration_months,
        },
    )
    db.commit()

    msa_result = None
    if req.msa_policy_text and req.msa_policy_text.strip():
        msa_result = ingest_policy_draft(
            db,
            scope_type="client",
            scope_id=client.id,
            title=req.msa_policy_title or f"{client.name} Master Services Agreement (MSA)",
            raw_text=req.msa_policy_text,
            auto_activate=req.auto_activate,
        )

    project_policy_result = ingest_policy_draft(
        db,
        scope_type="project",
        scope_id=project.id,
        title=req.project_policy_title or f"{project.name} Initial SOW Policy",
        raw_text=req.project_policy_text,
        auto_activate=req.auto_activate,
    )

    return {
        "client": {"id": client.id, "name": client.name, "industry": client.industry},
        "project": {
            "id": project.id,
            "client_id": client.id,
            "client_name": client.name,
            "name": project.name,
            "description": project.description,
            "duration_months": project.duration_months,
            "status": project.status,
            "total_assigned": 0,
            "compliant_count": 0,
            "health_pct": 100,
        },
        "msa_policy": msa_result["version"] if msa_result else None,
        "project_policy": project_policy_result["version"],
    }


@router.post("/projects")
def create_project(
    req: ProjectCreateRequest,
    user: AuthUser = Depends(require_roles("manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    client = db.get(Client, req.client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    project = Project(
        client_id=req.client_id,
        name=req.name,
        description=req.description,
        duration_months=max(1, req.duration_months),
    )
    db.add(project)
    db.flush()
    record_audit_event(
        db,
        actor_id=user.full_name,
        actor_type="user",
        action="project_created",
        entity_type="Project",
        entity_id=project.id,
        payload={"name": project.name, "client_id": req.client_id, "duration_months": project.duration_months},
    )
    db.commit()
    db.refresh(project)
    return {
        "id": project.id,
        "client_id": project.client_id,
        "client_name": client.name,
        "name": project.name,
        "description": project.description,
        "duration_months": project.duration_months,
        "status": project.status,
        "total_assigned": 0,
        "compliant_count": 0,
        "health_pct": 100,
    }


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)) -> list[dict]:
    projects = db.scalars(select(Project)).all()
    result = []
    for p in projects:
        assignments = db.scalars(select(ProjectAssignment).where(ProjectAssignment.project_id == p.id)).all()
        compliant_count = sum(1 for a in assignments if a.status == "compliant")
        total = len(assignments)
        result.append(
            {
                "id": p.id,
                "client_id": p.client_id,
                "client_name": p.client.name if p.client else "",
                "name": p.name,
                "description": p.description,
                "duration_months": getattr(p, "duration_months", 18),
                "status": p.status,
                "total_assigned": total,
                "compliant_count": compliant_count,
                "health_pct": round((compliant_count / total) * 100) if total else 100,
            }
        )
    return result


@router.get("/persons")
def list_persons(db: Session = Depends(get_db)) -> list[dict]:
    persons = db.scalars(select(Person)).all()
    return [
        {
            "id": p.id,
            "full_name": p.full_name,
            "email": p.email,
            "person_type": p.person_type,
            "role_title": p.role_title,
            "attributes_json": p.attributes_json,
        }
        for p in persons
    ]


@router.post("/persons")
def create_person(
    req: PersonCreateRequest,
    _user: AuthUser = Depends(require_roles("recruiter", "manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    person = Person(
        full_name=req.full_name,
        email=req.email,
        person_type=req.person_type,
        role_title=req.role_title,
        attributes_json=req.attributes_json,
    )
    db.add(person)
    db.commit()
    db.refresh(person)
    return {
        "id": person.id,
        "full_name": person.full_name,
        "email": person.email,
        "person_type": person.person_type,
        "role_title": person.role_title,
        "attributes_json": person.attributes_json,
    }


@router.get("/assignments")
def list_assignments(db: Session = Depends(get_db)) -> list[dict]:
    assignments = db.scalars(select(ProjectAssignment).order_by(ProjectAssignment.assigned_at.desc())).all()
    items = []
    for a in assignments:
        person = db.get(Person, a.person_id)
        project = db.get(Project, a.project_id)
        # Evidence each failing rule actually needs, from the latest deterministic evaluation
        latest_eval = db.scalar(
            select(ComplianceEvaluation)
            .where(ComplianceEvaluation.assignment_id == a.id)
            .order_by(ComplianceEvaluation.evaluated_at.desc())
        )
        needed_evidence = {
            r["rule_key"]: r.get("evidence_type")
            for r in (latest_eval.rule_results_json if latest_eval else []) or []
            if r.get("status") == "FAIL"
        }
        open_tasks = db.scalars(
            select(RemediationTask).where(
                RemediationTask.assignment_id == a.id,
                RemediationTask.status.in_(["open", "overdue"]),
            )
        ).all()
        items.append(
            {
                "id": a.id,
                "project_id": a.project_id,
                "project_name": project.name if project else a.project_id,
                "person_id": a.person_id,
                "person_name": person.full_name if person else a.person_id,
                "person_type": person.person_type if person else "unknown",
                "entry_channel": a.entry_channel,
                "assigned_by": a.assigned_by,
                "status": a.status,
                "assigned_at": a.assigned_at.isoformat(),
                "open_tasks": [
                    {
                        "id": t.id,
                        "rule_key": t.rule_key,
                        "clause_ref": t.clause_ref,
                        "title": t.title,
                        "instructions": t.instructions,
                        "severity": t.severity,
                        "status": t.status,
                        "due_at": t.due_at.isoformat(),
                        "escalation_level": t.escalation_level,
                        "evidence_type": needed_evidence.get(t.rule_key),
                    }
                    for t in open_tasks
                ],
            }
        )
    return items


@router.post("/assignments/evaluate")
def evaluate_onboarding_or_assignment(
    req: AssignmentEvaluateRequest,
    user: AuthUser = Depends(require_roles("recruiter", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    """
    Workflow 2 Gate:
    - entry_channel='applicant_application' (Recruiter screens Applicant)
    - entry_channel='manager_assignment' (Manager assigns Project to Employee)
    """
    try:
        return create_or_evaluate_assignment(
            db,
            project_id=req.project_id,
            person_id=req.person_id,
            entry_channel=req.entry_channel,
            assigned_by=req.assigned_by or user.full_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
