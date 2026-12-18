"""Deterministic Compliance Rule Engine with citations, expiration checks, waivers, and grandfathering."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from core.policy_compiler import CompiledRule


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@dataclass
class RuleEvaluationResult:
    rule_id: str
    rule_key: str
    clause_ref: str
    title: str
    severity: str
    status: str  # PASS | FAIL | WAIVED | GRANDFATHERED
    reason: str
    remediation_hint: str | None = None
    grace_period_days: int = 0
    evidence_type: str | None = None


@dataclass
class EvaluationVerdict:
    overall_status: str  # COMPLIANT | PROVISIONAL | BLOCKED
    rule_results: list[RuleEvaluationResult]
    gaps: list[RuleEvaluationResult]


def _evaluate_condition(
    condition: dict[str, Any],
    attributes: dict[str, Any],
    verified_evidence: dict[str, dict[str, Any]],
    now: datetime,
) -> tuple[bool, str]:
    """Deterministically evaluate a rule condition predicate."""
    op = condition.get("operator", "eq")

    if op == "all":
        for sub in condition.get("conditions", []):
            ok, msg = _evaluate_condition(sub, attributes, verified_evidence, now)
            if not ok:
                return False, msg
        return True, "All sub-conditions satisfied"

    if op == "has_verified_evidence":
        ev_type = condition.get("evidence_type")
        ev = verified_evidence.get(ev_type or "")
        if not ev:
            return False, f"Missing verified evidence '{ev_type}'"
        if ev.get("verification_status") != "verified":
            return False, f"Evidence '{ev_type}' status is '{ev.get('verification_status')}' (must be verified)"
        exp = _utc(ev.get("expires_at"))
        if exp is not None and exp <= now:
            return False, f"Evidence '{ev_type}' expired on {exp.date().isoformat()}"
        return True, f"Verified evidence '{ev_type}' is active"

    field = condition.get("field", "")
    expected = condition.get("value")
    actual = attributes.get(field)

    if op == "eq":
        if actual == expected:
            return True, f"{field} == {expected}"
        return False, f"Expected {field} == '{expected}', found '{actual}'"

    if op == "neq":
        if actual != expected:
            return True, f"{field} != {expected}"
        return False, f"{field} must not be '{expected}'"

    if op == "in":
        allowed = expected if isinstance(expected, list) else [expected]
        if actual in allowed:
            return True, f"{field} ('{actual}') is in allowed values {allowed}"
        return False, f"Expected {field} in {allowed}, found '{actual}'"

    if op == "gte":
        try:
            if actual is not None and float(actual) >= float(expected):
                return True, f"{field} ({actual}) >= {expected}"
        except (TypeError, ValueError):
            pass
        return False, f"Expected {field} >= {expected}, found '{actual}'"

    return False, f"Unsupported condition operator '{op}'"


def evaluate_person_against_rules(
    *,
    rules: list[CompiledRule],
    person_attributes: dict[str, Any],
    evidence_records: list[dict[str, Any]],
    active_waivers: list[dict[str, Any]],
    is_existing_staff: bool = False,
    assigned_at: datetime | None = None,
    rule_effective_dates: dict[str, datetime | None] | None = None,
    now: datetime | None = None,
) -> EvaluationVerdict:
    """
    Evaluate a person (applicant or assigned employee) deterministically against compiled rules.
    """
    eval_time = _utc(now) or datetime.now(timezone.utc)
    assigned_utc = _utc(assigned_at)
    rule_eff = rule_effective_dates or {}

    # Index latest verified (or pending/expired for clear messaging) evidence by type
    evidence_map: dict[str, dict[str, Any]] = {}
    for ev in evidence_records:
        ev_type = ev["evidence_type"]
        current = evidence_map.get(ev_type)
        if current is None or (ev.get("verification_status") == "verified" and current.get("verification_status") != "verified"):
            evidence_map[ev_type] = ev

    waiver_map: dict[str, dict[str, Any]] = {}
    for w in active_waivers:
        if w.get("status") == "approved":
            exp = _utc(w.get("expires_at"))
            if exp is None or exp > eval_time:
                waiver_map[w["rule_key"]] = w

    results: list[RuleEvaluationResult] = []
    gaps: list[RuleEvaluationResult] = []
    has_hard_failure = False
    has_provisional_failure = False

    for rule in rules:
        # 1. Check active waiver
        waiver = waiver_map.get(rule.rule_key)
        if waiver:
            results.append(
                RuleEvaluationResult(
                    rule_id=rule.id,
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    title=rule.title,
                    severity=rule.severity,
                    status="WAIVED",
                    reason=f"Approved {waiver.get('waiver_type', 'waiver')} by {waiver.get('approved_by')}",
                    grace_period_days=rule.grace_period_days,
                    evidence_type=rule.evidence_type,
                )
            )
            continue

        # 2. Evaluate deterministic predicate
        passed, detail = _evaluate_condition(rule.condition_json, person_attributes, evidence_map, eval_time)
        if passed:
            results.append(
                RuleEvaluationResult(
                    rule_id=rule.id,
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    title=rule.title,
                    severity=rule.severity,
                    status="PASS",
                    reason=detail,
                    grace_period_days=rule.grace_period_days,
                    evidence_type=rule.evidence_type,
                )
            )
            continue

        # 3. Check grandfathering for existing project staff when policy changed after assignment
        eff_dt = _utc(rule_eff.get(rule.policy_version_id))
        if (
            is_existing_staff
            and rule.grandfathering_mode == "existing_staff_exempt"
            and assigned_utc is not None
            and eff_dt is not None
            and assigned_utc < eff_dt
        ):
            results.append(
                RuleEvaluationResult(
                    rule_id=rule.id,
                    rule_key=rule.rule_key,
                    clause_ref=rule.clause_ref,
                    title=rule.title,
                    severity=rule.severity,
                    status="GRANDFATHERED",
                    reason=f"Exempt under grandfathering policy (assigned prior to {eff_dt.date().isoformat()})",
                    grace_period_days=rule.grace_period_days,
                    evidence_type=rule.evidence_type,
                )
            )
            continue

        # 4. Record compliance gap
        hint = (
            f"Submit verified '{rule.evidence_type}' within {rule.grace_period_days} days"
            if rule.evidence_type
            else f"Satisfy requirement: {rule.title}"
        )
        res = RuleEvaluationResult(
            rule_id=rule.id,
            rule_key=rule.rule_key,
            clause_ref=rule.clause_ref,
            title=rule.title,
            severity=rule.severity,
            status="FAIL",
            reason=detail,
            remediation_hint=hint,
            grace_period_days=rule.grace_period_days,
            evidence_type=rule.evidence_type,
        )
        results.append(res)
        if rule.severity in ("hard_blocker", "provisional"):
            gaps.append(res)

        if rule.severity == "hard_blocker":
            has_hard_failure = True
        elif rule.severity == "provisional":
            has_provisional_failure = True

    if has_hard_failure:
        overall = "BLOCKED"
    elif has_provisional_failure:
        overall = "PROVISIONAL"
    else:
        overall = "COMPLIANT"

    return EvaluationVerdict(overall_status=overall, rule_results=results, gaps=gaps)
