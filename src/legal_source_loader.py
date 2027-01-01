
import json
from datetime import date
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCES_FILE = PROJECT_ROOT / "legal_data" / "legal_sources.json"

VALID_VERIFICATION_STATUSES = {
    "VERIFIED",
    "UNVERIFIED",
    "NEEDS_REVIEW",
}

VALID_COMMENCEMENT_TRIGGERS = {
    "DATE_OF_PUBLICATION",
    "ONE_YEAR_AFTER_PUBLICATION",
    "EIGHTEEN_MONTHS_AFTER_PUBLICATION",
}


def validate_legal_source(source: dict[str, Any]) -> None:
    """Validate the structure of one legal source record."""

    required_fields = [
        "source_id",
        "title",
        "notification_reference",
        "notification_date",
        "document_file",
        "publication_date",
        "verification_status",
        "commencement_schedule",
        "human_review",
    ]

    for field in required_fields:
        if field not in source:
            raise ValueError(
                f"A legal source is missing the '{field}' field."
            )

    # Validate required text fields.
    for field in (
        "source_id",
        "title",
        "notification_reference",
        "document_file",
    ):
        if not isinstance(source[field], str) or not source[field].strip():
            raise ValueError(
                f"'{field}' must be a non-empty string."
            )

    # Validate notification date.
    try:
        date.fromisoformat(source["notification_date"])
    except (TypeError, ValueError):
        raise ValueError(
            "notification_date must be a valid YYYY-MM-DD date."
        )

    # Publication date may remain unknown until human review.
    publication_date = source["publication_date"]

    if publication_date is not None:
        try:
            date.fromisoformat(publication_date)
        except (TypeError, ValueError):
            raise ValueError(
                "publication_date must be a valid YYYY-MM-DD date or null."
            )

    # Validate verification status.
    status = source["verification_status"]

    if status not in VALID_VERIFICATION_STATUSES:
        raise ValueError(
            f"Invalid verification status: {status}"
        )

    # Validate commencement schedule.
    schedule = source["commencement_schedule"]

    if not isinstance(schedule, list) or not schedule:
        raise ValueError(
            "commencement_schedule must be a non-empty list."
        )

    for item in schedule:
        if not isinstance(item, dict):
            raise ValueError(
                "Each commencement schedule item must be an object."
            )

        provisions = item.get("provisions")
        trigger = item.get("trigger")

        if not isinstance(provisions, list) or not provisions:
            raise ValueError(
                "Each schedule item must contain a non-empty provisions list."
            )

        if not all(
            isinstance(provision, str) and provision.strip()
            for provision in provisions
        ):
            raise ValueError(
                "Every provision must be a non-empty string."
            )

        if trigger not in VALID_COMMENCEMENT_TRIGGERS:
            raise ValueError(
                f"Invalid commencement trigger: {trigger}"
            )

    # Validate human-review information.
    review = source["human_review"]

    if not isinstance(review, dict):
        raise ValueError("human_review must be an object.")

    review_fields = [
        "status",
        "reviewer",
        "reviewed_at",
        "official_source_confirmed",
        "legal_interpretation_confirmed",
    ]

    for field in review_fields:
        if field not in review:
            raise ValueError(
                f"human_review is missing the '{field}' field."
            )

    if review["status"] not in {"PENDING", "COMPLETED"}:
        raise ValueError(
            f"Invalid human review status: {review['status']}"
        )

    # Validate review confirmation fields.
    for field in (
        "official_source_confirmed",
        "legal_interpretation_confirmed",
    ):
        if not isinstance(review[field], bool):
            raise ValueError(
                f"{field} must be true or false."
            )

    # A source can be VERIFIED only after all required
    # human-review details and confirmations are recorded.
    if status == "VERIFIED":
        if (
            review["status"] != "COMPLETED"
            or not isinstance(review["reviewer"], str)
            or not review["reviewer"].strip()
            or not isinstance(review["reviewed_at"], str)
            or not review["reviewed_at"].strip()
            or not review["official_source_confirmed"]
            or not review["legal_interpretation_confirmed"]
        ):
            raise ValueError(
                "A VERIFIED source requires completed human review "
                "and both review confirmations."
            )


def load_legal_sources() -> list[dict[str, Any]]:
    """Load and validate all legal sources from the JSON file."""

    if not SOURCES_FILE.exists():
        raise FileNotFoundError(
            f"Legal sources file not found: {SOURCES_FILE}"
        )

    with SOURCES_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or not isinstance(
        data.get("sources"), list
    ):
        raise ValueError(
            "The JSON file must contain a 'sources' list."
        )

    sources = data["sources"]
    seen_ids: set[str] = set()

    for source in sources:
        if not isinstance(source, dict):
            raise ValueError(
                "Each legal source must be an object."
            )

        validate_legal_source(source)

        source_id = source["source_id"]

        if source_id in seen_ids:
            raise ValueError(
                f"Duplicate source_id found: {source_id}"
            )

        seen_ids.add(source_id)

    return sources


def get_legal_source_by_id(
    source_id: str,
) -> dict[str, Any] | None:
    """Find a legal source using its source ID."""

    sources = load_legal_sources()

    for source in sources:
        if source["source_id"] == source_id:
            return source

    return None
