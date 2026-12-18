"""End-to-end integration tests covering all 4 AlignGuard workflows."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db.session import Base, get_db
import db.models  # noqa: F401
from main import app
from seed import seed_initial_data


def _create_test_client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSessionLocal() as db:
        seed_initial_data(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_full_end_to_end_workflows():
    client = _create_test_client()

    projects = client.get("/api/v1/projects").json()
    cloud_proj = next(p for p in projects if "FinBank Core Cloud Migration" in p["name"])
    persons = client.get("/api/v1/persons").json()
    rohan = next(p for p in persons if p["full_name"] == "Rohan Mehta")
    elena = next(p for p in persons if p["full_name"] == "Elena Vance")
    marcus = next(p for p in persons if p["full_name"] == "Marcus Cole")

    # 1. Workflow 2A: Applicant Screening (Elena -> PROVISIONAL, Marcus -> BLOCKED)
    elena_gate = client.post(
        "/api/v1/assignments/evaluate",
        json={"project_id": cloud_proj["id"], "person_id": elena["id"], "entry_channel": "applicant_application"},
    ).json()
    assert elena_gate["overall_status"] == "PROVISIONAL"
    assert len(elena_gate["remediation_tasks"]) == 2

    marcus_gate = client.post(
        "/api/v1/assignments/evaluate",
        json={"project_id": cloud_proj["id"], "person_id": marcus["id"], "entry_channel": "applicant_application"},
    ).json()
    assert marcus_gate["overall_status"] == "BLOCKED"

    # 2. Workflow 2B: Manager assigns Project to Employee (Rohan -> COMPLIANT)
    rohan_assign = client.post(
        "/api/v1/assignments/evaluate",
        json={
            "project_id": cloud_proj["id"],
            "person_id": rohan["id"],
            "entry_channel": "manager_assignment",
            "assigned_by": "Alex Morgan (PM)",
        },
    ).json()
    assert rohan_assign["overall_status"] == "COMPLIANT"
    assert rohan_assign["entry_channel"] == "manager_assignment"

    # 3. Workflow 1: Ingest inappropriate policy -> flagged by Appropriateness Agent
    bad_ingest = client.post(
        "/api/v1/policies/ingest",
        json={
            "scope_type": "project",
            "scope_id": cloud_proj["id"],
            "title": "FinBank Cloud Migration SOW Policy",
            "raw_text": "All engineers must have adequate experience and agree to unpaid overtime.",
        },
    ).json()
    report = bad_ingest["version"]["appropriateness_report_json"]
    assert report["overall_recommendation"] == "block_activation"
    assert any(f["finding_type"] == "legal_hr_risk" for f in report["findings"])

    # 4. Workflow 1 + 3: Valid policy update adds AWS SAA cert -> HITL approve -> re-evaluates Priya & Rohan
    v2_ingest = client.post(
        "/api/v1/policies/ingest",
        json={
            "scope_type": "project",
            "scope_id": cloud_proj["id"],
            "title": "FinBank Cloud Migration SOW Policy",
            "raw_text": "Project requires enrolled MDM device within 14 days.\nAll engineers must hold AWS SAA certification within 21 days.",
            "rules_override": [
                {
                    "rule_key": "device_mdm",
                    "clause_ref": "SOW-3.1",
                    "title": "Corporate MDM Encrypted Device",
                    "category": "device_security",
                    "severity": "provisional",
                    "condition_json": {"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
                    "evidence_type": "mdm_enrolled",
                    "validity_days": 365,
                    "grace_period_days": 14,
                    "grandfathering_mode": "none",
                    "is_ambiguous": False,
                },
                {
                    "rule_key": "cloud_experience",
                    "clause_ref": "SOW-3.4",
                    "title": "Minimum 2 Years Cloud Engineering Experience",
                    "category": "certification",
                    "severity": "hard_blocker",
                    "condition_json": {"operator": "gte", "field": "years_experience", "value": 2},
                    "grace_period_days": 0,
                    "grandfathering_mode": "none",
                    "is_ambiguous": False,
                },
                {
                    "rule_key": "cloud_certification",
                    "clause_ref": "SOW-5.1",
                    "title": "AWS Solutions Architect Associate Certification",
                    "category": "certification",
                    "severity": "provisional",
                    "condition_json": {"operator": "has_verified_evidence", "evidence_type": "aws_saa_cert"},
                    "evidence_type": "aws_saa_cert",
                    "validity_days": 730,
                    "grace_period_days": 21,
                    "grandfathering_mode": "none",
                    "is_ambiguous": False,
                },
            ],
        },
    ).json()
    assert v2_ingest["version"]["appropriateness_report_json"]["overall_recommendation"] == "approve"

    activated = client.post(
        f"/api/v1/policies/{v2_ingest['version']['id']}/decision",
        json={"approved_by": "Legal Lead", "decision": "approve"},
    ).json()
    # Priya, Rohan, and Elena (provisional) should be re-evaluated and notified!
    assert activated["impact"]["impacted_count"] >= 2

    notifications = client.get("/api/v1/notifications").json()
    assert any("FinBank Core Cloud Migration" in n["subject"] for n in notifications)

    # 5. Evidence submission resolves Rohan's new AWS SAA gap -> back to COMPLIANT
    ev_resp = client.post(
        "/api/v1/evidence",
        json={"person_id": rohan["id"], "evidence_type": "aws_saa_cert", "validity_days": 730},
    ).json()
    assert ev_resp["reevaluated_assignments"][0]["overall_status"] == "COMPLIANT"

    # 6. Waiver request + approval resolves gap for Priya
    priya_assign = next(
        a for a in client.get("/api/v1/assignments").json()
        if a["person_name"] == "Priya Nair" and a["project_id"] == cloud_proj["id"]
    )
    waiver = client.post(
        "/api/v1/waivers",
        json={
            "assignment_id": priya_assign["id"],
            "rule_key": "cloud_certification",
            "waiver_type": "temporary_extension",
            "justification": "Exam booked for next month",
            "requested_by": "Alex Morgan (PM)",
            "extension_days": 45,
        },
    ).json()
    decided = client.post(
        f"/api/v1/waivers/{waiver['id']}/decision",
        json={"approved_by": "Client Sponsor", "decision": "approved"},
    ).json()
    assert decided["evaluation"]["overall_status"] == "COMPLIANT"

    # 7. Audit logs & monitoring sweep
    sweep = client.post("/api/v1/monitoring/sweep").json()
    assert len(sweep["expiring_evidence_alerts"]) >= 1
    logs = client.get("/api/v1/audit-logs").json()
    assert len(logs) >= 5

    # 8. File upload ingestion (.txt policy) & evidence upload
    file_ingest = client.post(
        "/api/v1/policies/ingest-file",
        data={"scope_type": "project", "scope_id": cloud_proj["id"], "title": "Uploaded Addendum"},
        files={"file": ("addendum.txt", b"All personnel must complete SOC2 security training within 10 days.", "text/plain")},
    )
    assert file_ingest.status_code == 200
    assert len(file_ingest.json()["version"]["rules"]) == 1

    ev_upload = client.post(
        "/api/v1/evidence/upload",
        data={"person_id": elena["id"], "evidence_type": "soc2_training", "validity_days": "365"},
        files={"file": ("soc2_cert.pdf", b"%PDF-1.4 fake cert bytes", "application/pdf")},
    )
    assert ev_upload.status_code == 200
    # Uploaded documents are only claims until a reviewer verifies them
    assert ev_upload.json()["verification_status"] == "pending"
    assert ev_upload.json()["reevaluated_assignments"] == []
    reviewed = client.post(
        f"/api/v1/evidence/{ev_upload.json()['evidence_id']}/review",
        json={"decision": "verified", "notes": "Certificate checked"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["verification_status"] == "verified"

    # 9. JWT Auth & RBAC enforcement
    recruiter_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "rec-1", "full_name": "Recruiter One", "role": "recruiter"},
    ).json()
    rec_headers = {"Authorization": f"Bearer {recruiter_login['access_token']}"}
    draft_id = file_ingest.json()["version"]["id"]
    forbidden = client.post(
        f"/api/v1/policies/{draft_id}/decision",
        headers=rec_headers,
        json={"approved_by": "Recruiter One", "decision": "approve"},
    )
    assert forbidden.status_code == 403

    # 10. Create client, project, and verify dashboard summary
    new_client = client.post("/api/v1/clients", json={"name": "Acme Robotics", "industry": "Robotics"}).json()
    new_project = client.post(
        "/api/v1/projects",
        json={"client_id": new_client["id"], "name": "Telemetry Platform", "description": "Cloud telemetry"},
    ).json()
    assert new_project["client_name"] == "Acme Robotics"

    summary = client.get("/api/v1/dashboard/summary").json()
    assert summary["clients_count"] >= 3
    assert summary["projects_count"] >= 3

    # 11. Admin 1-stop incoming company + 18-month project + initial policy onboarding
    onboarded = client.post(
        "/api/v1/clients/onboard",
        json={
            "company_name": "NovaPay Technologies",
            "industry": "FinTech Payments",
            "project_name": "NovaPay Real-Time Settlement Gateway",
            "project_description": "18-month settlement platform",
            "duration_months": 18,
            "msa_policy_title": "NovaPay MSA",
            "msa_policy_text": "All personnel must sign the client NDA before onboarding.",
            "project_policy_title": "NovaPay Settlement SOW Policy",
            "project_policy_text": "Personnel must complete SOC2 security training within 14 days.",
            "auto_activate": True,
        },
    )
    assert onboarded.status_code == 200
    ob_data = onboarded.json()
    assert ob_data["project"]["duration_months"] == 18
    assert ob_data["msa_policy"]["status"] == "active"
    assert ob_data["project_policy"]["status"] == "active"
