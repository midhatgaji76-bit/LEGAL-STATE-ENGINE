
import sys
from datetime import date
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from legal_rule_loader import load_legal_rules
from legal_state_engine import evaluate_legal_state
from legal_source_verifier import verify_legal_rule_record
from legal_commencement_evaluator import (
    evaluate_commencement,
    evaluate_source_commencement,
)


def evaluate_rule_by_id(
    provision_id: str,
    assessment_date: date,
    commencement_status: str,
    company_facts: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate a stored legal rule and return an evidence trail.

    The effective-date interval is checked before commencement
    evaluation. Source schedule evidence can be inspected even
    when a rule is unverified, but definitive legal conclusions
    remain blocked until verification succeeds.

    This prototype does not independently verify legal accuracy.
    """

    rules = load_legal_rules()

    matching_rules = [
        rule for rule in rules
        if rule["provision_id"] == provision_id
    ]

    if not matching_rules:
        return {
            "provision_id": provision_id,
            "assessment_date": assessment_date.isoformat(),
            "legal_state": "UNKNOWN",
            "commencement_status": "UNKNOWN",
            "reason": "No matching legal-rule record was found.",
            "missing_facts": [],
            "evidence": [
                {
                    "type": "RULE_LOOKUP",
                    "result": "NOT_FOUND",
                    "provision_id": provision_id,
                }
            ],
            "potential_action": "Add or verify the legal-rule record.",
        }

    rule = matching_rules[0]

    evidence = [
        {
            "type": "LEGAL_RULE_RECORD",
            "provision_id": rule["provision_id"],
            "title": rule["title"],
            "legal_version": rule["legal_version"],
            "verification_status": rule["verification_status"],
            "source_url": rule.get("source_url"),
            "effective_from": rule["effective_from"],
            "effective_until": rule.get("effective_until"),
        },
        {
            "type": "COMPANY_FACTS",
            "facts": company_facts,
        },
        {
            "type": "LEGACY_COMMENCEMENT_INPUT",
            "supplied_status": commencement_status,
            "used_for_decision": False,
            "note": (
                "This input is retained temporarily for compatibility. "
                "The system uses stored legal records instead."
            ),
        },
    ]

    base_result = {
        "provision_id": rule["provision_id"],
        "title": rule["title"],
        "legal_version": rule["legal_version"],
        "verification_status": rule["verification_status"],
        "assessment_date": assessment_date.isoformat(),
    }

    # STEP 1: Check the legal rule record and human review.
    source_check = verify_legal_rule_record(rule)

    evidence.append({
        "type": "SOURCE_RECORD_CHECK",
        "result": source_check["verification_status"],
        "issues": source_check["issues"],
        "human_review_required": source_check["human_review_required"],
        "note": source_check["note"],
    })

    # STEP 2: Check the configured effective-date interval
    # BEFORE calling the commencement evaluator.
    effective_from_value = rule["effective_from"]

    if effective_from_value is not None:
        effective_from = date.fromisoformat(effective_from_value)

        effective_until_value = rule.get("effective_until")

        effective_until = (
            date.fromisoformat(effective_until_value)
            if effective_until_value
            else None
        )

        if assessment_date < effective_from or (
            effective_until is not None
            and assessment_date > effective_until
        ):
            evidence.append({
                "type": "DATE_CHECK",
                "result": "OUTSIDE_CONFIGURED_INTERVAL",
            })

            return {
                **base_result,
                "legal_state": "UNKNOWN",
                "commencement_status": "UNKNOWN",
                "reason": (
                    "The assessment date is outside the rule record's "
                    "configured effective-date interval."
                ),
                "missing_facts": [],
                "evidence": evidence,
                "potential_action": (
                    "Check the correct legal version and authoritative "
                    "commencement or amendment notification."
                ),
            }

        evidence.append({
            "type": "DATE_CHECK",
            "result": "WITHIN_CONFIGURED_INTERVAL",
            "note": (
                "This checks stored dates only; it does not verify "
                "that the dates are legally correct."
            ),
        })

    else:
        evidence.append({
            "type": "DATE_CHECK",
            "result": "UNKNOWN",
            "note": (
                "No effective-from date is configured. "
                "No effective-date conclusion is made."
            ),
        })

    # STEP 3: Inspect source commencement information.
    # This records the matching schedule trigger even when
    # the source or rule is unverified.
    source_id = rule.get("commencement_source_id")
    source_provision = rule.get("commencement_provision")

    commencement_result = None

    if source_id is not None or source_provision is not None:

        # A partially configured source reference must not
        # fall back to the older commencement record.
        commencement_result = evaluate_source_commencement(
            assessment_date=assessment_date,
            source_id=source_id if source_id is not None else "",
            provision=(
                source_provision
                if source_provision is not None
                else ""
            ),
        )

        evidence.append({
            "type": "SOURCE_COMMENCEMENT_CHECK",
            "result": commencement_result["commencement_status"],
            "reason": commencement_result["reason"],
            "details": commencement_result["evidence"],
        })

    # STEP 4: Block definitive results if the legal rule
    # or its source verification has not passed.
    if (
        rule["verification_status"] != "VERIFIED"
        or source_check["verification_status"] != "VERIFIED"
    ):
        evidence.append({
            "type": "VERIFICATION_CHECK",
            "result": "BLOCKED",
            "reason": (
                "The legal source record has not passed verification."
            ),
        })

        return {
            **base_result,
            "legal_state": "UNKNOWN",
            "commencement_status": (
                commencement_result["commencement_status"]
                if commencement_result is not None
                else "UNKNOWN"
            ),
            "reason": (
                "The legal rule has not passed the required source "
                "checks and human legal review."
            ),
            "missing_facts": [],
            "evidence": evidence,
            "potential_action": (
                "Check the official legal source, legal version, "
                "effective dates, and human review approval."
            ),
        }

    # STEP 5: Use the previously inspected source result,
    # or the legacy commencement record for demo rules.
    if commencement_result is None:

        commencement_record = rule.get(
            "commencement",
            {
                "status": "UNKNOWN",
                "commencement_date": None,
                "notification_reference": None,
            },
        )

        commencement_result = evaluate_commencement(
            assessment_date=assessment_date,
            commencement=commencement_record,
        )

        evidence.append({
            "type": "COMMENCEMENT_CHECK",
            "result": commencement_result["commencement_status"],
            "reason": commencement_result["reason"],
            "details": commencement_result["evidence"],
        })

    calculated_commencement_status = (
        commencement_result["commencement_status"]
    )

    # STEP 6: Evaluate whether the provision applies
    # to the company's supplied facts.
    condition = rule["condition"]

    result = evaluate_legal_state(
        assessment_date=assessment_date,
        commencement_status=calculated_commencement_status,
        company_facts=company_facts,
        required_facts=rule["required_facts"],
        condition_fact=condition["fact"],
        condition_expected=condition["expected_value"],
    )

    # STEP 7: Record applicability evidence.
    evidence.append({
        "type": "APPLICABILITY_CONDITION",
        "fact": condition["fact"],
        "operator": condition["operator"],
        "expected_value": condition["expected_value"],
        "actual_value": company_facts.get(condition["fact"]),
        "result": result["legal_state"],
    })

    return {
        **base_result,
        **result,
        "provision_id": rule["provision_id"],
        "title": rule["title"],
        "legal_version": rule["legal_version"],
        "verification_status": rule["verification_status"],
        "commencement_status": calculated_commencement_status,
        "evidence": evidence,
    }
