import sys
from pathlib import Path
from datetime import date

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from legal_state_engine import evaluate_legal_state
from legal_rule_evaluator import evaluate_rule_by_id


ASSESSMENT_DATE = date(2026, 11, 1)


def evaluate(company_facts, commencement_status="IN_FORCE"):
    return evaluate_legal_state(
        assessment_date=ASSESSMENT_DATE,
        commencement_status=commencement_status,
        company_facts=company_facts,
        required_facts=["processes_personal_data"],
        condition_fact="processes_personal_data",
        condition_expected=True,
    )


# --------------------------------------------------
# CORE LEGAL STATE ENGINE TESTS
# --------------------------------------------------

def test_condition_satisfied_returns_true():
    result = evaluate({"processes_personal_data": True})
    assert result["legal_state"] == "TRUE"


def test_condition_not_satisfied_returns_false():
    result = evaluate({"processes_personal_data": False})
    assert result["legal_state"] == "FALSE"


def test_missing_fact_returns_unknown():
    result = evaluate({})
    assert result["legal_state"] == "UNKNOWN"
    assert "processes_personal_data" in result["missing_facts"]


def test_unknown_commencement_returns_unknown():
    result = evaluate(
        {"processes_personal_data": True},
        commencement_status="UNKNOWN",
    )
    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "UNKNOWN"


def test_not_in_force_is_not_reported_as_applicability_false():
    result = evaluate(
        {"processes_personal_data": True},
        commencement_status="NOT_IN_FORCE",
    )
    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "NOT_IN_FORCE"


def test_invalid_boolean_fact_returns_unknown():
    result = evaluate({"processes_personal_data": "yes"})
    assert result["legal_state"] == "UNKNOWN"


def test_invalid_commencement_status_is_rejected():
    try:
        evaluate(
            {"processes_personal_data": True},
            commencement_status="MAYBE",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid commencement status was accepted.")


# --------------------------------------------------
# EXISTING RULE EVALUATOR TESTS
# --------------------------------------------------

def test_unverified_rule_returns_unknown():
    result = evaluate_rule_by_id(
        provision_id="DEMO-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["verification_status"] == "UNVERIFIED"


def test_unknown_provision_returns_unknown():
    result = evaluate_rule_by_id(
        provision_id="DOES-NOT-EXIST",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["provision_id"] == "DOES-NOT-EXIST"


def test_unverified_rule_does_not_claim_applicability():
    result = evaluate_rule_by_id(
        provision_id="DEMO-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] not in {"TRUE", "FALSE"}


# --------------------------------------------------
# TEST-ONLY VERIFIED RULE
# --------------------------------------------------

def approved_test_rule(commencement=None):

    if commencement is None:
        commencement = {
            "status": "IN_FORCE",
            "commencement_date": "2026-01-01",
            "notification_reference": "TEST-NOTIFICATION-001",
        }

    return {
        "provision_id": "TEST-VERIFIED-001",
        "title": "Test-only fictional legal rule",
        "legal_version": "TEST-V1",
        "rule_type": "LEGAL",
        "verification_status": "VERIFIED",
        "source_url": "https://example.com/test-legal-rule",
        "effective_from": "2026-01-01",
        "effective_until": None,
        "commencement": commencement,
        "required_facts": ["processes_personal_data"],
        "condition": {
            "fact": "processes_personal_data",
            "operator": "EQUALS",
            "expected_value": True,
        },
        "human_review": {
            "status": "APPROVED",
            "reviewer": "Test Reviewer",
            "reviewed_at": "2026-11-01",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": True,
        },
    }


# --------------------------------------------------
# SOURCE VERIFICATION + EVALUATOR INTEGRATION TESTS
# --------------------------------------------------

def test_verified_rule_with_condition_satisfied_returns_true(monkeypatch):

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [approved_test_rule()],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "TRUE"
    assert result["commencement_status"] == "IN_FORCE"

    assert any(
        item["type"] == "SOURCE_RECORD_CHECK"
        and item["result"] == "VERIFIED"
        for item in result["evidence"]
    )


def test_verified_rule_with_condition_not_satisfied_returns_false(monkeypatch):

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [approved_test_rule()],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": False},
    )

    assert result["legal_state"] == "FALSE"


def test_verified_rule_with_unknown_commencement_returns_unknown(monkeypatch):

    rule = approved_test_rule(
        commencement={
            "status": "UNKNOWN",
            "commencement_date": None,
            "notification_reference": None,
        }
    )

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [rule],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "UNKNOWN"
    assert result["commencement_status"] == "UNKNOWN"


def test_future_commencement_date_returns_unknown_legal_state(monkeypatch):

    rule = approved_test_rule(
        commencement={
            "status": "IN_FORCE",
            "commencement_date": "2027-01-01",
            "notification_reference": "TEST-FUTURE-NOTIFICATION",
        }
    )

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [rule],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["commencement_status"] == "NOT_IN_FORCE"
    assert result["legal_state"] == "UNKNOWN"


def test_external_commencement_input_cannot_override_stored_record(monkeypatch):

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [approved_test_rule()],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="UNKNOWN",
        company_facts={"processes_personal_data": True},
    )

    # Stored commencement says IN_FORCE.
    # External input says UNKNOWN.
    # The stored record controls the result.
    assert result["commencement_status"] == "IN_FORCE"
    assert result["legal_state"] == "TRUE"


def test_verified_status_without_human_approval_returns_unknown(monkeypatch):

    rule = approved_test_rule()

    rule.pop("human_review")

    monkeypatch.setattr(
        "legal_rule_evaluator.load_legal_rules",
        lambda: [rule],
    )

    result = evaluate_rule_by_id(
        provision_id="TEST-VERIFIED-001",
        assessment_date=ASSESSMENT_DATE,
        commencement_status="IN_FORCE",
        company_facts={"processes_personal_data": True},
    )

    assert result["legal_state"] == "UNKNOWN"

    assert any(
        item["type"] == "SOURCE_RECORD_CHECK"
        and item["result"] == "REQUIRES_HUMAN_REVIEW"
        for item in result["evidence"]
    )