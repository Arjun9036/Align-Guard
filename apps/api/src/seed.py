"""Seed realistic AlignGuard demo data if the database is empty."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models.compliance import EvidenceRecord
from db.models.organization import Client, Person, Project
from schemas.agent_outputs import ExtractedRuleDTO
from services.assignment_service import create_or_evaluate_assignment
from services.governance_service import create_waiver_request
from services.policy_service import ingest_policy_draft


def seed_initial_data(db: Session) -> None:
    """Populate Company Baseline, Client MSAs, Project SOWs, Staff, Applicants, Pending Review & Waiver."""
    if db.scalar(select(Client)) is not None:
        return

    now = datetime.now(timezone.utc)

    # 1. Clients & Projects
    finbank = Client(name="FinBank Global", industry="Financial Services")
    healthcore = Client(name="HealthCore Systems", industry="Healthcare")
    vanguard = Client(name="Vanguard Logistics", industry="Supply Chain")
    db.add_all([finbank, healthcore, vanguard])
    db.flush()

    cloud_proj = Project(
        client_id=finbank.id,
        name="FinBank Core Cloud Migration",
        description="Long-term regulated banking infrastructure modernization on AWS.",
    )
    portal_proj = Project(
        client_id=healthcore.id,
        name="HealthCore Patient Portal",
        description="HIPAA-governed patient engagement web portal.",
    )
    ledger_proj = Project(
        client_id=vanguard.id,
        name="Vanguard Telemetry Platform",
        description="Real-time fleet telemetry and EU customs pipeline.",
    )
    db.add_all([cloud_proj, portal_proj, ledger_proj])
    db.flush()

    # 2. Layer 1: Company Baseline Policy
    ingest_policy_draft(
        db,
        scope_type="company",
        scope_id="company",
        title="Company Global Baseline Policy",
        raw_text="All personnel must complete standard background check and annual SOC2 security training within 14 days.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="background_check",
                clause_ref="BASE-1.1",
                title="Standard Background Verification",
                category="background_check",
                severity="hard_blocker",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "bg_check_standard"},
                evidence_type="bg_check_standard",
                validity_days=365,
                grace_period_days=0,
            ),
            ExtractedRuleDTO(
                rule_key="security_training",
                clause_ref="BASE-2.1",
                title="Annual SOC2 Security Training",
                category="training",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "soc2_training"},
                evidence_type="soc2_training",
                validity_days=365,
                grace_period_days=14,
            ),
        ],
        auto_activate=True,
    )

    # 3. Layer 2: Client MSA Policies
    ingest_policy_draft(
        db,
        scope_type="client",
        scope_id=finbank.id,
        title="FinBank Master Services Agreement (MSA)",
        raw_text="All FinBank contractors must sign the FinBank NDA prior to Day 1.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="nda_signed",
                clause_ref="MSA-4.2",
                title="FinBank Mutual NDA Executed",
                category="legal_nda",
                severity="hard_blocker",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "nda_signed"},
                evidence_type="nda_signed",
                grace_period_days=0,
            )
        ],
        auto_activate=True,
    )

    ingest_policy_draft(
        db,
        scope_type="client",
        scope_id=healthcore.id,
        title="HealthCore HIPAA Master Addendum",
        raw_text="All HealthCore personnel require signed NDA and HIPAA/ISO training within 10 days.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="nda_signed",
                clause_ref="HC-MSA-1.1",
                title="HealthCore HIPAA NDA Executed",
                category="legal_nda",
                severity="hard_blocker",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "nda_signed"},
                evidence_type="nda_signed",
                grace_period_days=0,
            )
        ],
        auto_activate=True,
    )

    # 4. Layer 3: Project SOWs
    ingest_policy_draft(
        db,
        scope_type="project",
        scope_id=cloud_proj.id,
        title="FinBank Cloud Migration SOW Policy",
        raw_text="Project requires enrolled MDM device within 14 days and minimum 2 years cloud experience.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="device_mdm",
                clause_ref="SOW-3.1",
                title="Corporate MDM Encrypted Device",
                category="device_security",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
                evidence_type="mdm_enrolled",
                validity_days=365,
                grace_period_days=14,
            ),
            ExtractedRuleDTO(
                rule_key="cloud_experience",
                clause_ref="SOW-3.4",
                title="Minimum 2 Years Cloud Engineering Experience",
                category="certification",
                severity="hard_blocker",
                condition_json={"operator": "gte", "field": "years_experience", "value": 2},
                grace_period_days=0,
            ),
        ],
        auto_activate=True,
    )

    ingest_policy_draft(
        db,
        scope_type="project",
        scope_id=portal_proj.id,
        title="HealthCore Portal SOW v1",
        raw_text="Portal staff require MDM device enrollment within 10 days.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="device_mdm",
                clause_ref="HC-SOW-2.1",
                title="MDM Encrypted Workstation",
                category="device_security",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
                evidence_type="mdm_enrolled",
                validity_days=365,
                grace_period_days=10,
            ),
        ],
        auto_activate=True,
    )

    # Pending HITL review draft on HealthCore so Review Queue badge lights up immediately
    ingest_policy_draft(
        db,
        scope_type="project",
        scope_id=portal_proj.id,
        title="HealthCore Portal SOW v1",
        raw_text="Portal staff require MDM device enrollment within 10 days.\nEngineers must hold AWS SAA certification within 2 days.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="device_mdm",
                clause_ref="HC-SOW-2.1",
                title="MDM Encrypted Workstation",
                category="device_security",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
                evidence_type="mdm_enrolled",
                validity_days=365,
                grace_period_days=10,
            ),
            ExtractedRuleDTO(
                rule_key="cloud_certification",
                clause_ref="HC-SOW-4.0",
                title="AWS Solutions Architect Certification",
                category="certification",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "aws_saa_cert"},
                evidence_type="aws_saa_cert",
                validity_days=730,
                grace_period_days=2,
            ),
        ],
        auto_activate=False,
    )

    ingest_policy_draft(
        db,
        scope_type="project",
        scope_id=ledger_proj.id,
        title="Vanguard EU Telemetry SOW",
        raw_text="All project engineers must operate from EU data residency location.",
        rules_override=[
            ExtractedRuleDTO(
                rule_key="work_location",
                clause_ref="VG-1.4",
                title="EU Data Residency Location",
                category="location",
                severity="hard_blocker",
                condition_json={"operator": "in", "field": "location", "value": ["EU"]},
                grace_period_days=0,
            )
        ],
        auto_activate=True,
    )

    # 5. People (FinBank test personas + extra realistic staff)
    priya = Person(
        full_name="Priya Nair",
        email="priya.nair@alignguard.io",
        person_type="employee",
        role_title="Senior Cloud Architect",
        attributes_json={"location": "EU", "years_experience": 6},
    )
    rohan = Person(
        full_name="Rohan Mehta",
        email="rohan.mehta@alignguard.io",
        person_type="employee",
        role_title="DevOps Engineer",
        attributes_json={"location": "US", "years_experience": 4},
    )
    elena = Person(
        full_name="Elena Vance",
        email="elena.vance@candidate.io",
        person_type="applicant",
        role_title="Cloud Engineer",
        attributes_json={"location": "EU", "years_experience": 3},
    )
    marcus = Person(
        full_name="Marcus Cole",
        email="marcus.cole@candidate.io",
        person_type="applicant",
        role_title="Junior Engineer",
        attributes_json={"location": "US", "years_experience": 1},
    )
    sophia = Person(
        full_name="Sophia Chen",
        email="sophia.chen@alignguard.io",
        person_type="employee",
        role_title="Security Platform Lead",
        attributes_json={"location": "EU", "years_experience": 7},
    )
    liam = Person(
        full_name="Liam O'Connor",
        email="liam.oconnor@alignguard.io",
        person_type="employee",
        role_title="Full-Stack Engineer",
        attributes_json={"location": "EU", "years_experience": 5},
    )
    devon = Person(
        full_name="Devon Brooks",
        email="devon.brooks@alignguard.io",
        person_type="employee",
        role_title="Platform SRE",
        attributes_json={"location": "US", "years_experience": 4},
    )
    db.add_all([priya, rohan, elena, marcus, sophia, liam, devon])
    db.flush()

    # 6. Evidence Records
    for person in (priya, rohan, sophia):
        db.add_all(
            [
                EvidenceRecord(person_id=person.id, evidence_type="bg_check_standard", verification_status="verified", expires_at=now + timedelta(days=200)),
                EvidenceRecord(person_id=person.id, evidence_type="soc2_training", verification_status="verified", expires_at=now + timedelta(days=180)),
                EvidenceRecord(person_id=person.id, evidence_type="nda_signed", verification_status="verified"),
                EvidenceRecord(person_id=person.id, evidence_type="mdm_enrolled", verification_status="verified", expires_at=now + timedelta(days=20)),
            ]
        )

    # Liam has NDA + BG check + MDM, missing SOC2 -> PROVISIONAL on HealthCore
    db.add_all(
        [
            EvidenceRecord(person_id=liam.id, evidence_type="bg_check_standard", verification_status="verified", expires_at=now + timedelta(days=280)),
            EvidenceRecord(person_id=liam.id, evidence_type="nda_signed", verification_status="verified"),
            EvidenceRecord(person_id=liam.id, evidence_type="mdm_enrolled", verification_status="verified", expires_at=now + timedelta(days=120)),
        ]
    )

    # Devon has BG check + SOC2, located in US -> BLOCKED on Vanguard (EU residency required)
    db.add_all(
        [
            EvidenceRecord(person_id=devon.id, evidence_type="bg_check_standard", verification_status="verified", expires_at=now + timedelta(days=250)),
            EvidenceRecord(person_id=devon.id, evidence_type="soc2_training", verification_status="verified", expires_at=now + timedelta(days=90)),
        ]
    )

    # Elena has NDA + bg check + exp=3, missing provisional SOC2 + MDM -> PROVISIONAL
    db.add_all(
        [
            EvidenceRecord(person_id=elena.id, evidence_type="bg_check_standard", verification_status="verified", expires_at=now + timedelta(days=300)),
            EvidenceRecord(person_id=elena.id, evidence_type="nda_signed", verification_status="verified"),
        ]
    )
    db.commit()

    # 7. Seed initial assignments across all 3 projects (keeping Rohan, Elena, Marcus un-assigned on FinBank for tests)
    create_or_evaluate_assignment(
        db,
        project_id=cloud_proj.id,
        person_id=priya.id,
        entry_channel="manager_assignment",
        assigned_by="Alex Morgan (PM)",
    )
    create_or_evaluate_assignment(
        db,
        project_id=portal_proj.id,
        person_id=sophia.id,
        entry_channel="manager_assignment",
        assigned_by="Alex Morgan (PM)",
    )
    liam_portal = create_or_evaluate_assignment(
        db,
        project_id=portal_proj.id,
        person_id=liam.id,
        entry_channel="manager_assignment",
        assigned_by="Alex Morgan (PM)",
    )
    create_or_evaluate_assignment(
        db,
        project_id=ledger_proj.id,
        person_id=sophia.id,
        entry_channel="manager_assignment",
        assigned_by="Sarah Jenkins (VP Delivery)",
    )
    create_or_evaluate_assignment(
        db,
        project_id=ledger_proj.id,
        person_id=devon.id,
        entry_channel="manager_assignment",
        assigned_by="Sarah Jenkins (VP Delivery)",
    )

    # Seed one pending waiver so Waivers queue lights up immediately
    create_waiver_request(
        db,
        assignment_id=liam_portal["assignment_id"],
        rule_key="security_training",
        waiver_type="temporary_extension",
        justification="Attending annual security bootcamp next Tuesday",
        requested_by="Alex Morgan (PM)",
        extension_days=14,
    )
