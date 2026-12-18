"""Safety tests for the AI agent layer: deterministic checks can never be bypassed by the LLM."""

from datetime import datetime, timezone

import agents.appropriateness_agent as approp
import agents.notification_agent as notif
from agents.appropriateness_agent import evaluate_policy_appropriateness
from agents.notification_agent import compose_remediation_notification
from core.policy_compiler import CompiledRule
from schemas.agent_outputs import AppropriatenessFinding, AppropriatenessReport, ExtractedRuleDTO, NotificationBundle


def _baseline(key: str, severity: str, condition: dict, grace: int = 0) -> CompiledRule:
    return CompiledRule(
        id=f"base-{key}",
        policy_version_id="v-base",
        scope_type="company",
        scope_id="company",
        rule_key=key,
        clause_ref="BASE-1",
        title=f"Baseline {key}",
        description="",
        category="background_check",
        severity=severity,
        condition_json=condition,
        evidence_type=condition.get("evidence_type"),
        validity_days=365,
        grace_period_days=grace,
        grandfathering_mode="none",
        is_ambiguous=False,
    )


def _proposed(key: str, severity: str, condition: dict, grace: int = 0) -> ExtractedRuleDTO:
    return ExtractedRuleDTO(
        rule_key=key,
        clause_ref="SOW-1",
        title=f"Proposed {key}",
        category="background_check",
        severity=severity,
        condition_json=condition,
        grace_period_days=grace,
    )


TIER2 = {"operator": "has_verified_evidence", "evidence_type": "bg_check_tier2"}
STANDARD = {"operator": "has_verified_evidence", "evidence_type": "bg_check_standard"}


def test_llm_approval_cannot_hide_baseline_weakening(monkeypatch):
    # The LLM (wrongly) says everything is fine and cites a rule that does not exist
    monkeypatch.setattr(
        approp,
        "call_structured_llm",
        lambda **_: AppropriatenessReport(
            overall_recommendation="approve",
            findings=[
                AppropriatenessFinding(
                    severity="info",
                    finding_type="ambiguity",
                    rule_key="made_up_rule",
                    clause_ref="X-9",
                    message="hallucinated",
                    recommendation="n/a",
                )
            ],
            summary="Looks good",
        ),
    )
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("background_check", "advisory", TIER2)],
        parent_baseline_rules=[_baseline("background_check", "hard_blocker", TIER2)],
        existing_project_rules=[],
    )
    assert report.overall_recommendation == "block_activation"
    assert any(f.finding_type == "baseline_conflict" and f.severity == "critical" for f in report.findings)
    # Hallucinated citations are dropped
    assert all(f.rule_key != "made_up_rule" for f in report.findings)


def test_ai_findings_are_added_and_tagged(monkeypatch):
    monkeypatch.setattr(
        approp,
        "call_structured_llm",
        lambda **_: AppropriatenessReport(
            overall_recommendation="approve_with_caution",
            findings=[
                AppropriatenessFinding(
                    severity="warning",
                    finding_type="feasibility_risk",
                    rule_key="background_check",
                    clause_ref="SOW-1",
                    message="Enhanced checks take 3+ weeks in this region.",
                    recommendation="Allow 21 days.",
                )
            ],
            summary="One timing risk.",
        ),
    )
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("background_check", "hard_blocker", TIER2)],
        parent_baseline_rules=[],
        existing_project_rules=[],
    )
    ai = [f for f in report.findings if f.source == "ai"]
    assert len(ai) == 1 and ai[0].finding_type == "feasibility_risk"
    assert report.overall_recommendation == "require_revision"
    assert "AI reviewer" in report.summary


def test_predicate_downgrade_is_flagged_even_when_severity_matches():
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("background_check", "hard_blocker", STANDARD)],
        parent_baseline_rules=[_baseline("background_check", "hard_blocker", TIER2)],
        existing_project_rules=[],
    )
    assert any(f.finding_type == "baseline_conflict" and f.severity == "warning" for f in report.findings)


def test_disjoint_location_vs_baseline_blocks_activation():
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("work_location", "hard_blocker", {"operator": "in", "field": "location", "value": ["IN"]})],
        parent_baseline_rules=[
            _baseline("work_location", "hard_blocker", {"operator": "in", "field": "location", "value": ["US"]})
        ],
        existing_project_rules=[],
    )
    assert report.overall_recommendation == "block_activation"


GAPS = [
    {"rule_key": "cloud_certification", "clause_ref": "SOW-5.1", "title": "AWS SAA", "reason": "Missing", "severity": "provisional"},
]
DUE = datetime(2026, 7, 1, 9, 0, tzinfo=timezone.utc)


def test_ai_notification_with_wrong_deadline_falls_back_to_template(monkeypatch):
    monkeypatch.setattr(
        notif,
        "call_structured_llm",
        lambda **_: NotificationBundle(
            employee_subject="Friendly reminder",
            employee_message="Please get certified when you can (SOW-5.1), no rush - by 2026-08-15 is fine.",
            pm_summary_bullet_points=[],
        ),
    )
    bundle = compose_remediation_notification(person_name="Rohan", project_name="FinBank", gaps=GAPS, due_at=DUE)
    assert "2026-07-01" in bundle.employee_message
    assert "no rush" not in bundle.employee_message


def test_ai_notification_with_correct_facts_is_used(monkeypatch):
    ai_bundle = NotificationBundle(
        employee_subject="Action required by 2026-07-01",
        employee_message="Hi Rohan, upload your AWS SAA certificate for [SOW-5.1] by 2026-07-01 09:00 UTC.",
        pm_summary_bullet_points=["Rohan: 1 gap"],
    )
    monkeypatch.setattr(notif, "call_structured_llm", lambda **_: ai_bundle)
    bundle = compose_remediation_notification(person_name="Rohan", project_name="FinBank", gaps=GAPS, due_at=DUE)
    assert bundle == ai_bundle


def test_impossible_combination_across_three_layers_blocks():
    company = _baseline("work_location", "hard_blocker", {"operator": "in", "field": "location", "value": ["EU"]})
    client = CompiledRule(
        **{**_baseline("work_location", "hard_blocker", {"operator": "in", "field": "location", "value": ["EU", "UK"]}).__dict__,
           "id": "client-loc", "scope_type": "client"}
    )
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("work_location", "hard_blocker", {"operator": "in", "field": "location", "value": ["UK"]})],
        parent_baseline_rules=[company, client],
        existing_project_rules=[],
    )
    assert report.overall_recommendation == "block_activation"


def test_ai_can_escalate_but_not_mute_a_finding(monkeypatch):
    monkeypatch.setattr(
        approp,
        "call_structured_llm",
        lambda **_: AppropriatenessReport(
            overall_recommendation="block_activation",
            findings=[
                AppropriatenessFinding(
                    severity="critical",
                    finding_type="baseline_conflict",
                    rule_key="background_check",
                    clause_ref="SOW-1",
                    message="Standard check is not acceptable for this regulated client.",
                    recommendation="Require tier 2.",
                )
            ],
            summary="Escalated.",
        ),
    )
    report = evaluate_policy_appropriateness(
        proposed_scope_type="project",
        proposed_rules=[_proposed("background_check", "hard_blocker", STANDARD)],
        parent_baseline_rules=[_baseline("background_check", "hard_blocker", TIER2)],
        existing_project_rules=[],
    )
    assert report.overall_recommendation == "block_activation"
    assert any(f.source == "ai" and f.severity == "critical" for f in report.findings)
