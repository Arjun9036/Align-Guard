"""Policy Appropriateness Agent: audits proposed rules for conflicts, legal risks, ambiguity, and feasibility."""

import json

from agents.llm_client import call_structured_llm
from core.policy_compiler import CompiledRule, SEVERITY_RANK
from schemas.agent_outputs import AppropriatenessFinding, AppropriatenessReport, ExtractedRuleDTO

APPROPRIATENESS_SYSTEM_PROMPT = """You are the AlignGuard Policy Appropriateness Agent.
Audit proposed PolicyVersion rules BEFORE activation against Company Baseline, Client MSA, and existing Project rules.
Check: (1) baseline_conflict & legal_hr_risk, (2) contradiction with existing rules, (3) ambiguity, (4) feasibility_risk.
Classify findings as critical, warning, or info and recommend approve, approve_with_caution, require_revision, or block_activation."""


PROHIBITED_TERMS = (
    "age under",
    "age over",
    "unpaid",
    "marital status",
    "religion",
    "gender",
    "waive overtime",
    "personal medical",
    "24/7 unpaid",
)


def evaluate_policy_appropriateness(
    *,
    proposed_scope_type: str,
    proposed_rules: list[ExtractedRuleDTO],
    parent_baseline_rules: list[CompiledRule],
    existing_project_rules: list[CompiledRule],
) -> AppropriatenessReport:
    """
    Audit proposed PolicyVersion rules before activation:
    1. Baseline & Legal/HR conflicts
    2. Contradictions with existing active rules
    3. Ambiguity / lack of deterministic verifiability
    4. Operational / timeline feasibility risks
    """
    llm_report = call_structured_llm(
        system_prompt=APPROPRIATENESS_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "proposed_scope_type": proposed_scope_type,
                "proposed_rules": [r.model_dump() for r in proposed_rules],
                "parent_baseline_rules": [
                    {"rule_key": r.rule_key, "clause_ref": r.clause_ref, "severity": r.severity, "title": r.title}
                    for r in parent_baseline_rules
                ],
                "existing_project_rules": [
                    {"rule_key": r.rule_key, "clause_ref": r.clause_ref, "severity": r.severity, "condition_json": r.condition_json}
                    for r in existing_project_rules
                ],
            },
            indent=2,
        ),
        schema_cls=AppropriatenessReport,
    )
    if llm_report is not None:
        return llm_report

    findings: list[AppropriatenessFinding] = []
    baseline_map = {r.rule_key: r for r in parent_baseline_rules}
    existing_map = {r.rule_key: r for r in existing_project_rules}

    for rule in proposed_rules:
        combined_text = f"{rule.title} {rule.description} {rule.source_excerpt}".lower()

        # 1. Legal / HR red flags
        for term in PROHIBITED_TERMS:
            if term in combined_text:
                findings.append(
                    AppropriatenessFinding(
                        severity="critical",
                        finding_type="legal_hr_risk",
                        rule_key=rule.rule_key,
                        clause_ref=rule.clause_ref,
                        message=f"Potential legal/HR policy violation detected ('{term}').",
                        recommendation="Remove discriminatory or unlawful requirement before client acceptance.",
                    )
                )

        # 2. Cross-layer baseline weakening check
        if proposed_scope_type in ("client", "project") and rule.rule_key in baseline_map:
            base = baseline_map[rule.rule_key]
            if SEVERITY_RANK.get(rule.severity, 0) < SEVERITY_RANK.get(base.severity, 0):
                findings.append(
                    AppropriatenessFinding(
                        severity="critical",
                        finding_type="baseline_conflict",
                        rule_key=rule.rule_key,
                        clause_ref=rule.clause_ref,
                        conflicting_rule_ref=base.clause_ref,
                        message=(
                            f"Rule weakens mandatory {base.scope_type} rule '{base.title}' "
                            f"({base.severity} -> {rule.severity})."
                        ),
                        recommendation=f"Keep severity at '{base.severity}' or obtain formal Legal waiver.",
                    )
                )

        # 3. Direct contradiction with existing active rules (e.g., mutually exclusive locations)
        if rule.rule_key in existing_map:
            prev = existing_map[rule.rule_key]
            if prev.condition_json != rule.condition_json and rule.rule_key == "work_location":
                prev_vals = set(prev.condition_json.get("value") or [])
                new_vals = set(rule.condition_json.get("value") or [])
                if prev_vals and new_vals and not prev_vals.intersection(new_vals):
                    findings.append(
                        AppropriatenessFinding(
                            severity="warning",
                            finding_type="contradiction",
                            rule_key=rule.rule_key,
                            clause_ref=rule.clause_ref,
                            conflicting_rule_ref=prev.clause_ref,
                            message=f"Location mandate {sorted(new_vals)} conflicts with active rule {sorted(prev_vals)}.",
                            recommendation="Clarify whether existing staff are grandfathered or transitioned.",
                        )
                    )

        # 4. Ambiguity check
        if rule.is_ambiguous:
            findings.append(
                AppropriatenessFinding(
                    severity="warning",
                    finding_type="ambiguity",
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    message=f"Clause '{rule.title}' is subjective and cannot be verified objectively.",
                    recommendation="Replace vague phrasing with a measurable threshold or verified credential.",
                )
            )

        # 5. Operational / timeline feasibility
        if rule.category in ("background_check", "certification") and rule.severity == "provisional" and rule.grace_period_days < 5:
            findings.append(
                AppropriatenessFinding(
                    severity="warning",
                    finding_type="feasibility_risk",
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    message=f"Grace period of {rule.grace_period_days} day(s) is likely unrealistic for {rule.category}.",
                    recommendation="Increase grace_period_days to at least 14–30 days to avoid artificial SLA breaches.",
                )
            )

    critical_count = sum(1 for f in findings if f.severity == "critical")
    warning_count = sum(1 for f in findings if f.severity == "warning")

    if critical_count > 0:
        rec = "block_activation"
        summary = f"Blocked: {critical_count} critical issue(s) and {warning_count} warning(s) require resolution."
    elif warning_count > 0:
        rec = "require_revision"
        summary = f"Review recommended: {warning_count} warning(s) detected (contradiction, ambiguity, or timeline)."
    else:
        rec = "approve"
        summary = "All proposed rules align with Company Baseline, Client MSA, and operational feasibility checks."

    return AppropriatenessReport(overall_recommendation=rec, findings=findings, summary=summary)
