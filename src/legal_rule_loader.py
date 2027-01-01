
import json
from datetime import date
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RULES_FILE = PROJECT_ROOT / "legal_data" / "legal_rules.json"

VALID_VERIFICATION_STATUSES = {
    "VERIFIED",
    "UNVERIFIED",
    "NEEDS_REVIEW",
}

VALID_RULE_TYPES = {
    "DEMO",
    "LEGAL",
    "DPDP_RULE",
}

VALID_COMMENCEMENT_STATUSES = {
    "IN_FORCE",
    "NOT_IN_FORCE",
    "UNKNOWN",
}


def validate_legal_rule(rule: dict[str, Any]) -> None:
    """Validate the structure and basic data types of one rule."""

    required_fields = [
        "provision_id",
        "title",
        "legal_version",
        "verification_status",
        "effective_from",
        "condition",
    ]

    for field in required_fields:
        if field not in rule:
            raise ValueError(
                f"A rule is missing the '{field}' field."
            )

    for field in ("provision_id", "title", "legal_version"):
        if not isinstance(rule[field], str) or not rule[field].strip():
            raise ValueError(f"'{field}' must be a non-empty string.")

    status = rule["verification_status"]

    if status not in VALID_VERIFICATION_STATUSES:
        raise ValueError(
            f"Invalid verification status: {status}"
        )

    rule_type = rule.get("rule_type")

    if rule_type not in VALID_RULE_TYPES:
        raise ValueError(f"Invalid rule type: {rule_type}")

    # Validate legal-version dates.
    effective_from = rule["effective_from"]
    effective_until = rule.get("effective_until")

    if effective_from is None:
        # A source-linked DPDP provision may be registered
        # before its effective date has been legally confirmed.
        if rule_type != "DPDP_RULE":
            raise ValueError(
                "effective_from cannot be null for this rule type."
            )

        if effective_until is not None:
            raise ValueError(
                "effective_until must be null when effective_from is unknown."
            )

    else:
        try:
            start_date = date.fromisoformat(effective_from)
        except (TypeError, ValueError):
            raise ValueError(
                "effective_from must be a valid YYYY-MM-DD date."
            )

        if effective_until is not None:
            try:
                end_date = date.fromisoformat(effective_until)
            except (TypeError, ValueError):
                raise ValueError(
                    "effective_until must be a valid YYYY-MM-DD date."
                )

            if end_date < start_date:
                raise ValueError(
                    "effective_until cannot be earlier than effective_from."
                )

    # Validate commencement information separately.
    commencement = rule.get("commencement")

    if not isinstance(commencement, dict):
        raise ValueError("commencement must be an object.")

    commencement_status = commencement.get("status")

    if commencement_status not in VALID_COMMENCEMENT_STATUSES:
        raise ValueError(
            f"Invalid commencement status: {commencement_status}"
        )

    commencement_date = commencement.get("commencement_date")

    if commencement_date is not None:
        try:
            date.fromisoformat(commencement_date)
        except (TypeError, ValueError):
            raise ValueError(
                "commencement_date must be a valid YYYY-MM-DD date."
            )

    if (
        commencement_status == "IN_FORCE"
        and commencement_date is None
    ):
        raise ValueError(
            "An IN_FORCE rule must have a commencement date."
        )

    if (
        commencement_status == "NOT_IN_FORCE"
        and commencement_date is not None
    ):
        raise ValueError(
            "A NOT_IN_FORCE rule cannot have a commencement date."
        )

    # Validate required facts.
    required_facts = rule.get("required_facts")

    if not isinstance(required_facts, list) or not all(
        isinstance(fact, str) and fact.strip()
        for fact in required_facts
    ):
        raise ValueError(
            "required_facts must be a list of non-empty strings."
        )

    # DPDP source records can exist before their applicability
    # conditions have been legally modelled.
    if rule_type == "DPDP_RULE":
        if status == "VERIFIED":
            raise ValueError(
                "A DPDP_RULE cannot be VERIFIED until its legal "
                "applicability conditions are implemented."
            )

        if effective_from is None and commencement_status != "UNKNOWN":
            raise ValueError(
                "A DPDP_RULE with an unknown effective date "
                "must have UNKNOWN commencement status."
            )

        if rule["condition"] is not None:
            raise ValueError(
                "A DPDP_RULE must have a null condition until "
                "its applicability logic is implemented."
            )

        if required_facts:
            raise ValueError(
                "A DPDP_RULE cannot contain required facts "
                "until its applicability logic is implemented."
            )

        for field in (
            "commencement_source_id",
            "commencement_provision",
        ):
            value = rule.get(field)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"A DPDP_RULE must have a non-empty '{field}'."
                )

    else:
        # Existing DEMO and LEGAL rules retain their original
        # condition validation.
        condition = rule["condition"]

        if not isinstance(condition, dict):
            raise ValueError("condition must be an object.")

        if condition.get("operator") != "EQUALS":
            raise ValueError("Only the EQUALS operator is supported.")

        if condition.get("fact") not in required_facts:
            raise ValueError(
                "The condition fact must appear in required_facts."
            )

        if not isinstance(condition.get("expected_value"), bool):
            raise ValueError(
                "The condition expected_value must be true or false."
            )

    # A VERIFIED rule must have a source reference and be a LEGAL rule.
    if status == "VERIFIED":
        source_url = rule.get("source_url")

        if not isinstance(source_url, str) or not source_url.strip():
            raise ValueError(
                "A VERIFIED rule must have a source reference."
            )

        if rule_type != "LEGAL":
            raise ValueError(
                "Only LEGAL rules can be marked VERIFIED."
            )


def load_legal_rules() -> list[dict[str, Any]]:
    """Load and validate every rule from the JSON file."""

    if not RULES_FILE.exists():
        raise FileNotFoundError(
            f"Legal rules file not found: {RULES_FILE}"
        )

    with RULES_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or not isinstance(
        data.get("rules"), list
    ):
        raise ValueError(
            "The JSON file must contain a 'rules' list."
        )

    rules = data["rules"]
    seen_ids: set[str] = set()

    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Each rule must be an object.")

        validate_legal_rule(rule)

        provision_id = rule["provision_id"]

        if provision_id in seen_ids:
            raise ValueError(
                f"Duplicate provision_id found: {provision_id}"
            )

        seen_ids.add(provision_id)

    return rules
