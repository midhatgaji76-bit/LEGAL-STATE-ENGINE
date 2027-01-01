from datetime import date
from typing import Any


def evaluate_legal_state(
    assessment_date: date,
    commencement_status: str,
    company_facts: dict[str, Any],
    required_facts: list[str],
    condition_fact: str,
    condition_expected: bool,
) -> dict[str, Any]:
    """
    Evaluate a simplified legal rule.

    This is a software prototype using fictional rules,
    not a real legal assessment.
    """

    # 1. Validate the commencement status.
    valid_statuses = {"IN_FORCE", "NOT_IN_FORCE", "UNKNOWN"}

    if commencement_status not in valid_statuses:
        raise ValueError(
            "commencement_status must be IN_FORCE, "
            "NOT_IN_FORCE, or UNKNOWN."
        )

    # 2. If commencement is unknown, do not guess.
    if commencement_status == "UNKNOWN":
        return {
            "assessment_date": assessment_date.isoformat(),
            "commencement_status": "UNKNOWN",
            "legal_state": "UNKNOWN",
            "reason": "The legal commencement status has not been verified.",
            "missing_facts": [],
            "evidence": [],
            "potential_action": (
                "Verify the official commencement notification."
            ),
        }

    # 3. If the provision is not in force, applicability
    #    under that provision cannot currently be established.
    if commencement_status == "NOT_IN_FORCE":
        return {
            "assessment_date": assessment_date.isoformat(),
            "commencement_status": "NOT_IN_FORCE",
            "legal_state": "UNKNOWN",
            "reason": (
                "The provision is not in force on the assessment date."
            ),
            "missing_facts": [],
            "evidence": [],
            "potential_action": (
                "Check the provision's commencement date and monitor "
                "for future changes."
            ),
        }

    # 4. Identify company facts that are missing or unknown.
    missing_facts = [
        fact
        for fact in required_facts
        if fact not in company_facts or company_facts[fact] is None
    ]

    if missing_facts:
        return {
            "assessment_date": assessment_date.isoformat(),
            "commencement_status": "IN_FORCE",
            "legal_state": "UNKNOWN",
            "reason": "Required company information is missing.",
            "missing_facts": missing_facts,
            "evidence": [],
            "potential_action": (
                "Collect the missing company information."
            ),
        }

    # 5. Evaluate the simplified applicability condition.
    actual_value = company_facts[condition_fact]

    if not isinstance(actual_value, bool):
        return {
            "assessment_date": assessment_date.isoformat(),
            "commencement_status": "IN_FORCE",
            "legal_state": "UNKNOWN",
            "reason": "The required fact is not a valid Boolean value.",
            "missing_facts": [],
            "evidence": [],
            "potential_action": (
                "Verify the company fact and its expected data type."
            ),
        }

    if actual_value is condition_expected:
        legal_state = "TRUE"
        reason = "The configured applicability condition is satisfied."
    else:
        legal_state = "FALSE"
        reason = "The configured applicability condition is not satisfied."

    return {
        "assessment_date": assessment_date.isoformat(),
        "commencement_status": "IN_FORCE",
        "legal_state": legal_state,
        "reason": reason,
        "missing_facts": [],
        "evidence": [],
        "potential_action": "Review the result and supporting information.",
    }