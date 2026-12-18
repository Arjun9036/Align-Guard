"""Unit tests for 3-layer PolicyCompiler and PolicyVersion diffing."""

from core.policy_compiler import CompiledRule, compile_effective_policy_stack, compute_policy_diff


def _rule(scope: str, key: str, severity: str, grace: int) -> CompiledRule:
    return CompiledRule(
        id=f"{scope}-{key}",
        policy_version_id=f"ver-{scope}",
        scope_type=scope,
        scope_id=scope,
        rule_key=key,
        clause_ref=f"{scope.upper()}-1",
        title=f"{key} ({scope})",
        description="",
        category="security",
        severity=severity,
        condition_json={"operator": "has_verified_evidence", "evidence_type": key},
        evidence_type=key,
        validity_days=365,
        grace_period_days=grace,
        grandfathering_mode="none",
        is_ambiguous=False,
    )


def test_stricter_wins_across_layers():
    company_rule = _rule("company", "background_check", "hard_blocker", 0)
    # Project tries to weaken company hard_blocker to advisory -> company wins
    project_weaker = _rule("project", "background_check", "advisory", 30)
    # Project adds stricter training grace period (7d vs company 14d) -> project wins
    company_training = _rule("company", "soc2", "provisional", 14)
    project_stricter = _rule("project", "soc2", "provisional", 7)

    compiled = compile_effective_policy_stack([project_weaker, company_rule, company_training, project_stricter])
    by_key = {r.rule_key: r for r in compiled}

    assert by_key["background_check"].scope_type == "company"
    assert by_key["background_check"].severity == "hard_blocker"
    assert by_key["soc2"].scope_type == "project"
    assert by_key["soc2"].grace_period_days == 7


def test_compute_policy_diff():
    old_rules = [
        {"rule_key": "nda", "title": "NDA", "severity": "provisional", "grace_period_days": 14, "condition_json": {}},
        {"rule_key": "old_tool", "title": "Old Tool", "severity": "advisory", "grace_period_days": 30, "condition_json": {}},
    ]
    new_rules = [
        {"rule_key": "nda", "title": "NDA", "severity": "hard_blocker", "grace_period_days": 0, "condition_json": {}},
        {"rule_key": "aws_cert", "title": "AWS SAA", "severity": "provisional", "grace_period_days": 30, "condition_json": {}},
    ]
    diff = compute_policy_diff(old_rules, new_rules)
    assert len(diff["added"]) == 1
    assert diff["added"][0]["rule_key"] == "aws_cert"
    assert len(diff["removed"]) == 1
    assert diff["removed"][0]["rule_key"] == "old_tool"
    assert len(diff["tightened"]) == 1
    assert diff["tightened"][0]["rule_key"] == "nda"
