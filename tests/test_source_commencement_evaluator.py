
from datetime import date

import legal_commencement_evaluator as evaluator


def make_verified_source(trigger):
    return {
        "source_id": "TEST-SOURCE",
        "title": "Test Legal Source",
        "notification_reference": "G.S.R. TEST",
        "notification_date": "2025-11-13",
        "document_file": "test.pdf",
        "publication_date": "2025-11-14",
        "verification_status": "VERIFIED",
        "commencement_schedule": [
            {
                "provisions": ["Section 6(9)"],
                "trigger": trigger,
            }
        ],
        "human_review": {
            "status": "COMPLETED",
            "reviewer": "Test Reviewer",
            "reviewed_at": "2026-11-05",
            "official_source_confirmed": True,
            "legal_interpretation_confirmed": True,
        },
    }


def test_unverified_source_returns_unknown(monkeypatch):
    source = make_verified_source("DATE_OF_PUBLICATION")
    source["verification_status"] = "UNVERIFIED"

    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [source],
    )

    result = evaluator.evaluate_source_commencement(
        date(2026, 1, 1),
        "TEST-SOURCE",
        "Section 6(9)",
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_missing_source_returns_unknown(monkeypatch):
    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [],
    )

    result = evaluator.evaluate_source_commencement(
        date(2026, 1, 1),
        "MISSING-SOURCE",
        "Section 6(9)",
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_unsupported_provision_returns_unknown(monkeypatch):
    source = make_verified_source("DATE_OF_PUBLICATION")

    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [source],
    )

    result = evaluator.evaluate_source_commencement(
        date(2026, 1, 1),
        "TEST-SOURCE",
        "Section 99",
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_publication_date_trigger(monkeypatch):
    source = make_verified_source("DATE_OF_PUBLICATION")

    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [source],
    )

    result = evaluator.evaluate_source_commencement(
        date(2025, 11, 14),
        "TEST-SOURCE",
        "Section 6(9)",
    )

    assert result["commencement_status"] == "IN_FORCE"

    assert (
        result["evidence"]["calculated_commencement_date"]
        == "2025-11-14"
    )


def test_eighteen_month_trigger(monkeypatch):
    source = make_verified_source(
        "EIGHTEEN_MONTHS_AFTER_PUBLICATION"
    )

    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [source],
    )

    result = evaluator.evaluate_source_commencement(
        date(2027, 5, 14),
        "TEST-SOURCE",
        "Section 6(9)",
    )

    assert result["commencement_status"] == "IN_FORCE"

    assert (
        result["evidence"]["calculated_commencement_date"]
        == "2027-05-14"
    )


def test_one_year_trigger(monkeypatch):
    source = make_verified_source(
        "ONE_YEAR_AFTER_PUBLICATION"
    )

    monkeypatch.setattr(
        evaluator,
        "load_legal_sources",
        lambda: [source],
    )

    result = evaluator.evaluate_source_commencement(
        date(2026, 11, 14),
        "TEST-SOURCE",
        "Section 6(9)",
    )

    assert result["commencement_status"] == "IN_FORCE"

    assert (
        result["evidence"]["calculated_commencement_date"]
        == "2026-11-14"
    )
