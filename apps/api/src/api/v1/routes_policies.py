"""Policy ingestion (text & PDF/DOCX), 3-layer compilation, appropriateness audit, and HITL activation routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.document_parser import extract_text_from_upload
from core.security import AuthUser, get_current_user, require_roles
from db.models.policy import PolicyVersion
from db.session import get_db
from schemas.api import PolicyApprovalRequest, PolicyIngestRequest
from services.assignment_service import load_effective_project_rules
from services.policy_service import (
    PolicyStateError,
    approve_and_activate_policy,
    ingest_policy_draft,
    serialize_policy_version,
)

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.get("")
def list_policy_versions(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    versions = db.scalars(select(PolicyVersion).order_by(PolicyVersion.created_at.desc())).all()
    return [serialize_policy_version(db, v) for v in versions]


@router.post("/ingest")
def ingest_policy(
    req: PolicyIngestRequest,
    _user: AuthUser = Depends(require_roles("compliance", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    return ingest_policy_draft(
        db,
        scope_type=req.scope_type,
        scope_id=req.scope_id,
        title=req.title,
        raw_text=req.raw_text,
        rules_override=req.rules_override,
        auto_activate=False,
    )


@router.post("/ingest-file")
async def ingest_policy_file(
    scope_type: str = Form(...),
    scope_id: str = Form(...),
    title: str = Form(...),
    file: UploadFile = File(...),
    _user: AuthUser = Depends(require_roles("compliance", "manager")),
    db: Session = Depends(get_db),
) -> dict:
    content = await file.read()
    try:
        extracted_text = extract_text_from_upload(file.filename or "policy.txt", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not extracted_text.strip():
        raise HTTPException(status_code=400, detail="Uploaded document contained no extractable text.")

    return ingest_policy_draft(
        db,
        scope_type=scope_type,
        scope_id=scope_id,
        title=title,
        raw_text=extracted_text,
        auto_activate=False,
    )


@router.post("/{version_id}/decision")
def decide_policy_version(
    version_id: str,
    req: PolicyApprovalRequest,
    user: AuthUser = Depends(require_roles("compliance")),
    db: Session = Depends(get_db),
) -> dict:
    try:
        approver = req.approved_by or user.full_name
        impact = approve_and_activate_policy(
            db,
            version_id=version_id,
            approved_by=approver,
            decision=req.decision,
            notes=req.notes,
        )
        ver = db.get(PolicyVersion, version_id)
        return {
            "version": serialize_policy_version(db, ver) if ver else None,
            "impact": impact,
        }
    except PolicyStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/project/{project_id}/effective")
def get_effective_project_stack(
    project_id: str,
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        rules, stack, _ = load_effective_project_rules(db, project_id)
        return {
            "project_id": project_id,
            "version_stack": stack,
            "compiled_rules": [
                {
                    "rule_key": r.rule_key,
                    "clause_ref": r.clause_ref,
                    "title": r.title,
                    "scope_type": r.scope_type,
                    "severity": r.severity,
                    "grace_period_days": r.grace_period_days,
                    "grandfathering_mode": r.grandfathering_mode,
                    "evidence_type": r.evidence_type,
                }
                for r in rules
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
