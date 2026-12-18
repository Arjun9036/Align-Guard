"""Policy Appropriateness Agent: audits proposed rules for conflicts, legal risks, ambiguity, and feasibility.

Safety design: the deterministic checks ALWAYS run. When an LLM is configured its findings are
ADDED on top (tagged source="ai"); the LLM can never remove a deterministic finding or downgrade
the recommendation. This keeps baseline protection intact whether or not AI is enabled.
"""

import json

from agents.llm_client import call_structured_llm
from core.policy_compiler import CompiledRule, SEVERITY_RANK
from schemas.agent_outputs import AppropriatenessFinding, AppropriatenessReport, ExtractedRuleDTO

APPROPRIATENESS_SYSTEM_PROMPT = """You are the AlignGuard Policy Appropriateness Agent.
Audit proposed PolicyVersion rules BEFORE activation against Company Baseline, Client MSA, and existing Project rules.
Check: (1) baseline_conflict & legal_hr_risk, (2) contradiction with existing rules, (3) ambiguity, (4) feasibility_risk.
Classify findings as critical, warning, or info and recommend approve, approve_with_caution, require_revision, or block_activation.
Cite the exact rule_key and clause_ref for every finding. Do not approve or reject autonomously; a human signs off."""


PROHIBITED_TERMS = (
    "age under",
    "age over",
    "unpaid",
    "marital status",
    "religion",
    "gender",
    "pregnan",
    "waive overtime",
    "personal medical",
    "24/7 unpaid",
)

SEVERITY_ORDER = {"critical": 3, "warning": 2, "info": 1}


def _allowed_values(condition: dict, field: str | None) -> list[set] | None:
    """All 'in' value-sets for `field` inside a (possibly ANDed) condition, or None if there are none."""
    parts = condition.get("conditions", []) if condition.get("operator") == "all" else [condition]
    sets = [
        set(p.get("value") or [])
        for p in parts
        if p.get("operator") == "in" and p.get("field") == field and isinstance(p.get("value"), list)
    ]
    return sets or None


def _deterministic_findings(
    *,
    proposed_scope_type: str,
    proposed_rules: list[ExtractedRuleDTO],
    parent_baseline_rules: list[CompiledRule],
    existing_project_rules: list[CompiledRule],
) -> list[AppropriatenessFinding]:
    findings: list[AppropriatenessFinding] = []
    # Every parent layer counts (company AND client MSA), because the compiler enforces all of them
    parents_by_key: dict[str, list[CompiledRule]] = {}
    for parent in parent_baseline_rules:
        parents_by_key.setdefault(parent.rule_key, []).append(parent)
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

        # 2. Cross-layer baseline checks (severity, predicate, and grace period)
        parents = parents_by_key.get(rule.rule_key, []) if proposed_scope_type in ("client", "project") else []
        if parents:
            base = max(parents, key=lambda p: SEVERITY_RANK.get(p.severity, 0))
            strictest_grace = min(p.grace_period_days for p in parents)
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

            differing = [p for p in parents if (p.condition_json or {}) != (rule.condition_json or {})]
            if differing:
                field = rule.condition_json.get("field")
                new_sets = _allowed_values(rule.condition_json, field)
                parent_sets = [vs for p in parents for vs in (_allowed_values(p.condition_json or {}, field) or [])]
                combined = set.intersection(*(new_sets + parent_sets)) if new_sets and parent_sets else None
                base = differing[0]
                if combined is not None and not combined:
                    findings.append(
                        AppropriatenessFinding(
                            severity="critical",
                            finding_type="baseline_conflict",
                            rule_key=rule.rule_key,
                            clause_ref=rule.clause_ref,
                            conflicting_rule_ref=base.clause_ref,
                            message=(
                                f"Allowed values {sorted(set().union(*new_sets))} cannot be met together with the parent "
                                f"{', '.join(p.scope_type for p in parents)} rule(s); nobody could satisfy all layers."
                            ),
                            recommendation="Align the requirement with the parent policy or obtain a formal Legal exception.",
                        )
                    )
                else:
                    findings.append(
                        AppropriatenessFinding(
                            severity="warning",
                            finding_type="baseline_conflict",
                            rule_key=rule.rule_key,
                            clause_ref=rule.clause_ref,
                            conflicting_rule_ref=base.clause_ref,
                            message=(
                                f"Requirement differs from {base.scope_type} rule '{base.title}'. "
                                "Both requirements will be enforced together (the parent rule cannot be replaced)."
                            ),
                            recommendation="Confirm the combined requirement is intended, or reuse the parent requirement.",
                        )
                    )

            if rule.grace_period_days > strictest_grace:
                findings.append(
                    AppropriatenessFinding(
                        severity="info",
                        finding_type="baseline_conflict",
                        rule_key=rule.rule_key,
                        clause_ref=rule.clause_ref,
                        conflicting_rule_ref=base.clause_ref,
                        message=(
                            f"Grace period {rule.grace_period_days}d is longer than the parent rule's "
                            f"{strictest_grace}d; the shorter parent grace period still applies."
                        ),
                        recommendation=f"Set grace_period_days to {strictest_grace} or less to avoid confusion.",
                    )
                )

        # 3. Direct contradiction with existing active rules (e.g., mutually exclusive locations)
        if rule.rule_key in existing_map:
            prev = existing_map[rule.rule_key]
            if prev.condition_json != rule.condition_json and rule.condition_json.get("operator") == "in":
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
                            message=f"Mandate {sorted(new_vals)} conflicts with active rule {sorted(prev_vals)}.",
                            recommendation="Clarify whether existing staff are grandfathered or transitioned.",
                        )
                    )

        # 4. Ambiguity / unverifiable checks (includes unknown evidence types flagged by extraction)
        if rule.is_ambiguous:
            findings.append(
                AppropriatenessFinding(
                    severity="warning",
                    finding_type="ambiguity",
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    message=f"Clause '{rule.title}' cannot be verified objectively as written.",
                    recommendation="Replace vague phrasing with a measurable threshold or a known verified credential.",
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

    return findings


def _merge_findings(
    rule_findings: list[AppropriatenessFinding], ai_findings: list[AppropriatenessFinding], valid_keys: set[str]
) -> list[AppropriatenessFinding]:
    merged = list(rule_findings)
    worst: dict[tuple[str, str], int] = {}
    for f in rule_findings:
        k = (f.finding_type, f.rule_key)
        worst[k] = max(worst.get(k, 0), SEVERITY_ORDER.get(f.severity, 0))
    for f in ai_findings:
        # Drop AI findings that cite rules that do not exist (hallucinated citations)
        if f.rule_key not in valid_keys:
            continue
        k = (f.finding_type, f.rule_key)
        # Keep the AI finding unless an equal-or-more-severe one already covers it (AI may escalate, never mute)
        if worst.get(k, 0) >= SEVERITY_ORDER.get(f.severity, 0):
            continue
        worst[k] = SEVERITY_ORDER.get(f.severity, 0)
        merged.append(f.model_copy(update={"source": "ai"}))
    return merged


def _recommendation(findings: list[AppropriatenessFinding]) -> tuple[str, str]:
    critical_count = sum(1 for f in findings if f.severity == "critical")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    info_count = sum(1 for f in findings if f.severity == "info")

    if critical_count > 0:
        return "block_activation", f"Blocked: {critical_count} critical issue(s) and {warning_count} warning(s) require resolution."
    if warning_count > 0:
        return (
            "require_revision",
            f"Review recommended: {warning_count} warning(s) detected (baseline, contradiction, ambiguity, or timeline).",
        )
    if info_count > 0:
        return "approve_with_caution", f"No blocking issues; {info_count} informational note(s) for the reviewer."
    return "approve", "All proposed rules align with Company Baseline, Client MSA, and operational feasibility checks."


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
    rule_findings = _deterministic_findings(
        proposed_scope_type=proposed_scope_type,
        proposed_rules=proposed_rules,
        parent_baseline_rules=parent_baseline_rules,
        existing_project_rules=existing_project_rules,
    )

    llm_report = call_structured_llm(
        system_prompt=APPROPRIATENESS_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "proposed_scope_type": proposed_scope_type,
                "proposed_rules": [r.model_dump() for r in proposed_rules],
                "parent_baseline_rules": [
                    {
                        "rule_key": r.rule_key,
                        "clause_ref": r.clause_ref,
                        "severity": r.severity,
                        "title": r.title,
                        "condition_json": r.condition_json,
                        "grace_period_days": r.grace_period_days,
                    }
                    for r in parent_baseline_rules
                ],
                "existing_project_rules": [
                    {"rule_key": r.rule_key, "clause_ref": r.clause_ref, "severity": r.severity, "condition_json": r.condition_json}
                    for r in existing_project_rules
                ],
                "deterministic_findings_already_reported": [f.model_dump() for f in rule_findings],
            },
            indent=2,
        ),
        schema_cls=AppropriatenessReport,
    )

    findings = rule_findings
    if llm_report is not None:
        findings = _merge_findings(rule_findings, llm_report.findings, {r.rule_key for r in proposed_rules})

    findings.sort(key=lambda f: SEVERITY_ORDER.get(f.severity, 0), reverse=True)
    rec, summary = _recommendation(findings)
    if llm_report is not None and llm_report.summary:
        summary = f"{summary} AI reviewer: {llm_report.summary}"
    return AppropriatenessReport(overall_recommendation=rec, findings=findings, summary=summary)
