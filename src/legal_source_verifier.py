from typing import Any
from urllib.parse import urlparse


def verify_legal_rule_record(
    rule: dict[str, Any],
) -> dict[str, Any]:
    """
    Check record completeness and explicit human-review approval.

    This function does not independently verify legal accuracy.
    """

    issues = []

    provision_id = rule.get("provision_id")
    title = rule.get("title")
    legal_version = rule.get("legal_version")
    source_url = rule.get("source_url")
    effective_from = rule.get("effective_from")

    # Check basic legal-rule information.
    if not provision_id:
        issues.append("Missing provision_id.")

    if not title:
        issues.append("Missing legal provision title.")

    if not legal_version:
        issues.append("Missing legal version.")

    # Check source URL.
    if not source_url:
        issues.append("Missing official source URL.")
    else:
        parsed_url = urlparse(source_url)

        if parsed_url.scheme != "https" or not parsed_url.netloc:
            issues.append("Source URL must use HTTPS.")

    # Check effective date.
    if not effective_from:
        issues.append("Missing effective_from date.")

    # Check human legal review.
    review = rule.get("human_review", {})

    if not isinstance(review, dict):
        review = {}

    if review.get("status") != "APPROVED":
        issues.append("Human legal review is not approved.")

    if not review.get("reviewer"):
        issues.append("Missing human reviewer.")

    if not review.get("reviewed_at"):
        issues.append("Missing human review date.")

    if review.get("official_source_confirmed") is not True:
        issues.append(
            "Official source has not been confirmed by a reviewer."
        )

    if review.get("legal_interpretation_confirmed") is not True:
        issues.append(
            "Legal interpretation has not been confirmed by a reviewer."
        )

    # Determine verification status.
    essential_information_missing = (
        not provision_id
        or not title
        or not legal_version
        or not source_url
        or not effective_from
    )

    invalid_source_url = False

    if source_url:
        parsed_url = urlparse(source_url)

        if parsed_url.scheme != "https" or not parsed_url.netloc:
            invalid_source_url = True

    if essential_information_missing or invalid_source_url:
        status = "UNVERIFIED"
    elif issues:
        status = "REQUIRES_HUMAN_REVIEW"
    else:
        status = "VERIFIED"

    return {
        "provision_id": provision_id,
        "verification_status": status,
        "issues": issues,
        "human_review_required": status != "VERIFIED",
        "note": (
            "Automated checks cannot independently prove legal accuracy. "
            "VERIFIED requires the recorded human-review confirmations."
        ),
    }