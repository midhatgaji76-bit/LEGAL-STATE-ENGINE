import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from legal_source_verifier import verify_legal_rule_record


def valid_rule():
    return {
        "provision_id": "DEMO-001",
        "title": "Fictional rule",
        "legal_version": "DEMO-V1",
        "source_url": "https://example.com/legal-rule",
        "effective_from": "2026-01-01",
    }


def approved_rule():
    rule = valid_rule()

    rule["human_review"] = {
        "status": "APPROVED",
        "reviewer": "Test Reviewer",
        "reviewed_at": "2026-11-02",
        "official_source_confirmed": True,
        "legal_interpretation_confirmed": True,
    }

    return rule


def test_missing_source_url_is_unverified():
    rule = valid_rule()
    rule["source_url"] = None

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "UNVERIFIED"
    assert "Missing official source URL." in result["issues"]


def test_missing_legal_version_is_unverified():
    rule = valid_rule()
    rule["legal_version"] = None

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "UNVERIFIED"


def test_invalid_http_url_is_unverified():
    rule = valid_rule()
    rule["source_url"] = "http://example.com/legal-rule"

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "UNVERIFIED"
    assert "Source URL must use HTTPS." in result["issues"]


def test_complete_record_requires_human_review():
    result = verify_legal_rule_record(valid_rule())

    assert result["verification_status"] == "REQUIRES_HUMAN_REVIEW"
    assert result["human_review_required"] is True


def test_missing_provision_id_is_unverified():
    rule = valid_rule()
    rule["provision_id"] = None

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "UNVERIFIED"


def test_missing_effective_date_is_unverified():
    rule = valid_rule()
    rule["effective_from"] = None

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "UNVERIFIED"


def test_approved_human_review_returns_verified():
    result = verify_legal_rule_record(approved_rule())

    assert result["verification_status"] == "VERIFIED"
    assert result["human_review_required"] is False
    assert result["issues"] == []


def test_missing_reviewer_requires_human_review():
    rule = approved_rule()
    rule["human_review"]["reviewer"] = None

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "REQUIRES_HUMAN_REVIEW"
    assert "Missing human reviewer." in result["issues"]


def test_unconfirmed_official_source_requires_review():
    rule = approved_rule()
    rule["human_review"]["official_source_confirmed"] = False

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "REQUIRES_HUMAN_REVIEW"


def test_unconfirmed_legal_interpretation_requires_review():
    rule = approved_rule()
    rule["human_review"]["legal_interpretation_confirmed"] = False

    result = verify_legal_rule_record(rule)

    assert result["verification_status"] == "REQUIRES_HUMAN_REVIEW"