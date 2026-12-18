"""Policy Extraction Agent: converts unstructured policy text into structured PolicyRules.

Two paths, one contract:
1. LLM path (Gemini / OpenAI) when configured, constrained to the canonical evidence vocabulary.
2. Deterministic fallback (no API key needed) using whole-word pattern matching.

Both paths go through `_postprocess_rules`, which normalizes evidence types to the canonical
vocabulary, validates every condition predicate, de-duplicates rule keys, and flags anything
the rule engine could not evaluate reliably so a human reviewer sees it.
"""

import re

from agents.llm_client import call_structured_llm
from core.vocabulary import (
    KNOWN_EVIDENCE_TYPES,
    SUPPORTED_OPERATORS,
    condition_problems,
    normalize_condition_evidence,
    normalize_evidence_type,
)
from schemas.agent_outputs import ExtractedRuleDTO, PolicyExtractionResponse

EXTRACTION_SYSTEM_PROMPT = f"""You are the AlignGuard Policy Extraction Agent.
Convert unstructured client or company policy text into structured, machine-evaluatable PolicyRule objects.
1. Extract every distinct compliance requirement as a separate rule with verbatim source_excerpt and clause_ref.
   Ignore headings, titles, and narrative sentences that impose no requirement.
2. Classify severity strictly: "hard_blocker" (NDA, background check, location/residency, work authorization,
   pre-day-1 clearance), "provisional" (training, certifications, MDM with grace period), or "advisory".
3. Map condition_json using only supported operators: {", ".join(sorted(SUPPORTED_OPERATORS))}.
4. For evidence-based rules use ONLY these evidence_type values: {", ".join(KNOWN_EVIDENCE_TYPES)}.
   If none fits, still extract the rule, set is_ambiguous=true, and explain in extraction_notes.
5. Location rules use {{"operator": "in", "field": "location", "value": [region codes like "EU", "US", "IN", "UK"]}}.
6. Use stable snake_case rule_key values (e.g. nda_signed, background_check, security_training,
   cloud_certification, device_mdm, work_location). Every rule_key must be unique.
7. Set is_ambiguous=true for vague subjective clauses without objective criteria.
8. Never invent requirements, timelines, or grace periods that are not stated in the text."""

# ---------------------------------------------------------------------------
# Text segmentation
# ---------------------------------------------------------------------------

REQUIREMENT_RE = re.compile(
    r"\b(must|shall|required?|requires|requiring|needs? to|mandatory|should|obliged|obligated|"
    r"prohibited|may not|not permitted|cannot|have to|has to|agree to)\b",
    re.IGNORECASE,
)
BULLET_RE = re.compile(r"^\s*(?:[-*\u2022\u25aa\u25e6]|\(?\d{1,3}[.)]|\(?[a-zA-Z][.)])\s+")
HEADING_RE = re.compile(r"^(section|article|clause|part|appendix|schedule|annex|chapter|exhibit)\b", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"'])")
# Abbreviations whose dots must not end a sentence ("e.g. SOC2", "U.S. citizens")
ABBREVIATION_RE = re.compile(r"\b(e\.g\.|i\.e\.|etc\.|approx\.|no\.|vs\.|U\.S\.A\.|U\.S\.|U\.K\.|E\.U\.)", re.IGNORECASE)
_DOT = "\u2024"  # one-dot leader, a placeholder that SENTENCE_SPLIT_RE does not treat as a full stop

# ---------------------------------------------------------------------------
# Category patterns (whole words only: "mandatory" / "standard" are NOT an NDA, "must" is NOT "US")
# ---------------------------------------------------------------------------

NDA_RE = re.compile(r"\bnda\b|\bnon[- ]?disclosure\b|\bconfidentiality agreement\b", re.IGNORECASE)
BG_RE = re.compile(
    r"\bbackground (check|verification|screening|investigation)s?\b|\bbg[- ]?checks?\b|"
    r"\bcriminal (record|history) checks?\b",
    re.IGNORECASE,
)
BG_TIER2_RE = re.compile(r"\b(tier[- ]?2|enhanced|criminal|security clearance)\b", re.IGNORECASE)
TRAINING_PATTERNS: list[tuple[re.Pattern[str], str, str, str]] = [
    (re.compile(r"\bsoc ?2\b|\bsecurity (awareness )?training\b", re.IGNORECASE), "security_training", "soc2_training", "Annual SOC2 Security Training"),
    (re.compile(r"\biso[- ]?27001\b", re.IGNORECASE), "iso27001_training", "iso27001_training", "ISO 27001 Security Training"),
    (re.compile(r"\bhipaa\b", re.IGNORECASE), "hipaa_training", "hipaa_training", "HIPAA Training"),
]
CLOUD_PATTERNS: list[tuple[re.Pattern[str], str, str, str]] = [
    (re.compile(r"\baws\b|\bamazon web services\b", re.IGNORECASE), "cloud_certification", "aws_saa_cert", "AWS Solutions Architect Certification"),
    (re.compile(r"\bazure\b", re.IGNORECASE), "cloud_certification_azure", "azure_cert", "Microsoft Azure Certification"),
    (re.compile(r"\bgcp\b|\bgoogle cloud\b", re.IGNORECASE), "cloud_certification_gcp", "gcp_cert", "Google Cloud Certification"),
]
CERT_WORD_RE = re.compile(r"\bcertif\w*|\bsaa\b|\bsolutions architect\b", re.IGNORECASE)
LOCATION_TRIGGER_RE = re.compile(
    r"\b(location|residen\w*|reside|located|based in|work from|operate from|onshore|offshore|on-site in|"
    r"citizens?|nationals?|performed (in|from))\b|"
    # a region right after a preposition: "from outside the EU", "within the US", "in India"
    r"\b(from|in|within|outside|inside)\s+(the\s+)?"
    r"(EU|E\.U\.|US|USA|U\.S\.|UK|U\.K\.|(?i:european union|europe|united states|united kingdom|india|canada|australia|singapore))\b",
)
LOCATION_CASE_INSENSITIVE_RE = re.compile(
    r"\b(location|residen\w*|reside|located|based in|work from|operate from|onshore|offshore|on-site in|"
    r"citizens?|nationals?|performed (in|from))\b",
    re.IGNORECASE,
)
# Region code -> pattern. Abbreviations are matched as standalone, case-sensitive tokens so the
# word "us" (or "must", "business") can never be read as the United States.
REGION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EU", re.compile(r"(?<![A-Za-z])(EU|E\.U\.)(?![A-Za-z])|\b(european union|europe|european)\b", re.IGNORECASE)),
    ("US", re.compile(r"(?<![A-Za-z])(US|USA|U\.S\.(A\.)?)(?![A-Za-z])|(?i:\bunited states\b)")),
    ("UK", re.compile(r"(?<![A-Za-z])(UK|U\.K\.)(?![A-Za-z])|(?i:\b(united kingdom|great britain)\b)")),
    ("IN", re.compile(r"\bindia\b", re.IGNORECASE)),
    ("CA", re.compile(r"\bcanada\b", re.IGNORECASE)),
    ("AU", re.compile(r"\baustralia\b", re.IGNORECASE)),
    ("SG", re.compile(r"\bsingapore\b", re.IGNORECASE)),
]
MDM_RE = re.compile(
    r"\bmdm\b|\bencrypted (laptop|device|machine)s?\b|\bmanaged (laptop|device)s?\b|"
    r"\bdevice (enrol|enroll)ment\b|\bcorporate (laptop|device)s?\b",
    re.IGNORECASE,
)
WORK_AUTH_RE = re.compile(r"\bwork (authori[sz]ation|permit|visa)\b|\bright to work\b", re.IGNORECASE)
GRACE_RE = re.compile(r"\bwithin\s+(\d+)\s*(business\s+|working\s+|calendar\s+)?(days?|hours?|weeks?|months?)\b", re.IGNORECASE)
GRACE_ALT_RE = re.compile(r"\b(\d+)[- ]day grace\b", re.IGNORECASE)
AMBIGUOUS_RE = re.compile(
    r"\b(adequate|sufficient|good|reasonable|appropriate|senior-level|strong|excellent|relevant|as needed|"
    r"proficient|solid|suitable)\b",
    re.IGNORECASE,
)
EXISTING_STAFF_RE = re.compile(
    r"\b(existing|current) (staff|personnel|employees|team members|engineers)\b|\bgrandfather\w*\b", re.IGNORECASE
)
EXEMPT_RE = re.compile(r"\b(exempt\w*|not required|excluded|grandfather\w*)\b", re.IGNORECASE)
WAIVER_RE = re.compile(r"\bwaiver\b", re.IGNORECASE)


def _has_category_keyword(text: str) -> bool:
    return any(
        p.search(text)
        for p in (NDA_RE, BG_RE, MDM_RE, WORK_AUTH_RE, *(t[0] for t in TRAINING_PATTERNS), *(c[0] for c in CLOUD_PATTERNS))
    )


def _is_heading(line: str) -> bool:
    words = line.split()
    has_requirement = bool(REQUIREMENT_RE.search(line))
    if has_requirement:
        return False
    if HEADING_RE.match(line) and len(words) <= 8:
        return True
    letters = [c for c in line if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(words) <= 10:
        return True
    if line.endswith(":"):
        return True
    if len(words) <= 4 and line[-1:] not in ".;!?" and not _has_category_keyword(line):
        return True
    return False


def split_into_clauses(raw_text: str) -> list[str]:
    """
    Split policy text into requirement sentences:
    - joins lines that were wrapped mid-sentence (common in PDF text extraction),
    - treats bullets / numbered items as separate clauses (prefixed with their lead-in sentence),
    - drops headings, titles, and blank lines.
    """
    clauses: list[str] = []
    current = ""
    current_is_bullet = False
    lead_in = ""

    def flush() -> None:
        nonlocal current, current_is_bullet
        if current.strip():
            clauses.append(current.strip())
        current = ""
        current_is_bullet = False

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            lead_in = ""
            continue

        is_bullet = bool(BULLET_RE.match(line))
        if is_bullet:
            line = BULLET_RE.sub("", line, count=1).strip()
            if not line:
                continue

        # A line wrapped mid-sentence (typical PDF extraction) continues the previous sentence
        unfinished = bool(current) and current[-1:] not in ".;!?:"
        letters = [c for c in line if c.isalpha()]
        all_caps = bool(letters) and all(c.isupper() for c in letters) and len(line.split()) <= 10
        looks_like_section = (bool(HEADING_RE.match(line)) or all_caps) and not REQUIREMENT_RE.search(line)
        if (
            not is_bullet
            and unfinished
            and not looks_like_section
            and (line[0].islower() or line[0].isdigit() or not current_is_bullet)
            # "All contractors must ..." on its own line is a new requirement, not a wrapped one
            and not (line[0].isupper() and REQUIREMENT_RE.search(line))
        ):
            current = f"{current} {line}"
            continue

        # "All personnel must:" introduces a list of bullets
        if line.endswith(":") and REQUIREMENT_RE.search(line):
            flush()
            lead_in = line[:-1].strip()
            continue

        if _is_heading(line):
            flush()
            lead_in = ""
            continue

        flush()
        if is_bullet:
            current = f"{lead_in} {line}" if lead_in else line
            current_is_bullet = True
        else:
            lead_in = ""
            current = line
    flush()

    sentences: list[str] = []
    for clause in clauses:
        protected = ABBREVIATION_RE.sub(lambda m: m.group(0).replace(".", _DOT), clause)
        for sentence in SENTENCE_SPLIT_RE.split(protected):
            sentence = sentence.replace(_DOT, ".").strip()
            if len(sentence) >= 3:
                sentences.append(sentence)
    return sentences


def _grace_days(text: str) -> int | None:
    match = GRACE_RE.search(text)
    if match:
        value = int(match.group(1))
        unit = match.group(3).lower()
        if unit.startswith("hour"):
            return max(1, value // 24)
        if unit.startswith("week"):
            return value * 7
        if unit.startswith("month"):
            return value * 30
        return value
    alt = GRACE_ALT_RE.search(text)
    return int(alt.group(1)) if alt else None


def _grandfathering_mode(text: str) -> str:
    if EXISTING_STAFF_RE.search(text):
        if WAIVER_RE.search(text):
            return "waiver_required"
        if EXEMPT_RE.search(text):
            return "existing_staff_exempt"
    return "none"


def _rules_for_sentence(sentence: str, clause_ref: str, idx: int) -> list[ExtractedRuleDTO]:
    grace = _grace_days(sentence)
    gf_mode = _grandfathering_mode(sentence)
    rules: list[ExtractedRuleDTO] = []

    def add(**kwargs) -> None:
        kwargs.setdefault("clause_ref", clause_ref)
        kwargs.setdefault("source_excerpt", sentence)
        kwargs.setdefault("description", sentence)
        kwargs.setdefault("grandfathering_mode", gf_mode)
        rules.append(ExtractedRuleDTO(**kwargs))

    if NDA_RE.search(sentence):
        add(
            rule_key="nda_signed",
            title="Signed Client NDA Required",
            description="Personnel must sign the client non-disclosure agreement before accessing project systems.",
            category="legal_nda",
            severity="hard_blocker",
            condition_json={"operator": "has_verified_evidence", "evidence_type": "nda_signed"},
            evidence_type="nda_signed",
            validity_days=None,
            grace_period_days=0,
        )

    if BG_RE.search(sentence):
        tier = "bg_check_tier2" if BG_TIER2_RE.search(sentence) else "bg_check_standard"
        add(
            rule_key="background_check",
            title="Background Verification Clearance",
            category="background_check",
            severity="hard_blocker",
            condition_json={"operator": "has_verified_evidence", "evidence_type": tier},
            evidence_type=tier,
            validity_days=365,
            grace_period_days=grace or 0,
        )

    for pattern, key, ev_type, title in TRAINING_PATTERNS:
        if pattern.search(sentence):
            add(
                rule_key=key,
                title=title,
                category="training",
                severity="provisional",
                condition_json={"operator": "has_verified_evidence", "evidence_type": ev_type},
                evidence_type=ev_type,
                validity_days=365,
                grace_period_days=grace if grace is not None else 14,
            )

    # A vendor name alone ("data is hosted on AWS") is not a certification requirement
    if CERT_WORD_RE.search(sentence):
        for pattern, key, ev_type, title in CLOUD_PATTERNS:
            if pattern.search(sentence):
                add(
                    rule_key=key,
                    title=title,
                    category="certification",
                    severity="provisional",
                    condition_json={"operator": "has_verified_evidence", "evidence_type": ev_type},
                    evidence_type=ev_type,
                    validity_days=730,
                    grace_period_days=grace if grace is not None else 14,
                )

    if LOCATION_TRIGGER_RE.search(sentence) or LOCATION_CASE_INSENSITIVE_RE.search(sentence):
        regions = [code for code, pattern in REGION_PATTERNS if pattern.search(sentence)]
        if regions:
            add(
                rule_key="work_location",
                title="Approved Work Location / Data Residency",
                category="location",
                severity="hard_blocker",
                condition_json={"operator": "in", "field": "location", "value": regions},
                grace_period_days=0,
            )
        else:
            add(
                rule_key=f"location_note_{idx}",
                title="Work Location Requirement (region not specified)",
                category="location",
                severity="advisory",
                condition_json={"operator": "eq", "field": f"attestation_{idx}", "value": True},
                grace_period_days=0,
                is_ambiguous=True,
            )

    if MDM_RE.search(sentence):
        add(
            rule_key="device_mdm",
            title="Managed & Encrypted Device (MDM)",
            category="device_security",
            severity="provisional",
            condition_json={"operator": "has_verified_evidence", "evidence_type": "mdm_enrolled"},
            evidence_type="mdm_enrolled",
            validity_days=365,
            grace_period_days=grace if grace is not None else 14,
        )

    if WORK_AUTH_RE.search(sentence):
        add(
            rule_key="work_authorization",
            title="Valid Work Authorization",
            category="identity",
            severity="hard_blocker",
            condition_json={"operator": "has_verified_evidence", "evidence_type": "work_authorization"},
            evidence_type="work_authorization",
            grace_period_days=0,
        )

    if rules or not REQUIREMENT_RE.search(sentence):
        return rules

    # Generic requirement that matches no known category
    is_ambiguous = bool(AMBIGUOUS_RE.search(sentence))
    add(
        rule_key=f"custom_clause_{idx}",
        title=sentence[:90],
        category="tooling",
        severity="advisory" if is_ambiguous else "provisional",
        condition_json={"operator": "eq", "field": f"attestation_{idx}", "value": True},
        grace_period_days=grace if grace is not None else 14,
        is_ambiguous=is_ambiguous,
    )
    return rules


def _postprocess_rules(
    rules: list[ExtractedRuleDTO], notes: list[str], grace_explicit: list[bool] | None = None
) -> list[ExtractedRuleDTO]:
    """Normalize evidence types, validate predicates, and make rule keys unique."""
    cleaned: list[ExtractedRuleDTO] = []
    cleaned_explicit: list[bool] = []
    by_key: dict[str, int] = {}
    explicit_flags = grace_explicit if grace_explicit is not None else [True] * len(rules)

    for rule, explicit in zip(rules, explicit_flags):
        updates: dict = {}

        condition, unknown = normalize_condition_evidence(rule.condition_json)
        updates["condition_json"] = condition
        if rule.evidence_type:
            canon = normalize_evidence_type(rule.evidence_type)
            if canon:
                updates["evidence_type"] = canon
            else:
                unknown.append(rule.evidence_type)

        problems = condition_problems(condition)
        if unknown:
            notes.append(
                f"{rule.clause_ref}: unknown evidence type(s) {sorted(set(unknown))}; "
                "a reviewer must map them to a known type before activation."
            )
            updates["is_ambiguous"] = True
        if problems:
            notes.append(f"{rule.clause_ref}: invalid condition ({'; '.join(problems)}); needs reviewer fix.")
            updates["is_ambiguous"] = True

        rule = rule.model_copy(update=updates)

        key = rule.rule_key
        if key in by_key:
            prev = cleaned[by_key[key]]
            if prev.condition_json == rule.condition_json:
                # Same requirement stated twice: keep one. A grace period the text actually states wins
                # over a default, and a stated grandfathering exemption is kept as a modifier.
                idx = by_key[key]
                prev_explicit = cleaned_explicit[idx]
                if explicit and not prev_explicit:
                    grace = rule.grace_period_days
                elif prev_explicit and not explicit:
                    grace = prev.grace_period_days
                else:
                    grace = min(prev.grace_period_days, rule.grace_period_days)
                gf_mode = prev.grandfathering_mode if prev.grandfathering_mode != "none" else rule.grandfathering_mode
                cleaned[idx] = prev.model_copy(update={"grace_period_days": grace, "grandfathering_mode": gf_mode})
                cleaned_explicit[idx] = prev_explicit or explicit
                continue
            suffix = 2
            while f"{key}_{suffix}" in by_key:
                suffix += 1
            rule = rule.model_copy(update={"rule_key": f"{key}_{suffix}"})

        by_key[rule.rule_key] = len(cleaned)
        cleaned.append(rule)
        cleaned_explicit.append(explicit)

    return cleaned


def extract_rules_from_text(raw_text: str) -> PolicyExtractionResponse:
    """
    Parse unstructured policy clauses into structured PolicyRules.
    Uses configured LLM provider when available, falling back to deterministic pattern extraction.
    """
    llm_result = call_structured_llm(
        system_prompt=EXTRACTION_SYSTEM_PROMPT,
        user_prompt=f"Extract compliance rules from this policy document:\n\n{raw_text}",
        schema_cls=PolicyExtractionResponse,
    )
    if llm_result is not None and llm_result.rules:
        notes = list(llm_result.extraction_notes)
        return PolicyExtractionResponse(rules=_postprocess_rules(llm_result.rules, notes), extraction_notes=notes)

    rules: list[ExtractedRuleDTO] = []
    grace_explicit: list[bool] = []
    notes: list[str] = []
    for idx, sentence in enumerate(split_into_clauses(raw_text), start=1):
        sentence_rules = _rules_for_sentence(sentence, f"SEC-{idx}", idx)
        if not sentence_rules:
            continue
        stated = _grace_days(sentence) is not None
        for r in sentence_rules:
            if r.is_ambiguous:
                notes.append(f"{r.clause_ref} flagged as ambiguous: lacks objective pass/fail threshold.")
        rules.extend(sentence_rules)
        grace_explicit.extend([stated] * len(sentence_rules))

    return PolicyExtractionResponse(rules=_postprocess_rules(rules, notes, grace_explicit), extraction_notes=notes)
