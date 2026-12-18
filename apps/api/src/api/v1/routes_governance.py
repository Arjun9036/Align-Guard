"""Evidence Vault (JSON & file upload), Waivers, Continuous Monitoring, Notifications, and Audit Log routes."""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from core.security import AuthUser, get_current_user, require_roles
from db.models.compliance import EvidenceRecord
from db.models.governance import AuditLog, NotificationLog, RemediationTask, WaiverRequest
from db.models.organization import Person
from db.session import get_db
from schemas.api import EvidenceCreateRequest, EvidenceReviewRequest, WaiverCreateRequest, WaiverDecisionRequest
from services.governance_service import (
    EVIDENCE_REVIEWER_ROLES,
    add_evidence_and_reevaluate,
    create_waiver_request,
    decide_waiver_request,
    review_evidence,
    run_monitoring_sweep,
)

ALLOWED_EVIDENCE_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx", ".txt"}
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024

router = APIRouter(tags=["Governance & Audit"])


@router.get("/evidence")
def list_evidence(
    person_id: str | None = None,
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(EvidenceRecord)
    if person_id:
        stmt = stmt.where(EvidenceRecord.person_id == person_id)
    records = db.scalars(stmt.order_by(EvidenceRecord.issued_at.desc())).all()
    out = []
    for r in records:
        person = db.get(Person, r.person_id)
        out.append(
            {
                "id": r.id,
                "person_id": r.person_id,
                "person_name": person.full_name if person else r.person_id,
                "evidence_type": r.evidence_type,
                "document_uri": r.document_uri,
                "verification_status": r.verification_status,
                "verified_by": r.verified_by,
                "issued_at": r.issued_at.isoformat(),
                "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            }
        )
    return out


@router.post("/evidence")
def create_evidence(
    req: EvidenceCreateRequest,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    # Only reviewers can record evidence as already verified; anyone else submits it for review.
    can_verify = user.role in EVIDENCE_REVIEWER_ROLES
    status = req.verification_status if can_verify else "pending"
    return add_evidence_and_reevaluate(
        db,
        person_id=req.person_id,
        evidence_type=req.evidence_type,
        document_uri=req.document_uri,
        verification_status=status,
        verified_by=(req.verified_by or user.full_name) if status == "verified" else None,
        validity_days=req.validity_days,
    )


@router.post("/evidence/{evidence_id}/review")
def review_evidence_record(
    evidence_id: str,
    req: EvidenceReviewRequest,
    user: AuthUser = Depends(require_roles("compliance", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return review_evidence(db, evidence_id=evidence_id, decision=req.decision, reviewer=user.full_name, notes=req.notes)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evidence/upload")
async def upload_evidence_file(
    person_id: str = Form(...),
    evidence_type: str = Form(...),
    validity_days: int = Form(365),
    file: UploadFile = File(...),
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    safe_name = Path(file.filename or "evidence.bin").name
    if Path(safe_name).suffix.lower() not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))}",
        )
    content = await file.read()
    if len(content) > MAX_EVIDENCE_BYTES:
        raise HTTPException(status_code=413, detail="Evidence file is larger than 10 MB.")
    if not db.get(Person, person_id):
        raise HTTPException(status_code=404, detail=f"Person '{person_id}' not found")

    storage_dir = Path(settings.evidence_storage_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)
    dest = storage_dir / f"{uuid.uuid4()}_{safe_name}"
    dest.write_bytes(content)

    # An uploaded document is only a claim: it stays 'pending' until a reviewer verifies it
    # (POST /evidence/{id}/review). Uploading a file can never make someone compliant by itself.
    return add_evidence_and_reevaluate(
        db,
        person_id=person_id,
        evidence_type=evidence_type,
        document_uri=f"vault://{dest.name}",
        verification_status="pending",
        verified_by=None,
        validity_days=validity_days if validity_days > 0 else None,
    )


@router.get("/waivers")
def list_waivers(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    waivers = db.scalars(select(WaiverRequest).order_by(WaiverRequest.created_at.desc())).all()
    return [
        {
            "id": w.id,
            "assignment_id": w.assignment_id,
            "rule_key": w.rule_key,
            "waiver_type": w.waiver_type,
            "justification": w.justification,
            "requested_by": w.requested_by,
            "approved_by": w.approved_by,
            "status": w.status,
            "expires_at": w.expires_at.isoformat() if w.expires_at else None,
            "created_at": w.created_at.isoformat(),
        }
        for w in waivers
    ]


@router.post("/waivers")
def request_waiver(
    req: WaiverCreateRequest,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    w = create_waiver_request(
        db,
        assignment_id=req.assignment_id,
        rule_key=req.rule_key,
        waiver_type=req.waiver_type,
        justification=req.justification,
        requested_by=req.requested_by or user.full_name,
        extension_days=req.extension_days,
    )
    return {"id": w.id, "status": w.status, "rule_key": w.rule_key}


@router.post("/waivers/{waiver_id}/decision")
def decide_waiver(
    waiver_id: str,
    req: WaiverDecisionRequest,
    user: AuthUser = Depends(require_roles("manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return decide_waiver_request(
            db,
            waiver_id=waiver_id,
            approved_by=req.approved_by or user.full_name,
            decision=req.decision,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/monitoring/sweep")
def trigger_monitoring_sweep(
    _user: AuthUser = Depends(require_roles("manager", "compliance")),
    db: Session = Depends(get_db),
) -> dict:
    return run_monitoring_sweep(db)


@router.get("/notifications")
def list_notifications(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    logs = db.scalars(select(NotificationLog).order_by(NotificationLog.sent_at.desc()).limit(50)).all()
    return [
        {
            "id": n.id,
            "recipient_email": n.recipient_email,
            "recipient_role": n.recipient_role,
            "channel": n.channel,
            "subject": n.subject,
            "body": n.body,
            "sent_at": n.sent_at.isoformat(),
        }
        for n in logs
    ]


@router.get("/tasks")
def list_remediation_tasks(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    tasks = db.scalars(select(RemediationTask).order_by(RemediationTask.due_at.asc())).all()
    return [
        {
            "id": t.id,
            "assignment_id": t.assignment_id,
            "rule_key": t.rule_key,
            "clause_ref": t.clause_ref,
            "title": t.title,
            "instructions": t.instructions,
            "severity": t.severity,
            "status": t.status,
            "due_at": t.due_at.isoformat(),
            "escalation_level": t.escalation_level,
        }
        for t in tasks
    ]


@router.get("/audit-logs")
def list_audit_logs(
    _user: AuthUser = Depends(require_roles("compliance", "manager")),
    db: Session = Depends(get_db),
) -> list[dict]:
    logs = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all()
    return [
        {
            "id": l.id,
            "actor_id": l.actor_id,
            "actor_type": l.actor_type,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "payload_json": l.payload_json,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
