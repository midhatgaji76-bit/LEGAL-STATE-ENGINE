from datetime import date

from dpdp_rule3_assessor import RULE_3_CHECKS, assess_dpdp_rule_3


def test_rule3_checklist_covers_all_mapped_elements():
    result = assess_dpdp_rule_3({}, date(2026, 11, 11))

    assert result["checklist_summary"]["total_checks"] == 12
    assert len(result["checklist"]) == 12
    assert result["legal_state"] == "UNKNOWN"
    assert result["checklist_status"] == "INCOMPLETE"
    assert all(item["legal_reference"].startswith("Rule 3") for item in result["checklist"])


def test_rule3_reported_missing_items_include_clause_specific_actions():
    result = assess_dpdp_rule_3(
        {"withdrawal_ease_comparable": False},
        date(2026, 11, 11),
    )

    action = next(
        item for item in result["potential_actions"]
        if item["fact"] == "withdrawal_ease_comparable"
    )
    assert action["legal_reference"] == "Rule 3(c)(i)"
    assert "comparably easy" in action["action"]
    assert result["legal_state"] == "UNKNOWN"


def test_rule3_present_answers_never_claim_compliance():
    result = assess_dpdp_rule_3(
        {key: True for key in RULE_3_CHECKS},
        date(2026, 11, 11),
    )

    assert result["checklist_status"] == "ALL_ELEMENTS_REPORTED_PRESENT"
    assert result["checklist_summary"]["reported_present"] == 12
    assert result["legal_state"] == "UNKNOWN"
    assert any("does not prove" in item for item in result["limitations"])


def test_rule3_unknown_answers_are_preserved_as_unknown():
    result = assess_dpdp_rule_3(
        {"notice_is_independent": None},
        date(2026, 11, 11),
    )

    first = result["checklist"][0]
    assert first["status"] == "UNKNOWN"
    assert first["company_answer"] is None
    assert "notice_is_independent" in result["missing_information"]
