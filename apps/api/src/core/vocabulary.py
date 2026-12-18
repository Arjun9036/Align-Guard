"""Canonical evidence vocabulary shared by the AI agents, the rule engine, and the Evidence Vault.

LLM extraction is only useful if the evidence types it emits match the evidence types people
actually upload. This module is the single source of truth for those names, plus synonyms and
"satisfies" relationships (an enhanced background check also satisfies a standard one).
"""

from typing import Any

# Canonical evidence type -> human label
KNOWN_EVIDENCE_TYPES: dict[str, str] = {
    "nda_signed": "Signed Client NDA",
    "bg_check_standard": "Standard Background Check",
    "bg_check_tier2": "Enhanced (Tier 2) Background Check",
    "soc2_training": "SOC2 Security Training",
    "iso27001_training": "ISO 27001 Security Training",
    "hipaa_training": "HIPAA Training",
    "aws_saa_cert": "AWS Solutions Architect Associate Certification",
    "azure_cert": "Microsoft Azure Certification",
    "gcp_cert": "Google Cloud Certification",
    "cloud_cert": "Cloud Certification (any vendor)",
    "mdm_enrolled": "MDM-Enrolled Encrypted Device",
    "work_authorization": "Work Authorization / Visa",
}

# Common names an LLM (or a human) might use for the canonical types
EVIDENCE_SYNONYMS: dict[str, str] = {
    "nda": "nda_signed",
    "signed_nda": "nda_signed",
    "client_nda": "nda_signed",
    "non_disclosure_agreement": "nda_signed",
    "background_check": "bg_check_standard",
    "bg_check": "bg_check_standard",
    "standard_background_check": "bg_check_standard",
    "enhanced_background_check": "bg_check_tier2",
    "tier2_background_check": "bg_check_tier2",
    "bg_check_enhanced": "bg_check_tier2",
    "soc2": "soc2_training",
    "soc2_security_training": "soc2_training",
    "security_training": "soc2_training",
    "security_awareness_training": "soc2_training",
    "iso27001": "iso27001_training",
    "iso_27001_training": "iso27001_training",
    "hipaa": "hipaa_training",
    "aws_saa": "aws_saa_cert",
    "aws_certification": "aws_saa_cert",
    "aws_cert": "aws_saa_cert",
    "aws_solutions_architect_associate": "aws_saa_cert",
    "aws_solutions_architect": "aws_saa_cert",
    "azure_certification": "azure_cert",
    "gcp_certification": "gcp_cert",
    "cloud_certification": "cloud_cert",
    "mdm": "mdm_enrolled",
    "mdm_device": "mdm_enrolled",
    "mdm_enrollment": "mdm_enrolled",
    "encrypted_laptop": "mdm_enrolled",
    "managed_device": "mdm_enrolled",
    "visa": "work_authorization",
    "work_permit": "work_authorization",
}

# Holding the key evidence also satisfies each evidence type in the value set
EVIDENCE_SATISFIES: dict[str, set[str]] = {
    "bg_check_tier2": {"bg_check_standard"},
    "aws_saa_cert": {"cloud_cert"},
    "azure_cert": {"cloud_cert"},
    "gcp_cert": {"cloud_cert"},
}

SUPPORTED_OPERATORS = {"eq", "neq", "in", "gte", "has_verified_evidence", "all"}


def _slug(value: str) -> str:
    out = "".join(ch if ch.isalnum() else "_" for ch in value.strip().lower())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def normalize_evidence_type(value: str | None) -> str | None:
    """Map a free-text evidence type to its canonical name, or None if it cannot be mapped safely."""
    if not value:
        return None
    slug = _slug(value)
    if slug in KNOWN_EVIDENCE_TYPES:
        return slug
    if slug in EVIDENCE_SYNONYMS:
        return EVIDENCE_SYNONYMS[slug]
    # No fuzzy matching on purpose: "bg_check_tier3" or "aws_sap_cert" must NOT silently become a
    # different (often weaker) credential. Unknown types are flagged for a human reviewer instead.
    return None


def evidence_types_satisfying(required: str) -> set[str]:
    """All evidence types that satisfy `required` (itself plus anything stronger)."""
    return {required} | {held for held, covers in EVIDENCE_SATISFIES.items() if required in covers}


def condition_problems(condition: Any) -> list[str]:
    """Return a list of problems with a condition_json predicate (empty list = valid)."""
    if not isinstance(condition, dict) or not condition:
        return ["condition_json is empty"]
    op = condition.get("operator")
    if op not in SUPPORTED_OPERATORS:
        return [f"unsupported operator '{op}'"]
    if op == "all":
        subs = condition.get("conditions")
        if not isinstance(subs, list) or not subs:
            return ["'all' operator needs a non-empty 'conditions' list"]
        problems: list[str] = []
        for sub in subs:
            problems.extend(condition_problems(sub))
        return problems
    if op == "has_verified_evidence":
        return [] if condition.get("evidence_type") else ["has_verified_evidence needs 'evidence_type'"]
    if not condition.get("field"):
        return [f"'{op}' operator needs a 'field'"]
    return []


def normalize_condition_evidence(condition: Any) -> tuple[Any, list[str]]:
    """Normalize every evidence_type inside a condition; return (condition, unknown_types)."""
    if not isinstance(condition, dict):
        return condition, []
    unknown: list[str] = []
    out = dict(condition)
    if out.get("operator") == "all" and isinstance(out.get("conditions"), list):
        subs = []
        for sub in out["conditions"]:
            norm, unk = normalize_condition_evidence(sub)
            subs.append(norm)
            unknown.extend(unk)
        out["conditions"] = subs
    elif out.get("operator") == "has_verified_evidence":
        raw = out.get("evidence_type")
        canon = normalize_evidence_type(raw)
        if canon:
            out["evidence_type"] = canon
        elif raw:
            unknown.append(str(raw))
    return out, unknown
