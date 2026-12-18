"""Integration regression tests for the core workflow fixes (policy decisions, tasks, sweeps, evidence, impact)."""

from datetime import datetime, timedelta, timezone

from services.governance_service import run_monitoring_sweep

API = "/api/v1"
SOW_TITLE = "FinBank Cloud Migration SOW Policy"

MDM_RULE = {
    "rule_key": "device_mdm",
    "clause_ref": "SOW-3.1",
    "title": "Corporate MDM Encrypted Device",
    "category": "device_security",
    "severity": "provisional",
    "condition_json": {"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
    "evidence_type": "mdm_enrolled",
    "validity_days": 365,
    "grace_period_days": 14,
}
EXPERIENCE_RULE = {
    "rule_key": "cloud_experience",
    "clause_ref": "SOW-3.4",
    "title": "Minimum 2 Years Cloud Engineering Experience",
    "category": "certification",
    "severity": "hard_blocker",
    "condition_json": {"operator": "gte", "field": "years_experience", "value": 2},
    "grace_period_days": 0,
}
AWS_RULE = {
    "rule_key": "cloud_certification",
    "clause_ref": "SOW-5.1",
    "title": "AWS Solutions Architect Associate Certification",
    "category": "certification",
    "severity": "provisional",
    "condition_json": {"operator": "has_verified_evidence", "evidence_type": "aws_saa_cert"},
    "evidence_type": "aws_saa_cert",
    "validity_days": 730,
    "grace_period_days": 21,
}


def _ids(client):
    project = next(p for p in client.get(f"{API}/projects").json() if p["name"] == "FinBank Core Cloud Migration")
    people = {p["full_name"]: p["id"] for p in client.get(f"{API}/persons").json()}
    return project["id"], people


def _ingest(client, project_id, rules, raw_text="Policy update"):
    resp = client.post(
        f"{API}/policies/ingest",
        json={"scope_type": "project", "scope_id": project_id, "title": SOW_TITLE, "raw_text": raw_text, "rules_override": rules},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["version"]


def _assign(client, project_id, person_id, channel="manager_assignment"):
    resp = client.post(
        f"{API}/assignments/evaluate",
        json={"project_id": project_id, "person_id": person_id, "entry_channel": channel},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _tasks_for(client, assignment_id):
    return {t["rule_key"]: t for t in client.get(f"{API}/tasks").json() if t["assignment_id"] == assignment_id}


def test_policy_decisions_are_final_and_idempotent(seeded):
    client, _ = seeded
    project_id, people = _ids(client)
    _assign(client, project_id, people["Rohan Mehta"])

    draft = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE, AWS_RULE])
    first = client.post(f"{API}/policies/{draft['id']}/decision", json={"decision": "approve", "approved_by": "Legal"})
    assert first.status_code == 200
    notices_after_first = len(client.get(f"{API}/notifications").json())

    # Double-click / retry: rejected, and no duplicate re-evaluation or notices
    second = client.post(f"{API}/policies/{draft['id']}/decision", json={"decision": "approve", "approved_by": "Legal"})
    assert second.status_code == 409
    assert len(client.get(f"{API}/notifications").json()) == notices_after_first

    # A rejected draft can never be activated later
    other = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE])
    assert client.post(f"{API}/policies/{other['id']}/decision", json={"decision": "reject"}).status_code == 200
    assert client.post(f"{API}/policies/{other['id']}/decision", json={"decision": "approve"}).status_code == 409


def test_stale_draft_cannot_replace_newer_active_version(seeded):
    client, _ = seeded
    project_id, _ = _ids(client)
    older = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE, AWS_RULE])
    newer = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE])
    assert client.post(f"{API}/policies/{newer['id']}/decision", json={"decision": "approve"}).status_code == 200
    resp = client.post(f"{API}/policies/{older['id']}/decision", json={"decision": "approve"})
    assert resp.status_code == 409
    assert "stale" in resp.json()["detail"]


def test_overriding_a_blocked_draft_requires_justification(seeded):
    client, _ = seeded
    project_id, _ = _ids(client)
    unsafe = client.post(
        f"{API}/policies/ingest",
        json={
            "scope_type": "project",
            "scope_id": project_id,
            "title": SOW_TITLE,
            "raw_text": "All engineers must have adequate experience and agree to unpaid overtime.",
        },
    ).json()["version"]
    assert unsafe["appropriateness_report_json"]["overall_recommendation"] == "block_activation"

    no_notes = client.post(f"{API}/policies/{unsafe['id']}/decision", json={"decision": "approve"})
    assert no_notes.status_code == 409

    with_notes = client.post(
        f"{API}/policies/{unsafe['id']}/decision",
        json={"decision": "approve", "notes": "Legal reviewed: clause replaced by paid on-call in contract addendum"},
    )
    assert with_notes.status_code == 200
    audit = client.get(f"{API}/audit-logs").json()
    assert any(a["action"] == "policy_version_activated" and a["payload_json"].get("human_override_of_block") for a in audit)


def test_removed_rule_cancels_tasks_and_never_escalates(seeded):
    client, session_factory = seeded
    project_id, people = _ids(client)
    elena = _assign(client, project_id, people["Elena Vance"], channel="applicant_application")
    assert elena["overall_status"] == "PROVISIONAL"
    assert {"device_mdm", "security_training"} <= set(_tasks_for(client, elena["assignment_id"]))

    # v2 drops the MDM requirement
    draft = _ingest(client, project_id, [EXPERIENCE_RULE])
    assert client.post(f"{API}/policies/{draft['id']}/decision", json={"decision": "approve"}).status_code == 200

    tasks = _tasks_for(client, elena["assignment_id"])
    assert tasks["device_mdm"]["status"] == "cancelled"
    assert tasks["security_training"]["status"] == "open"

    # Long after every deadline: only the still-required rule escalates
    with session_factory() as db:
        sweep = run_monitoring_sweep(db, now=datetime.now(timezone.utc) + timedelta(days=60))
    escalated = {e["rule_key"] for e in sweep["overdue_escalations"] if e["task_id"] in {t["id"] for t in tasks.values()}}
    assert escalated == {"security_training"}

    elena_row = next(a for a in client.get(f"{API}/assignments").json() if a["id"] == elena["assignment_id"])
    assert elena_row["status"] == "blocked"  # applicants are blocked, not "non_compliant" staff


def test_renewal_reminders_are_sent_once_per_window(seeded):
    _, session_factory = seeded
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        first = run_monitoring_sweep(db, now=now)
        repeat = run_monitoring_sweep(db, now=now + timedelta(hours=1))
        later = run_monitoring_sweep(db, now=now + timedelta(days=14))

    assert first["reminders_sent"] >= 1
    assert repeat["reminders_sent"] == 0  # the hourly sweep no longer spams the same reminder
    assert later["reminders_sent"] >= 1  # next window (T-7) gets its own reminder
    assert len(repeat["expiring_evidence_alerts"]) >= 1  # the dashboard list still shows them


def test_expired_evidence_reevaluates_staff_immediately(seeded):
    client, session_factory = seeded
    project_id, people = _ids(client)
    priya = next(
        a for a in client.get(f"{API}/assignments").json() if a["person_name"] == "Priya Nair" and a["project_id"] == project_id
    )
    assert priya["status"] == "compliant"

    # Priya's MDM enrollment (seeded to expire in 20 days) lapses
    with session_factory() as db:
        run_monitoring_sweep(db, now=datetime.now(timezone.utc) + timedelta(days=25))

    priya = next(a for a in client.get(f"{API}/assignments").json() if a["id"] == priya["id"])
    assert priya["status"] == "remediation_pending"
    assert any(t["rule_key"] == "device_mdm" for t in priya["open_tasks"])


def test_uploaded_evidence_needs_a_reviewer(seeded):
    client, _ = seeded
    project_id, people = _ids(client)
    elena = _assign(client, project_id, people["Elena Vance"], channel="applicant_application")
    employee = {"X-AlignGuard-Role": "employee"}

    # An employee cannot self-verify through the JSON endpoint
    claim = client.post(
        f"{API}/evidence",
        headers=employee,
        json={"person_id": people["Elena Vance"], "evidence_type": "soc2_training", "verification_status": "verified"},
    ).json()
    assert claim["verification_status"] == "pending"
    assert claim["reevaluated_assignments"] == []

    # Unsupported file types are refused
    bad = client.post(
        f"{API}/evidence/upload",
        data={"person_id": people["Elena Vance"], "evidence_type": "soc2_training"},
        files={"file": ("cert.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad.status_code == 400

    # Employees cannot review; a reviewer can
    assert client.post(f"{API}/evidence/{claim['evidence_id']}/review", headers=employee, json={"decision": "verified"}).status_code == 403
    reviewed = client.post(f"{API}/evidence/{claim['evidence_id']}/review", json={"decision": "verified"}).json()
    assert reviewed["verification_status"] == "verified"
    tasks = _tasks_for(client, elena["assignment_id"])
    assert tasks["security_training"]["status"] == "completed"
    assert tasks["device_mdm"]["status"] == "open"


def test_impact_report_counts_new_gaps_and_compliance_delta(seeded):
    client, _ = seeded
    project_id, people = _ids(client)
    _assign(client, project_id, people["Rohan Mehta"])  # COMPLIANT employee (Priya is seeded compliant too)

    v2 = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE, AWS_RULE])
    impact = client.post(f"{API}/policies/{v2['id']}/decision", json={"decision": "approve"}).json()["impact"]
    assert impact["staff_compliance_before_pct"] == 100
    assert impact["staff_compliance_after_pct"] == 0
    assert impact["sla_risk"] == "medium"  # the new gap is provisional (21-day grace)
    names = {s["person_name"] for s in impact["impacted_staff"]}
    assert {"Rohan Mehta", "Priya Nair"} <= names
    assert all(s["new_gap_rule_keys"] == ["cloud_certification"] for s in impact["impacted_staff"])

    notices = len(client.get(f"{API}/notifications").json())

    # Re-issuing the same requirements creates no new gaps -> nobody is notified again
    v3 = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE, AWS_RULE])
    impact3 = client.post(f"{API}/policies/{v3['id']}/decision", json={"decision": "approve"}).json()["impact"]
    assert impact3["impacted_count"] == 0
    assert len(client.get(f"{API}/notifications").json()) == notices


def test_health_reports_agent_mode(seeded):
    client, _ = seeded
    agents = client.get("/health").json()["agents"]
    assert agents == {"provider": "heuristic", "model": "deterministic-fallback", "ai_enabled": False}


# ---------------------------------------------------------------------------
# Regression tests for issues found in independent review
# ---------------------------------------------------------------------------
from db.models.compliance import EvidenceRecord  # noqa: E402
from db.models.governance import NotificationLog  # noqa: E402
from db.models.organization import Person  # noqa: E402


def _assignment(client, assignment_id):
    return next(a for a in client.get(f"{API}/assignments").json() if a["id"] == assignment_id)


def test_rule_downgraded_to_advisory_is_never_escalated(seeded):
    client, session_factory = seeded
    project_id, people = _ids(client)
    elena = _assign(client, project_id, people["Elena Vance"], channel="applicant_application")

    advisory_mdm = {**MDM_RULE, "severity": "advisory"}
    draft = _ingest(client, project_id, [advisory_mdm, EXPERIENCE_RULE])
    assert client.post(f"{API}/policies/{draft['id']}/decision", json={"decision": "approve"}).status_code == 200
    assert _tasks_for(client, elena["assignment_id"])["device_mdm"]["status"] == "cancelled"

    with session_factory() as db:
        sweep = run_monitoring_sweep(db, now=datetime.now(timezone.utc) + timedelta(days=60))
    assert all(e["rule_key"] != "device_mdm" for e in sweep["overdue_escalations"])


def test_blocked_newcomer_employee_is_not_promoted_to_staff(seeded):
    client, session_factory = seeded
    devon = next(a for a in client.get(f"{API}/assignments").json() if a["person_name"] == "Devon Brooks")
    assert devon["status"] == "blocked"  # failed the EU residency gate as a newcomer

    with session_factory() as db:
        run_monitoring_sweep(db, now=datetime.now(timezone.utc) + timedelta(days=2))
    assert _assignment(client, devon["id"])["status"] == "blocked"


def test_escalated_status_survives_later_reevaluation(seeded):
    client, session_factory = seeded
    liam = next(a for a in client.get(f"{API}/assignments").json() if a["person_name"] == "Liam O'Connor")
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        run_monitoring_sweep(db, now=now + timedelta(days=15))
    assert _assignment(client, liam["id"])["status"] == "non_compliant"

    # Months later another credential expires and triggers a re-evaluation
    with session_factory() as db:
        run_monitoring_sweep(db, now=now + timedelta(days=121))
    assert _assignment(client, liam["id"])["status"] == "non_compliant"


def test_renewed_evidence_stops_old_reminders(seeded):
    client, session_factory = seeded
    _, people = _ids(client)
    priya_id = people["Priya Nair"]
    renewal = client.post(
        f"{API}/evidence", json={"person_id": priya_id, "evidence_type": "mdm_enrolled", "validity_days": 365}
    )
    assert renewal.json()["verification_status"] == "verified"

    now = datetime.now(timezone.utc)
    with session_factory() as db:
        for days in (8, 14, 19, 21):
            run_monitoring_sweep(db, now=now + timedelta(days=days))
        email = db.get(Person, priya_id).email
        subjects = [n.subject for n in db.query(NotificationLog).filter(NotificationLog.recipient_email == email).all()]
    assert not any("mdm_enrolled" in s and ("Renewal Reminder" in s or "[Expired]" in s) for s in subjects)


def test_change_notice_only_covers_the_new_requirement(seeded):
    client, _ = seeded
    project_id, people = _ids(client)
    _assign(client, project_id, people["Elena Vance"], channel="applicant_application")  # 14-day tasks open

    v2 = _ingest(client, project_id, [MDM_RULE, EXPERIENCE_RULE, AWS_RULE])  # AWS: 21-day grace
    impact = client.post(f"{API}/policies/{v2['id']}/decision", json={"decision": "approve"}).json()["impact"]
    elena = next(s for s in impact["impacted_staff"] if s["person_name"] == "Elena Vance")
    assert elena["new_gap_rule_keys"] == ["cloud_certification"]
    due = datetime.fromisoformat(elena["due_at"])
    assert due - datetime.now(timezone.utc) > timedelta(days=20)  # the AWS deadline, not the older 14-day one


def test_rejected_evidence_notifies_the_person_and_tasks_show_needed_evidence(seeded):
    client, session_factory = seeded
    project_id, people = _ids(client)
    elena = _assign(client, project_id, people["Elena Vance"], channel="applicant_application")
    open_tasks = _assignment(client, elena["assignment_id"])["open_tasks"]
    assert {t["rule_key"]: t["evidence_type"] for t in open_tasks} == {
        "security_training": "soc2_training",
        "device_mdm": "mdm_enrolled",
    }

    claim = client.post(
        f"{API}/evidence",
        headers={"X-AlignGuard-Role": "employee"},
        json={"person_id": people["Elena Vance"], "evidence_type": "soc2_training"},
    ).json()
    client.post(f"{API}/evidence/{claim['evidence_id']}/review", json={"decision": "rejected", "notes": "Blurry scan"})
    with session_factory() as db:
        email = db.get(Person, people["Elena Vance"]).email
        record = db.get(EvidenceRecord, claim["evidence_id"])
        assert record.verification_status == "rejected"
        assert db.query(NotificationLog).filter(
            NotificationLog.recipient_email == email, NotificationLog.subject.like("%was rejected%")
        ).count() == 1
