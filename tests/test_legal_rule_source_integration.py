
from datetime import date

import legal_rule_evaluator as evaluator


def make_test_rule():
    return {
        "provision_id": "TEST-001",
        "title": "Test Legal Provision",
        "legal_version": "TEST-V1",
        "verification_status": "VERIFIED",
        "source_url": "https://example.com/test",
        "effective_from": "2025-01-01",
        "effective_until": None,
        "commencement_source_id": "TEST-SOURCE",
        "commencement_provision": "Section 6(9)",
        "required_facts": ["processes_personal_data"],
        "condition": {
            "fact": "processes_personal_data",
            "operator": "EQUALS",
            "expected_value": True,
        },
    }


def setup_evaluator(monkeypatch, source_result):
    rule = make_test_rule()

    monkeypatch.setattr(
        evaluator,
        "load_legal_rules",
        lambda: [rule],
    )

    monkeypatch.setattr(
        evaluator,
        "verify_legal_rule_record",
        lambda rule: {
            "verification_status": "VERIFIED",
            "issues": [],
            "human_review_required": False,
            "note": "Test verification successful.",
        },
    )

    monkeypatch.setattr(
        evaluator,
        "evaluate_source_commencement",
        lambda **kwargs: source_result,
    )

    monkeypatch.setattr(
        evaluator,
        "evaluate_legal_state",
        lambda **kwargs: {
            "legal_state": kwargs["commencement_status"],
            "reason": "Test result.",
            "missing_facts": [],
            "potential_action": "Review test result.",
        },
    )


def test_main_evaluator_uses_source_commencement(monkeypatch):
    source_result = {
        "commencement_status": "IN_FORCE",
        "reason": "Test source commencement.",
        "evidence": {"source_id": "TEST-SOURCE"},
    }

    setup_evaluator(monkeypatch, source_result)

    result = evaluator.evaluate_rule_by_id(
        provision_id="TEST-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="UNKNOWN",
        company_facts={"processes_personal_data": True},
    )

    assert result["commencement_status"] == "IN_FORCE"
    assert result["legal_state"] == "IN_FORCE"


def test_unknown_commencement_is_preserved(monkeypatch):
    source_result = {
        "commencement_status": "UNKNOWN",
        "reason": "Source is not verified.",
        "evidence": {"source_id": "TEST-SOURCE"},
    }

    setup_evaluator(monkeypatch, source_result)

    result = evaluator.evaluate_rule_by_id(
        provision_id="TEST-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["commencement_status"] == "UNKNOWN"
    assert result["legal_state"] == "UNKNOWN"


def test_incomplete_source_reference_does_not_fallback(
    monkeypatch,
):
    rule = make_test_rule()
    rule["commencement_provision"] = None

    monkeypatch.setattr(
        evaluator,
        "load_legal_rules",
        lambda: [rule],
    )

    monkeypatch.setattr(
        evaluator,
        "verify_legal_rule_record",
        lambda rule: {
            "verification_status": "VERIFIED",
            "issues": [],
            "human_review_required": False,
            "note": "Test verification successful.",
        },
    )

    source_calls = []

    def fake_source_evaluator(**kwargs):
        source_calls.append(kwargs)

        return {
            "commencement_status": "UNKNOWN",
            "reason": "A valid provision reference is required.",
            "evidence": {},
        }

    def old_evaluator_must_not_run(*args, **kwargs):
        raise AssertionError(
            "Old commencement evaluator must not be used."
        )

    monkeypatch.setattr(
        evaluator,
        "evaluate_source_commencement",
        fake_source_evaluator,
    )

    monkeypatch.setattr(
        evaluator,
        "evaluate_commencement",
        old_evaluator_must_not_run,
    )

    monkeypatch.setattr(
        evaluator,
        "evaluate_legal_state",
        lambda **kwargs: {
            "legal_state": kwargs["commencement_status"],
            "reason": "Test result.",
            "missing_facts": [],
            "potential_action": "Review test result.",
        },
    )

    result = evaluator.evaluate_rule_by_id(
        provision_id="TEST-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert len(source_calls) == 1
    assert source_calls[0]["provision"] == ""
    assert result["commencement_status"] == "UNKNOWN"
    assert result["legal_state"] == "UNKNOWN"


# NEW TEST 1: Missing legal rule must return UNKNOWN statuses.

def test_missing_rule_returns_unknown_commencement(monkeypatch):

    monkeypatch.setattr(
        evaluator,
        "load_legal_rules",
        lambda: [],
    )

    result = evaluator.evaluate_rule_by_id(
        provision_id="MISSING-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="IN_FORCE",
        company_facts={},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "UNKNOWN"
    assert result["evidence"][0]["result"] == "NOT_FOUND"


# NEW TEST 2: Unverified source must return UNKNOWN statuses.

def test_unverified_rule_returns_unknown_commencement(monkeypatch):

    rule = make_test_rule()
    rule["verification_status"] = "UNVERIFIED"

    monkeypatch.setattr(
        evaluator,
        "load_legal_rules",
        lambda: [rule],
    )

    monkeypatch.setattr(
        evaluator,
        "verify_legal_rule_record",
        lambda rule: {
            "verification_status": "UNVERIFIED",
            "issues": ["Human legal review is not approved."],
            "human_review_required": True,
            "note": "Source verification is incomplete.",
        },
    )

    result = evaluator.evaluate_rule_by_id(
        provision_id="TEST-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="IN_FORCE",
        company_facts={},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "UNKNOWN"

    assert any(
        item["type"] == "VERIFICATION_CHECK"
        and item["result"] == "BLOCKED"
        for item in result["evidence"]
    )


# NEW TEST 3: Date outside the configured interval must return UNKNOWN.

def test_outside_effective_date_returns_unknown_commencement(
    monkeypatch,
):

    rule = make_test_rule()
    rule["effective_from"] = "2027-01-01"

    monkeypatch.setattr(
        evaluator,
        "load_legal_rules",
        lambda: [rule],
    )

    monkeypatch.setattr(
        evaluator,
        "verify_legal_rule_record",
        lambda rule: {
            "verification_status": "VERIFIED",
            "issues": [],
            "human_review_required": False,
            "note": "Test verification successful.",
        },
    )

    def commencement_must_not_run(**kwargs):
        raise AssertionError(
            "Commencement evaluation must not run outside the date interval."
        )

    monkeypatch.setattr(
        evaluator,
        "evaluate_source_commencement",
        commencement_must_not_run,
    )

    result = evaluator.evaluate_rule_by_id(
        provision_id="TEST-001",
        assessment_date=date(2026, 1, 1),
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "UNKNOWN"

    assert any(
        item["type"] == "DATE_CHECK"
        and item["result"] == "OUTSIDE_CONFIGURED_INTERVAL"
        for item in result["evidence"]
    )
