import sys
from pathlib import Path
from datetime import date

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from legal_commencement_evaluator import evaluate_commencement


ASSESSMENT_DATE = date(2026, 11, 1)


def test_commencement_date_before_assessment_returns_in_force():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "IN_FORCE",
            "commencement_date": "2026-01-01",
        },
    )

    assert result["commencement_status"] == "IN_FORCE"


def test_commencement_date_on_assessment_date_returns_in_force():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "IN_FORCE",
            "commencement_date": "2026-11-01",
        },
    )

    assert result["commencement_status"] == "IN_FORCE"


def test_future_commencement_date_returns_not_in_force():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "IN_FORCE",
            "commencement_date": "2027-01-01",
        },
    )

    assert result["commencement_status"] == "NOT_IN_FORCE"


def test_unknown_status_returns_unknown():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "UNKNOWN",
            "commencement_date": None,
        },
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_missing_commencement_date_returns_unknown():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "IN_FORCE",
            "commencement_date": None,
        },
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_not_in_force_returns_not_in_force():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "NOT_IN_FORCE",
            "commencement_date": None,
        },
    )

    assert result["commencement_status"] == "NOT_IN_FORCE"


def test_invalid_commencement_date_returns_unknown():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "IN_FORCE",
            "commencement_date": "invalid-date",
        },
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_conflicting_commencement_information_returns_unknown():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "NOT_IN_FORCE",
            "commencement_date": "2026-01-01",
        },
    )

    assert result["commencement_status"] == "UNKNOWN"


def test_invalid_status_returns_unknown():
    result = evaluate_commencement(
        ASSESSMENT_DATE,
        {
            "status": "MAYBE",
            "commencement_date": None,
        },
    )

    assert result["commencement_status"] == "UNKNOWN"