"""3-Layer Policy Compiler (Company Baseline -> Client MSA -> Project SOW) and Version Diffing."""

from dataclasses import dataclass
from typing import Any

SEVERITY_RANK = {"advisory": 1, "provisional": 2, "hard_blocker": 3}
SCOPE_ORDER = {"company": 1, "client": 2, "project": 3}


@dataclass(frozen=True)
class CompiledRule:
    id: str
    policy_version_id: str
    scope_type: str
    scope_id: str
    rule_key: str
    clause_ref: str
    title: str
    description: str
    category: str
    severity: str
    condition_json: dict[str, Any]
    evidence_type: str | None
    validity_days: int | None
    grace_period_days: int
    grandfathering_mode: str
    is_ambiguous: bool


def _is_stricter(candidate: CompiledRule, existing: CompiledRule) -> bool:
    """Return True if candidate rule is stricter than existing rule."""
    cand_sev = SEVERITY_RANK.get(candidate.severity, 0)
    exist_sev = SEVERITY_RANK.get(existing.severity, 0)
    if cand_sev != exist_sev:
        return cand_sev > exist_sev

    # Shorter grace period is stricter
    if candidate.grace_period_days != existing.grace_period_days:
        return candidate.grace_period_days < existing.grace_period_days

    # Higher scope (project > client > company) breaks ties
    return SCOPE_ORDER.get(candidate.scope_type, 0) >= SCOPE_ORDER.get(existing.scope_type, 0)


def compile_effective_policy_stack(layered_rules: list[CompiledRule]) -> list[CompiledRule]:
    """
    Merge rules across Company Baseline -> Client MSA -> Project SOW.
    For matching rule_key, stricter-wins precedence applies so a project cannot
    silently weaken a Company Baseline or Client MSA requirement.
    """
    ordered = sorted(layered_rules, key=lambda r: SCOPE_ORDER.get(r.scope_type, 0))
    merged: dict[str, CompiledRule] = {}

    for rule in ordered:
        existing = merged.get(rule.rule_key)
        if existing is None or _is_stricter(rule, existing):
            merged[rule.rule_key] = rule

    return list(merged.values())


def compute_policy_diff(old_rules: list[dict[str, Any]], new_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute structured diff between two rule sets (added, removed, modified, tightened)."""
    old_map = {r["rule_key"]: r for r in old_rules}
    new_map = {r["rule_key"]: r for r in new_rules}

    added = [r for k, r in new_map.items() if k not in old_map]
    removed = [r for k, r in old_map.items() if k not in new_map]
    modified: list[dict[str, Any]] = []
    tightened: list[dict[str, Any]] = []

    for key, new_r in new_map.items():
        if key not in old_map:
            continue
        old_r = old_map[key]
        changed_fields = {}
        for field in ("severity", "condition_json", "grace_period_days", "evidence_type", "validity_days", "grandfathering_mode"):
            if old_r.get(field) != new_r.get(field):
                changed_fields[field] = {"from": old_r.get(field), "to": new_r.get(field)}

        if changed_fields:
            entry = {"rule_key": key, "title": new_r.get("title"), "changes": changed_fields}
            modified.append(entry)

            old_sev = SEVERITY_RANK.get(old_r.get("severity", "provisional"), 2)
            new_sev = SEVERITY_RANK.get(new_r.get("severity", "provisional"), 2)
            old_grace = old_r.get("grace_period_days", 14)
            new_grace = new_r.get("grace_period_days", 14)
            if new_sev > old_sev or new_grace < old_grace or "condition_json" in changed_fields:
                tightened.append(entry)

    return {
        "added": [{"rule_key": r["rule_key"], "title": r["title"], "severity": r["severity"]} for r in added],
        "removed": [{"rule_key": r["rule_key"], "title": r["title"]} for r in removed],
        "modified": modified,
        "tightened": tightened,
        "summary": f"{len(added)} added, {len(modified)} modified ({len(tightened)} tightened), {len(removed)} removed",
    }
