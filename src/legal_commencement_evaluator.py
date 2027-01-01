
import calendar
from datetime import date
from typing import Any

from legal_source_loader import load_legal_sources


VALID_COMMENCEMENT_STATUSES = {
    "IN_FORCE",
    "NOT_IN_FORCE",
    "UNKNOWN",
}


def add_months(original_date: date, months: int) -> date:
    """Add months to a date while handling month-end dates."""

    month_index = original_date.month - 1 + months

    year = original_date.year + month_index // 12
    month = month_index % 12 + 1

    last_day = calendar.monthrange(year, month)[1]
    day = min(original_date.day, last_day)

    return date(year, month, day)


def unknown_result(
    reason: str,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Return UNKNOWN when commencement cannot be established."""

    return {
        "commencement_status": "UNKNOWN",
        "reason": reason,
        "evidence": evidence,
    }


def evaluate_commencement(
    assessment_date: date,
    commencement: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate whether a legal provision has commenced
    by the requested assessment date.

    This function evaluates stored commencement information.
    It does not independently verify government notifications.
    """

    if not isinstance(commencement, dict):
        raise ValueError("commencement must be an object.")

    status = commencement.get("status")
    commencement_date_value = commencement.get("commencement_date")
    notification_reference = commencement.get(
        "notification_reference"
    )

    evidence = {
        "type": "COMMENCEMENT_CHECK",
        "assessment_date": assessment_date.isoformat(),
        "stored_status": status,
        "commencement_date": commencement_date_value,
        "notification_reference": notification_reference,
    }

    if status not in VALID_COMMENCEMENT_STATUSES:
        return unknown_result(
            "The stored commencement status is invalid or missing.",
            evidence,
        )

    if status == "UNKNOWN":
        return unknown_result(
            "The commencement status has not been established.",
            evidence,
        )

    commencement_date = None

    if commencement_date_value is not None:
        try:
            commencement_date = date.fromisoformat(
                commencement_date_value
            )
        except (TypeError, ValueError):
            return unknown_result(
                "The stored commencement date is invalid.",
                evidence,
            )

    if status == "IN_FORCE":
        if commencement_date is None:
            return unknown_result(
                "The rule is marked IN_FORCE but has no commencement date.",
                evidence,
            )

        if commencement_date > assessment_date:
            return {
                "commencement_status": "NOT_IN_FORCE",
                "reason": (
                    "The notified commencement date is after "
                    "the assessment date."
                ),
                "evidence": evidence,
            }

        return {
            "commencement_status": "IN_FORCE",
            "reason": (
                "The stored commencement date is on or before "
                "the assessment date."
            ),
            "evidence": evidence,
        }

    if status == "NOT_IN_FORCE":
        if (
            commencement_date is not None
            and commencement_date <= assessment_date
        ):
            return unknown_result(
                "The stored status says NOT_IN_FORCE, but the "
                "commencement date is on or before the assessment date. "
                "Review the record.",
                evidence,
            )

        return {
            "commencement_status": "NOT_IN_FORCE",
            "reason": (
                "The stored legal record indicates that the "
                "provision has not commenced by the assessment date."
            ),
            "evidence": evidence,
        }

    return unknown_result(
        "Commencement could not be determined.",
        evidence,
    )


def evaluate_source_commencement(
    assessment_date: date,
    source_id: str,
    provision: str,
) -> dict[str, Any]:
    """
    Evaluate commencement using a stored legal source record.

    The matching schedule entry is recorded before verification.
    However, a commencement date is calculated only after the
    source, human review, and publication date pass their checks.

    This function does not independently verify legal truth.
    """

    evidence = {
        "type": "SOURCE_COMMENCEMENT_CHECK",
        "assessment_date": assessment_date.isoformat(),
        "source_id": source_id,
        "provision": provision,
    }

    if not isinstance(source_id, str) or not source_id.strip():
        return unknown_result(
            "A valid source ID is required.",
            evidence,
        )

    if not isinstance(provision, str) or not provision.strip():
        return unknown_result(
            "A valid provision reference is required.",
            evidence,
        )

    sources = load_legal_sources()

    source = next(
        (
            item
            for item in sources
            if item["source_id"] == source_id
        ),
        None,
    )

    if source is None:
        return unknown_result(
            "The requested legal source was not found.",
            evidence,
        )

    evidence["source_title"] = source["title"]
    evidence["notification_reference"] = (
        source["notification_reference"]
    )
    evidence["verification_status"] = (
        source["verification_status"]
    )

    # Find and record the matching schedule entry first.
    matching_schedule = next(
        (
            item
            for item in source["commencement_schedule"]
            if provision in item["provisions"]
        ),
        None,
    )

    if matching_schedule is None:
        return unknown_result(
            "No commencement schedule was found for this provision.",
            evidence,
        )

    # Rule 3 requires a separately documented commencement determination.
    # Never infer a confirmed date from the publication date or a schedule.
    if source_id == "DPDP-RULES-2025" and provision == "Rule 3":
        return unknown_result(
            "Rule 3 commencement is pending qualified human legal verification.",
            evidence,
        )

    trigger = matching_schedule["trigger"]
    evidence["commencement_trigger"] = trigger

    # Do not calculate a date from an unverified source.
    if source["verification_status"] != "VERIFIED":
        return unknown_result(
            "The legal source has not been verified by human review. "
            "The matching schedule trigger is recorded for inspection "
            "only and has not been used to calculate a commencement date.",
            evidence,
        )

    review = source["human_review"]

    if (
        review["status"] != "COMPLETED"
        or not review["reviewer"]
        or not review["reviewed_at"]
        or not review["official_source_confirmed"]
        or not review["legal_interpretation_confirmed"]
    ):
        return unknown_result(
            "The required human-review confirmations are incomplete.",
            evidence,
        )

    publication_date_value = source["publication_date"]

    if publication_date_value is None:
        return unknown_result(
            "The official publication date has not been established.",
            evidence,
        )

    try:
        publication_date = date.fromisoformat(
            publication_date_value
        )
    except (TypeError, ValueError):
        return unknown_result(
            "The official publication date is invalid.",
            evidence,
        )

    evidence["publication_date"] = publication_date.isoformat()

    if trigger == "DATE_OF_PUBLICATION":
        commencement_date = publication_date

    elif trigger == "ONE_YEAR_AFTER_PUBLICATION":
        commencement_date = add_months(
            publication_date,
            12,
        )

    elif trigger == "EIGHTEEN_MONTHS_AFTER_PUBLICATION":
        commencement_date = add_months(
            publication_date,
            18,
        )

    else:
        return unknown_result(
            "The commencement trigger is not supported.",
            evidence,
        )

    # Calculate the commencement status only after all checks pass.
    result = evaluate_commencement(
        assessment_date=assessment_date,
        commencement={
            "status": "IN_FORCE",
            "commencement_date": commencement_date.isoformat(),
            "notification_reference": source[
                "notification_reference"
            ],
        },
    )

    result["evidence"]["source_id"] = source_id
    result["evidence"]["provision"] = provision
    result["evidence"]["publication_date"] = (
        publication_date.isoformat()
    )
    result["evidence"]["commencement_trigger"] = trigger
    result["evidence"]["calculated_commencement_date"] = (
        commencement_date.isoformat()
    )

    return result

