"""Deterministic Compliance Rule Engine with citations, expiration checks, waivers, and grandfathering."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from core.policy_compiler import CompiledRule
from core.vocabulary import evidence_types_satisfying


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


def _failing_evidence_type(
    condition: dict[str, Any],
    attributes: dict[str, Any],
    verified_evidence: dict[str, dict[str, Any]],
    now: datetime,
) -> str | None:
    """Evidence type of the first failing has_verified_evidence predicate (for accurate remediation hints)."""
    op = condition.get("operator")
    if op == "all":
        for sub in condition.get("conditions", []):
            ok, _ = _evaluate_condition(sub, attributes, verified_evidence, now)
            if not ok:
                return _failing_evidence_type(sub, attributes, verified_evidence, now)
        return None
    if op == "has_verified_evidence":
        return condition.get("evidence_type")
    return None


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
        ev_type = condition.get("evidence_type") or ""
        # Stronger evidence also counts (e.g. a Tier 2 background check satisfies a standard one)
        candidates = [
            (t, verified_evidence[t]) for t in sorted(evidence_types_satisfying(ev_type)) if t in verified_evidence
        ]
        if not candidates:
            return False, f"Missing verified evidence '{ev_type}'"
        failure = ""
        for held_type, ev in candidates:
            if ev.get("verification_status") != "verified":
                failure = failure or f"Evidence '{held_type}' status is '{ev.get('verification_status')}' (must be verified)"
                continue
            exp = _utc(ev.get("expires_at"))
            if exp is not None and exp <= now:
                failure = failure or f"Evidence '{held_type}' expired on {exp.date().isoformat()}"
                continue
            if held_type == ev_type:
                return True, f"Verified evidence '{ev_type}' is active"
            return True, f"Verified evidence '{held_type}' (satisfies '{ev_type}') is active"
        return False, failure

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

    # Index the best record per evidence type: verified & unexpired first, then the latest expiry.
    # (Without this, an old expired record could hide a newly uploaded renewal.)
    def _rank(ev: dict[str, Any]) -> tuple[int, int, float]:
        exp = _utc(ev.get("expires_at"))
        verified = ev.get("verification_status") == "verified"
        active = exp is None or exp > eval_time
        return (int(verified and active), int(verified), exp.timestamp() if exp else float("inf"))

    evidence_map: dict[str, dict[str, Any]] = {}
    for ev in evidence_records:
        ev_type = ev["evidence_type"]
        current = evidence_map.get(ev_type)
        if current is None or _rank(ev) > _rank(current):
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

        # 3. Check grandfathering for existing project staff when the rule was introduced after assignment.
        # Dates are keyed by rule id (when the rule itself was introduced or last changed), falling back
        # to the policy version date, so unchanged rules carried into a new version are not grandfathered.
        # A merged rule (several layers ANDed) is only "new" if EVERY part is new: use the earliest date,
        # so adding a stricter project rule can never grandfather staff out of an older baseline rule.
        part_dates = [_utc(rule_eff.get(rid)) for rid in (rule.id, *rule.merged_from_ids)]
        part_dates = [d for d in part_dates if d is not None]
        eff_dt = min(part_dates) if part_dates else _utc(rule_eff.get(rule.policy_version_id))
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
        needed_evidence = (
            _failing_evidence_type(rule.condition_json, person_attributes, evidence_map, eval_time) or rule.evidence_type
        )
        hint = (
            f"Submit verified '{needed_evidence}' within {rule.grace_period_days} days"
            if needed_evidence
            else f"Satisfy requirement: {rule.title}"
        )
        if (
            is_existing_staff
            and rule.grandfathering_mode == "waiver_required"
            and assigned_utc is not None
            and eff_dt is not None
            and assigned_utc < eff_dt
        ):
            hint = f"Existing staff may continue only with an approved waiver for [{rule.clause_ref}]. {hint}"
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
            evidence_type=needed_evidence,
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
