"""Unit tests for Deterministic Compliance Rule Engine."""

from datetime import datetime, timedelta, timezone

from core.policy_compiler import CompiledRule
from core.rule_engine import evaluate_person_against_rules


def _make_rule(
    *,
    key: str,
    severity: str = "hard_blocker",
    condition: dict | None = None,
    evidence_type: str | None = None,
    grace: int = 14,
    grandfather: str = "none",
) -> CompiledRule:
    return CompiledRule(
        id=f"r-{key}",
        policy_version_id="v2",
        scope_type="project",
        scope_id="p1",
        rule_key=key,
        clause_ref=f"SEC-{key}",
        title=f"Rule {key}",
        description="",
        category="security",
        severity=severity,
        condition_json=condition or {"operator": "has_verified_evidence", "evidence_type": evidence_type or key},
        evidence_type=evidence_type,
        validity_days=365,
        grace_period_days=grace,
        grandfathering_mode=grandfather,
        is_ambiguous=False,
    )


def test_compliant_provisional_and_blocked_verdicts():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rules = [
        _make_rule(key="nda", severity="hard_blocker", evidence_type="nda_signed", grace=0),
        _make_rule(key="soc2", severity="provisional", evidence_type="soc2_training", grace=14),
    ]

    # Missing both -> BLOCKED
    blocked = evaluate_person_against_rules(
        rules=rules, person_attributes={}, evidence_records=[], active_waivers=[], now=now
    )
    assert blocked.overall_status == "BLOCKED"
    assert len(blocked.gaps) == 2

    # Has NDA, missing provisional SOC2 -> PROVISIONAL
    provisional = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[{"evidence_type": "nda_signed", "verification_status": "verified", "expires_at": None}],
        active_waivers=[],
        now=now,
    )
    assert provisional.overall_status == "PROVISIONAL"
    assert len(provisional.gaps) == 1
    assert provisional.gaps[0].rule_key == "soc2"

    # Has both valid -> COMPLIANT
    compliant = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[
            {"evidence_type": "nda_signed", "verification_status": "verified", "expires_at": None},
            {"evidence_type": "soc2_training", "verification_status": "verified", "expires_at": now + timedelta(days=90)},
        ],
        active_waivers=[],
        now=now,
    )
    assert compliant.overall_status == "COMPLIANT"
    assert len(compliant.gaps) == 0


def test_expired_evidence_fails_and_waiver_passes():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rules = [_make_rule(key="soc2", severity="provisional", evidence_type="soc2_training")]

    expired_eval = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[
            {"evidence_type": "soc2_training", "verification_status": "verified", "expires_at": now - timedelta(days=1)}
        ],
        active_waivers=[],
        now=now,
    )
    assert expired_eval.overall_status == "PROVISIONAL"
    assert "expired" in expired_eval.gaps[0].reason.lower()

    waived_eval = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[],
        active_waivers=[{"rule_key": "soc2", "status": "approved", "waiver_type": "temporary_extension", "approved_by": "PM", "expires_at": now + timedelta(days=15)}],
        now=now,
    )
    assert waived_eval.overall_status == "COMPLIANT"
    assert waived_eval.rule_results[0].status == "WAIVED"


def test_grandfathering_exempts_existing_staff():
    now = datetime(2026, 6, 10, tzinfo=timezone.utc)
    rule = _make_rule(
        key="min_exp",
        severity="hard_blocker",
        condition={"operator": "gte", "field": "years_experience", "value": 5},
        grandfather="existing_staff_exempt",
    )

    verdict = evaluate_person_against_rules(
        rules=[rule],
        person_attributes={"years_experience": 3},
        evidence_records=[],
        active_waivers=[],
        is_existing_staff=True,
        assigned_at=now - timedelta(days=30),
        rule_effective_dates={"v2": now - timedelta(days=1)},
        now=now,
    )
    assert verdict.overall_status == "COMPLIANT"
    assert verdict.rule_results[0].status == "GRANDFATHERED"
