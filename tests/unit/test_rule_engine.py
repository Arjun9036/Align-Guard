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


def test_merged_location_requires_both_layers():
    from core.policy_compiler import compile_effective_policy_stack

    company = _make_rule(key="work_location", condition={"operator": "in", "field": "location", "value": ["US", "EU"]})
    project = CompiledRule(
        **{**company.__dict__, "id": "r-proj", "scope_type": "project", "condition_json": {"operator": "in", "field": "location", "value": ["EU"]}}
    )
    company = CompiledRule(**{**company.__dict__, "scope_type": "company"})
    rules = compile_effective_policy_stack([company, project])
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)

    us = evaluate_person_against_rules(rules=rules, person_attributes={"location": "US"}, evidence_records=[], active_waivers=[], now=now)
    eu = evaluate_person_against_rules(rules=rules, person_attributes={"location": "EU"}, evidence_records=[], active_waivers=[], now=now)
    assert us.overall_status == "BLOCKED"
    assert eu.overall_status == "COMPLIANT"


def test_stronger_evidence_satisfies_weaker_requirement():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rules = [_make_rule(key="bg", evidence_type="bg_check_standard", grace=0)]
    verdict = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[{"evidence_type": "bg_check_tier2", "verification_status": "verified", "expires_at": now + timedelta(days=30)}],
        active_waivers=[],
        now=now,
    )
    assert verdict.overall_status == "COMPLIANT"
    assert "satisfies" in verdict.rule_results[0].reason


def test_renewal_counts_even_if_old_expired_record_is_listed_first():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rules = [_make_rule(key="soc2", severity="provisional", evidence_type="soc2_training")]
    old = {"evidence_type": "soc2_training", "verification_status": "verified", "expires_at": now - timedelta(days=5)}
    new = {"evidence_type": "soc2_training", "verification_status": "verified", "expires_at": now + timedelta(days=360)}
    for records in ([old, new], [new, old]):
        verdict = evaluate_person_against_rules(rules=rules, person_attributes={}, evidence_records=records, active_waivers=[], now=now)
        assert verdict.overall_status == "COMPLIANT"


def test_pending_evidence_does_not_count():
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rules = [_make_rule(key="nda", evidence_type="nda_signed", grace=0)]
    verdict = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[{"evidence_type": "nda_signed", "verification_status": "pending", "expires_at": None}],
        active_waivers=[],
        now=now,
    )
    assert verdict.overall_status == "BLOCKED"
    assert "pending" in verdict.gaps[0].reason


def test_unchanged_rule_is_not_grandfathered_by_a_new_version():
    """Rule-level dates win over the version date: an old rule carried into v2 keeps its v1 date."""
    now = datetime(2026, 6, 10, tzinfo=timezone.utc)
    rule = _make_rule(
        key="min_exp",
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
        # v2 activated yesterday, but this rule has existed since before the assignment
        rule_effective_dates={"v2": now - timedelta(days=1), rule.id: now - timedelta(days=90)},
        now=now,
    )
    assert verdict.overall_status == "BLOCKED"
    assert verdict.rule_results[0].status == "FAIL"


def test_waiver_required_mode_tells_staff_to_request_a_waiver():
    now = datetime(2026, 6, 10, tzinfo=timezone.utc)
    rule = _make_rule(key="aws", severity="provisional", evidence_type="aws_saa_cert", grandfather="waiver_required")
    verdict = evaluate_person_against_rules(
        rules=[rule],
        person_attributes={},
        evidence_records=[],
        active_waivers=[],
        is_existing_staff=True,
        assigned_at=now - timedelta(days=30),
        rule_effective_dates={"v2": now - timedelta(days=1)},
        now=now,
    )
    assert verdict.overall_status == "PROVISIONAL"
    assert "waiver" in verdict.gaps[0].remediation_hint.lower()


def test_stricter_project_rule_does_not_grandfather_away_an_old_baseline_rule():
    from core.policy_compiler import compile_effective_policy_stack

    company = CompiledRule(
        **{**_make_rule(key="background_check", evidence_type="bg_check_standard", grace=0, grandfather="existing_staff_exempt").__dict__,
           "id": "company-bg", "scope_type": "company", "policy_version_id": "v-company"}
    )
    project = CompiledRule(
        **{**_make_rule(key="background_check", evidence_type="bg_check_tier2", grace=0, grandfather="existing_staff_exempt").__dict__,
           "id": "project-bg", "scope_type": "project", "policy_version_id": "v-project"}
    )
    rules = compile_effective_policy_stack([company, project])
    verdict = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[],
        active_waivers=[],
        is_existing_staff=True,
        assigned_at=datetime(2025, 6, 1, tzinfo=timezone.utc),
        rule_effective_dates={
            "company-bg": datetime(2024, 1, 1, tzinfo=timezone.utc),
            "project-bg": datetime(2026, 12, 1, tzinfo=timezone.utc),
        },
        now=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )
    assert verdict.overall_status == "BLOCKED"


def test_hint_names_the_evidence_that_is_actually_missing():
    from core.policy_compiler import compile_effective_policy_stack

    company = CompiledRule(
        **{**_make_rule(key="background_check", evidence_type="bg_check_standard", grace=0).__dict__, "scope_type": "company"}
    )
    project = CompiledRule(
        **{**_make_rule(key="background_check", severity="provisional", evidence_type="bg_check_tier2", grace=0).__dict__,
           "id": "p", "scope_type": "project"}
    )
    rules = compile_effective_policy_stack([company, project])
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    verdict = evaluate_person_against_rules(
        rules=rules,
        person_attributes={},
        evidence_records=[{"evidence_type": "bg_check_standard", "verification_status": "verified", "expires_at": None}],
        active_waivers=[],
        now=now,
    )
    assert verdict.gaps[0].evidence_type == "bg_check_tier2"
    assert "bg_check_tier2" in verdict.gaps[0].remediation_hint
