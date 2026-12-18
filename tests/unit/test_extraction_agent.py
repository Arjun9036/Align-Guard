"""Regression tests for the Policy Extraction Agent (deterministic fallback + LLM post-processing)."""

import agents.extraction_agent as extraction
from agents.extraction_agent import extract_rules_from_text, split_into_clauses
from schemas.agent_outputs import ExtractedRuleDTO, PolicyExtractionResponse


def _keys(text: str) -> list[str]:
    return [r.rule_key for r in extract_rules_from_text(text).rules]


def _by_key(text: str) -> dict[str, ExtractedRuleDTO]:
    return {r.rule_key: r for r in extract_rules_from_text(text).rules}


def test_substrings_inside_words_do_not_create_nda_rules():
    # "mandatory" and "standard" both contain the letters "nda"
    rules = _by_key("All staff must complete mandatory security training within 14 days.")
    assert "nda_signed" not in rules
    assert rules["security_training"].evidence_type == "soc2_training"

    rules = _by_key("All engineers must pass a standard background check.")
    assert "nda_signed" not in rules
    assert rules["background_check"].evidence_type == "bg_check_standard"


def test_must_is_not_the_united_states():
    rules = _by_key("Staff must work from an approved location in India.")
    assert rules["work_location"].condition_json == {"operator": "in", "field": "location", "value": ["IN"]}

    rules = _by_key("All project engineers must operate from EU data residency location.")
    assert rules["work_location"].condition_json["value"] == ["EU"]

    rules = _by_key("Engineers must be based in the US or the EU.")
    assert sorted(rules["work_location"].condition_json["value"]) == ["EU", "US"]


def test_location_without_region_is_flagged_not_guessed():
    rules = _by_key("Staff must work from an approved location.")
    # Own key, so it is never ANDed with a parent work_location rule into an impossible gate
    assert "work_location" not in rules
    assert rules["location_note_1"].is_ambiguous is True
    assert rules["location_note_1"].severity == "advisory"


def test_wrapped_pdf_lines_and_headings():
    text = (
        "SECURITY REQUIREMENTS\n"
        "Section 4\n"
        "All engineers must hold AWS SAA\n"
        "certification within 21 days.\n"
        "\n"
        "Personnel must complete SOC2 security training within 14 days.\n"
    )
    sentences = split_into_clauses(text)
    assert sentences == [
        "All engineers must hold AWS SAA certification within 21 days.",
        "Personnel must complete SOC2 security training within 14 days.",
    ]
    rules = _by_key(text)
    assert set(rules) == {"cloud_certification", "security_training"}
    assert rules["cloud_certification"].grace_period_days == 21


def test_bullets_inherit_their_lead_in():
    text = "All personnel must:\n- sign the client NDA\n- complete SOC2 security training within 10 days\n"
    rules = _by_key(text)
    assert set(rules) == {"nda_signed", "security_training"}
    assert rules["security_training"].grace_period_days == 10


def test_one_sentence_can_hold_several_requirements():
    rules = _by_key(
        "All personnel must complete standard background check and annual SOC2 security training within 14 days."
    )
    assert set(rules) == {"background_check", "security_training"}


def test_rule_keys_are_unique_and_duplicates_merge():
    keys = _keys("Engineers must hold AWS SAA certification.\nArchitects must hold an Azure certification.")
    assert sorted(keys) == ["cloud_certification", "cloud_certification_azure"]

    keys = _keys("All staff must sign the NDA.\nContractors must sign the NDA before Day 1.")
    assert keys == ["nda_signed"]


def test_vendor_name_alone_is_not_a_certification():
    assert "cloud_certification" not in _keys("All project data must be hosted on AWS in encrypted storage.")


def test_grace_period_units_and_grandfathering():
    rules = _by_key("Background check must be completed within 48 hours.")
    assert rules["background_check"].grace_period_days == 2

    rules = _by_key("Staff must complete ISO 27001 training within 2 weeks; existing staff are exempt.")
    assert rules["iso27001_training"].grace_period_days == 14
    assert rules["iso27001_training"].grandfathering_mode == "existing_staff_exempt"


def test_unsafe_clause_is_still_extracted_and_flagged():
    rules = extract_rules_from_text("All engineers must have adequate experience and agree to unpaid overtime.").rules
    assert len(rules) == 1
    assert rules[0].is_ambiguous is True


def test_narrative_text_is_skipped():
    assert _keys("This document describes the engagement.\nIt was last updated in March.") == []


def test_llm_output_is_normalized_and_validated(monkeypatch):
    llm_rules = PolicyExtractionResponse(
        rules=[
            ExtractedRuleDTO(
                rule_key="cloud_certification",
                clause_ref="SOW-1",
                title="AWS cert",
                category="certification",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "aws_certification"},
                evidence_type="AWS Certification",
            ),
            ExtractedRuleDTO(
                rule_key="cloud_certification",
                clause_ref="SOW-2",
                title="Azure cert",
                category="certification",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "azure_cert"},
                evidence_type="azure_cert",
            ),
            ExtractedRuleDTO(
                rule_key="vibes",
                clause_ref="SOW-3",
                title="Weird rule",
                category="tooling",
                condition_json={"operator": "regex", "field": "name", "value": ".*"},
            ),
            ExtractedRuleDTO(
                rule_key="pmp",
                clause_ref="SOW-4",
                title="PMP",
                category="certification",
                condition_json={"operator": "has_verified_evidence", "evidence_type": "pmp_certificate"},
                evidence_type="pmp_certificate",
            ),
        ]
    )
    monkeypatch.setattr(extraction, "call_structured_llm", lambda **_: llm_rules)

    result = extract_rules_from_text("irrelevant")
    by_ref = {r.clause_ref: r for r in result.rules}

    # Synonyms map to the canonical evidence vocabulary used by the Evidence Vault
    assert by_ref["SOW-1"].evidence_type == "aws_saa_cert"
    assert by_ref["SOW-1"].condition_json["evidence_type"] == "aws_saa_cert"
    # Duplicate keys with different requirements are kept apart, never silently dropped
    assert by_ref["SOW-2"].rule_key == "cloud_certification_2"
    # Unsupported operators and unknown evidence types are flagged for the human reviewer
    assert by_ref["SOW-3"].is_ambiguous is True
    assert by_ref["SOW-4"].is_ambiguous is True
    assert any("SOW-3" in n for n in result.extraction_notes)
    assert any("SOW-4" in n for n in result.extraction_notes)


def test_abbreviations_do_not_split_sentences():
    rules = _by_key("Staff must complete security training (e.g. SOC2) within 30 days.")
    assert rules["security_training"].grace_period_days == 30
    assert set(_keys("Personnel must be U.S. Citizens and reside in the U.S.")) == {"work_location"}


def test_unpunctuated_requirement_lines_stay_separate():
    rules = _by_key(
        "All contractors must pass a background check\n"
        "All contractors must complete SOC2 security training within 30 days\n"
        "All contractors must sign the NDA"
    )
    assert rules["background_check"].grace_period_days == 0  # the 30 days belongs to training only
    assert rules["security_training"].grace_period_days == 30
    assert len({r.clause_ref for r in rules.values()}) == 3


def test_more_location_phrasings_are_enforced():
    assert _by_key("Personnel must not access client systems from outside the EU.")["work_location"].condition_json["value"] == ["EU"]
    assert _by_key("All work must be performed from within the US.")["work_location"].condition_json["value"] == ["US"]
    assert "work_location" not in _keys("Data processing must comply with EU GDPR.")


def test_stated_grace_and_exemption_survive_duplicate_merge():
    rules = _by_key(
        "All engineers must complete SOC2 security training within 60 days of joining. "
        "Security training records are audited quarterly."
    )
    assert rules["security_training"].grace_period_days == 60
    rules = _by_key(
        "New joiners must hold an AWS Solutions Architect certification within 60 days. "
        "Existing staff are exempt from the AWS certification requirement."
    )
    assert rules["cloud_certification"].grace_period_days == 60
    assert rules["cloud_certification"].grandfathering_mode == "existing_staff_exempt"


def test_lookalike_evidence_types_are_not_silently_remapped():
    from core.vocabulary import normalize_evidence_type

    for lookalike in ("bg_check_tier3", "aws_sap_cert", "iso27002_training", "soc1_training"):
        assert normalize_evidence_type(lookalike) is None
