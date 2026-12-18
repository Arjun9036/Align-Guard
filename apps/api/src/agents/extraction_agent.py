"""Policy Extraction Agent: converts unstructured policy text into structured PolicyRules."""

import re

from agents.llm_client import call_structured_llm
from schemas.agent_outputs import ExtractedRuleDTO, PolicyExtractionResponse

EXTRACTION_SYSTEM_PROMPT = """You are the AlignGuard Policy Extraction Agent.
Convert unstructured client or company policy text into structured, machine-evaluatable PolicyRule objects.
1. Extract every distinct compliance requirement as a separate rule with verbatim source_excerpt and clause_ref.
2. Classify severity strictly: "hard_blocker" (NDA, background check, location/residency, pre-day-1 clearance), "provisional" (training, certifications, MDM with grace period), or "advisory".
3. Map condition_json using only supported operators: eq, neq, in, gte, has_verified_evidence, all.
4. Set is_ambiguous=true for vague subjective clauses without objective criteria."""


def extract_rules_from_text(raw_text: str) -> PolicyExtractionResponse:
    """
    Parse unstructured policy clauses into structured PolicyRules.
    Uses configured LLM provider when available, falling back to deterministic NLP/regex extraction.
    """
    llm_result = call_structured_llm(
        system_prompt=EXTRACTION_SYSTEM_PROMPT,
        user_prompt=f"Extract compliance rules from this policy document:\n\n{raw_text}",
        schema_cls=PolicyExtractionResponse,
    )
    if llm_result is not None and llm_result.rules:
        return llm_result
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    rules: list[ExtractedRuleDTO] = []
    notes: list[str] = []

    for idx, line in enumerate(lines, start=1):
        lower = line.lower()
        clause_ref = f"SEC-{idx}"
        grace_match = re.search(r"within\s+(\d+)\s*(days?|hours?)", lower)
        grace_days = 14
        if grace_match:
            val = int(grace_match.group(1))
            unit = grace_match.group(2)
            grace_days = max(1, val // 24) if unit.startswith("hour") else val

        if "nda" in lower or "non-disclosure" in lower:
            rules.append(
                ExtractedRuleDTO(
                    rule_key="nda_signed",
                    clause_ref=clause_ref,
                    title="Signed Client NDA Required",
                    description="Personnel must sign the client non-disclosure agreement before accessing project systems.",
                    source_excerpt=line,
                    category="legal_nda",
                    severity="hard_blocker",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": "nda_signed"},
                    evidence_type="nda_signed",
                    validity_days=None,
                    grace_period_days=0,
                )
            )
        elif "background check" in lower or "bg check" in lower:
            tier = "bg_check_tier2" if ("tier 2" in lower or "enhanced" in lower or "criminal" in lower) else "bg_check_standard"
            rules.append(
                ExtractedRuleDTO(
                    rule_key="background_check",
                    clause_ref=clause_ref,
                    title="Background Verification Clearance",
                    description=line,
                    source_excerpt=line,
                    category="background_check",
                    severity="hard_blocker",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": tier},
                    evidence_type=tier,
                    validity_days=365,
                    grace_period_days=grace_days if grace_match else 0,
                )
            )
        elif "soc2" in lower or "security training" in lower or "iso 27001" in lower:
            ev_type = "iso27001_training" if "iso 27001" in lower else "soc2_training"
            rules.append(
                ExtractedRuleDTO(
                    rule_key="security_training",
                    clause_ref=clause_ref,
                    title="Annual Security & Compliance Training",
                    description=line,
                    source_excerpt=line,
                    category="training",
                    severity="provisional",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": ev_type},
                    evidence_type=ev_type,
                    validity_days=365,
                    grace_period_days=grace_days,
                )
            )
        elif "aws" in lower or "azure" in lower or "gcp" in lower or "certification" in lower:
            ev_type = "aws_saa_cert" if "aws" in lower else "cloud_cert"
            rules.append(
                ExtractedRuleDTO(
                    rule_key="cloud_certification",
                    clause_ref=clause_ref,
                    title="Cloud Architecture Certification",
                    description=line,
                    source_excerpt=line,
                    category="certification",
                    severity="provisional",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": ev_type},
                    evidence_type=ev_type,
                    validity_days=730,
                    grace_period_days=grace_days,
                )
            )
        elif "eu" in lower or "us only" in lower or "residency" in lower or "location" in lower:
            allowed = ["EU"] if "eu" in lower else (["US"] if "us" in lower else ["US", "EU"])
            rules.append(
                ExtractedRuleDTO(
                    rule_key="work_location",
                    clause_ref=clause_ref,
                    title="Approved Work Location / Data Residency",
                    description=line,
                    source_excerpt=line,
                    category="location",
                    severity="hard_blocker",
                    condition_json={"operator": "in", "field": "location", "value": allowed},
                    grace_period_days=0,
                )
            )
        elif "mdm" in lower or "encrypted laptop" in lower or "device" in lower:
            rules.append(
                ExtractedRuleDTO(
                    rule_key="device_mdm",
                    clause_ref=clause_ref,
                    title="Managed & Encrypted Device (MDM)",
                    description=line,
                    source_excerpt=line,
                    category="device_security",
                    severity="provisional",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
                    evidence_type="mdm_enrolled",
                    validity_days=365,
                    grace_period_days=grace_days,
                )
            )
        else:
            # Generic or potentially ambiguous clause
            is_ambiguous = any(w in lower for w in ("adequate", "sufficient", "good", "reasonable", "appropriate", "senior-level"))
            rules.append(
                ExtractedRuleDTO(
                    rule_key=f"custom_clause_{idx}",
                    clause_ref=clause_ref,
                    title=line[:90],
                    description=line,
                    source_excerpt=line,
                    category="tooling",
                    severity="advisory" if is_ambiguous else "provisional",
                    condition_json={"operator": "eq", "field": f"attestation_{idx}", "value": True},
                    grace_period_days=grace_days,
                    is_ambiguous=is_ambiguous,
                )
            )
            if is_ambiguous:
                notes.append(f"{clause_ref} flagged as ambiguous: lacks objective pass/fail threshold.")

    return PolicyExtractionResponse(rules=rules, extraction_notes=notes)
