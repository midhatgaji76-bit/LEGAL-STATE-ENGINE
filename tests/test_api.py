
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import api


client = TestClient(api.app)


@pytest.fixture(autouse=True)
def isolate_output_files(tmp_path, monkeypatch):
    """Keep test history and source changes inside a temporary folder."""

    output_dir = tmp_path / "outputs"
    output_dir.mkdir()

    monkeypatch.setattr(api, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(
        api,
        "HISTORY_FILE",
        output_dir / "assessment_history.json",
    )


def make_test_source():
    """Create a valid, unverified source for review endpoint tests."""

    return {
        "source_id": "TEST-SOURCE-001",
        "title": "Test Legal Source",
        "notification_reference": "TEST 001",
        "notification_date": "2026-01-01",
        "document_file": "test_document.pdf",
        "publication_date": None,
        "verification_status": "UNVERIFIED",
        "commencement_schedule": [
            {
                "provisions": ["Rule 1"],
                "trigger": "DATE_OF_PUBLICATION",
            }
        ],
        "human_review": {
            "status": "PENDING",
            "reviewer": None,
            "reviewed_at": None,
            "official_source_confirmed": False,
            "legal_interpretation_confirmed": False,
        },
    }


def prepare_test_source_registry(tmp_path, monkeypatch):
    """Give each source review test its own temporary registry."""

    registry_file = tmp_path / "legal_sources.json"
    monkeypatch.setenv("LSE_REVIEWER_TOKEN", "test-reviewer-secret")
    monkeypatch.setitem(client.headers, "X-Reviewer-Token", "test-reviewer-secret")

    registry_data = {
        "sources": [make_test_source()]
    }

    registry_file.write_text(
        json.dumps(registry_data, indent=4),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        api,
        "SOURCE_REGISTRY_FILE",
        registry_file,
    )

    return registry_file


# --------------------------------------------------
# HOMEPAGE AND HEALTH
# --------------------------------------------------

def test_home_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Legal State Engine" in response.text
    assert "<html" in response.text.lower()


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# --------------------------------------------------
# REGULATORY ASSESSMENT
# --------------------------------------------------

def test_assess_endpoint_calls_evaluator(monkeypatch):

    expected_result = {
        "provision_id": "TEST-001",
        "legal_state": "UNKNOWN",
        "reason": "Test response",
    }

    def fake_evaluator(**kwargs):
        assert kwargs["provision_id"] == "TEST-001"
        assert kwargs["commencement_status"] == "UNKNOWN"
        assert kwargs["company_facts"] == {
            "processes_personal_data": True
        }
        return expected_result

    monkeypatch.setattr(
        api,
        "evaluate_rule_by_id",
        fake_evaluator,
    )

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-001",
            "assessment_date": "2026-11-02",
            "company_facts": {
                "processes_personal_data": True
            },
        },
    )

    assert response.status_code == 200
    assert response.json() == expected_result


def test_assess_rejects_old_commencement_status_field():

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-001",
            "assessment_date": "2026-11-02",
            "commencement_status": "IN_FORCE",
            "company_facts": {
                "processes_personal_data": True
            },
        },
    )

    assert response.status_code == 422


def test_assess_rejects_missing_company_facts():

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-001",
            "assessment_date": "2026-11-02",
        },
    )

    assert response.status_code == 422


def test_assess_rejects_invalid_assessment_date():

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-001",
            "assessment_date": "not-a-date",
            "company_facts": {},
        },
    )

    assert response.status_code == 422


def test_assess_returns_commencement_status_and_evidence(monkeypatch):

    expected_result = {
        "provision_id": "TEST-002",
        "legal_state": "UNKNOWN",
        "commencement_status": "UNKNOWN",
        "evidence": [
            {
                "type": "SOURCE_COMMENCEMENT_CHECK",
                "result": "UNKNOWN",
            }
        ],
        "potential_action": "Verify the legal source.",
    }

    monkeypatch.setattr(
        api,
        "evaluate_rule_by_id",
        lambda **kwargs: expected_result,
    )

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-002",
            "assessment_date": "2026-11-05",
            "company_facts": {},
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["legal_state"] == "UNKNOWN"
    assert data["commencement_status"] == "UNKNOWN"
    assert "evidence" in data
    assert "potential_action" in data


def test_assess_returns_source_evidence(monkeypatch):

    expected_result = {
        "provision_id": "TEST-003",
        "legal_state": "UNKNOWN",
        "commencement_status": "UNKNOWN",
        "evidence": [
            {
                "type": "SOURCE_RECORD_CHECK",
                "result": "UNVERIFIED",
            },
            {
                "type": "SOURCE_COMMENCEMENT_CHECK",
                "result": "UNKNOWN",
            },
        ],
        "potential_action": "Complete human legal review.",
    }

    monkeypatch.setattr(
        api,
        "evaluate_rule_by_id",
        lambda **kwargs: expected_result,
    )

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-003",
            "assessment_date": "2026-11-05",
            "company_facts": {},
        },
    )

    assert response.status_code == 200

    evidence = response.json()["evidence"]

    assert any(
        item["type"] == "SOURCE_RECORD_CHECK"
        for item in evidence
    )

    assert any(
        item["type"] == "SOURCE_COMMENCEMENT_CHECK"
        for item in evidence
    )


def test_assess_returns_potential_action(monkeypatch):

    expected_result = {
        "provision_id": "TEST-004",
        "legal_state": "UNKNOWN",
        "commencement_status": "UNKNOWN",
        "evidence": [],
        "potential_action": "Verify the official notification.",
    }

    monkeypatch.setattr(
        api,
        "evaluate_rule_by_id",
        lambda **kwargs: expected_result,
    )

    response = client.post(
        "/assess",
        json={
            "provision_id": "TEST-004",
            "assessment_date": "2026-11-05",
            "company_facts": {},
        },
    )

    assert response.status_code == 200
    assert (
        response.json()["potential_action"]
        == "Verify the official notification."
    )


# --------------------------------------------------
# LEGAL SOURCE REVIEW
# --------------------------------------------------

def test_incomplete_source_review_does_not_verify_source(
    tmp_path,
    monkeypatch,
):
    registry_file = prepare_test_source_registry(
        tmp_path,
        monkeypatch,
    )

    response = client.post(
        "/sources/TEST-SOURCE-001/review",
        json={
            "reviewer": "Test Reviewer",
            "official_source_confirmed": False,
            "legal_interpretation_confirmed": False,
            "publication_date": None,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["verification_status"] == "NEEDS_REVIEW"

    saved_registry = json.loads(
        registry_file.read_text(encoding="utf-8")
    )

    saved_source = saved_registry["sources"][0]

    assert saved_source["verification_status"] == "NEEDS_REVIEW"
    assert saved_source["human_review"]["status"] == "PENDING"


def test_completed_source_review_records_both_confirmations(
    tmp_path,
    monkeypatch,
):
    registry_file = prepare_test_source_registry(
        tmp_path,
        monkeypatch,
    )

    response = client.post(
        "/sources/TEST-SOURCE-001/review",
        json={
            "reviewer": "Test Reviewer",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": True,
            "publication_date": "2026-01-02",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["verification_status"] == "VERIFIED"

    saved_registry = json.loads(
        registry_file.read_text(encoding="utf-8")
    )

    saved_source = saved_registry["sources"][0]

    assert saved_source["verification_status"] == "VERIFIED"
    assert saved_source["publication_date"] == "2026-01-02"
    assert saved_source["human_review"]["status"] == "COMPLETED"
    assert saved_source["human_review"]["official_source_confirmed"] is True
    assert saved_source["human_review"]["legal_interpretation_confirmed"] is True


def test_source_review_with_one_confirmation_remains_unverified(
    tmp_path,
    monkeypatch,
):
    prepare_test_source_registry(tmp_path, monkeypatch)

    response = client.post(
        "/sources/TEST-SOURCE-001/review",
        json={
            "reviewer": "Test Reviewer",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": False,
            "publication_date": None,
        },
    )

    assert response.status_code == 200
    assert response.json()["verification_status"] == "NEEDS_REVIEW"


def test_source_review_rejects_unknown_source(
    tmp_path,
    monkeypatch,
):
    prepare_test_source_registry(tmp_path, monkeypatch)

    response = client.post(
        "/sources/DOES-NOT-EXIST/review",
        json={
            "reviewer": "Test Reviewer",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": True,
            "publication_date": None,
        },
    )

    assert response.status_code == 404


def test_source_review_rejects_blank_reviewer(
    tmp_path,
    monkeypatch,
):
    prepare_test_source_registry(tmp_path, monkeypatch)

    response = client.post(
        "/sources/TEST-SOURCE-001/review",
        json={
            "reviewer": "   ",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": True,
            "publication_date": None,
        },
    )

    assert response.status_code == 422
