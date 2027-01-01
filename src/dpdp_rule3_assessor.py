from datetime import date
from typing import Any


# Preliminary assessment prompts mapped to the wording of Rule 3 of the
# Digital Personal Data Protection Rules, 2025. These are review prompts,
# not an exhaustive legal interpretation or a compliance certification.
RULE_3_CHECKS = {
    "notice_is_independent": {
        "question": "Can the notice be understood independently of other information made available by the business?",
        "legal_reference": "Rule 3(a)",
        "source_page": "24",
        "action": "Review whether the notice can be read and understood on its own, without relying on other information.",
    },
    "notice_uses_clear_plain_language": {
        "question": "Is the notice written in clear and plain language?",
        "legal_reference": "Rule 3(b)",
        "source_page": "24",
        "action": "Review the notice for clear and plain language that the Data Principal can understand.",
    },
    "notice_gives_fair_account": {
        "question": "Does the notice fairly explain the details needed for specific and informed consent?",
        "legal_reference": "Rule 3(b)",
        "source_page": "24",
        "action": "Review whether the notice fairly explains the details needed for specific and informed consent.",
    },
    "personal_data_itemised": {
        "question": "Does the notice provide an itemised description of the personal data?",
        "legal_reference": "Rule 3(b)(i)",
        "source_page": "24",
        "action": "Add or review an itemised description of the personal data covered by the notice.",
    },
    "purposes_specified": {
        "question": "Does the notice specify each purpose for which personal data is processed?",
        "legal_reference": "Rule 3(b)(ii)",
        "source_page": "24",
        "action": "Review whether each processing purpose is specifically stated.",
    },
    "goods_services_or_uses_described": {
        "question": "Does the notice specifically describe the goods or services provided, or uses enabled, by the processing?",
        "legal_reference": "Rule 3(b)(ii)",
        "source_page": "24",
        "action": "Add or review a specific description of the relevant goods, services or uses enabled by the processing.",
    },
    "website_or_app_link_provided": {
        "question": "Does the notice provide the particular link to access the business's website or app, or both, as applicable?",
        "legal_reference": "Rule 3(c)",
        "source_page": "24-25",
        "action": "Review whether the notice provides the particular website or app link through which the Data Principal can access the business.",
    },
    "other_means_described": {
        "question": "Does the notice describe any other available means for withdrawing consent, exercising rights or making a complaint?",
        "legal_reference": "Rule 3(c)",
        "source_page": "24-25",
        "action": "Identify and describe any other available communication means, where the business provides them.",
    },
    "consent_withdrawal_method_explained": {
        "question": "Does the notice explain how the Data Principal can withdraw consent?",
        "legal_reference": "Rule 3(c)(i)",
        "source_page": "25",
        "action": "Explain the steps or means available to withdraw consent.",
    },
    "withdrawal_ease_comparable": {
        "question": "Is withdrawing consent as easy as giving consent?",
        "legal_reference": "Rule 3(c)(i)",
        "source_page": "25",
        "action": "Review and reduce unnecessary steps so withdrawing consent is comparably easy to giving it.",
    },
    "rights_exercise_method_explained": {
        "question": "Does the notice explain how the Data Principal can exercise their rights under the Act?",
        "legal_reference": "Rule 3(c)(ii)",
        "source_page": "25",
        "action": "Explain the means available for the Data Principal to exercise rights under the Act.",
    },
    "board_complaint_method_explained": {
        "question": "Does the notice explain how the Data Principal can make a complaint to the Data Protection Board?",
        "legal_reference": "Rule 3(c)(iii)",
        "source_page": "25",
        "action": "Explain the means available to make a complaint to the Board.",
    },
}


def assess_dpdp_rule_3(
    company_facts: dict[str, Any],
    assessment_date: date,
) -> dict[str, Any]:
    """Evaluate a self-reported Rule 3 review checklist.

    True means the company reports that the element is present; False means
    the company reports it is absent; None means unknown/not supplied.
    This function does not inspect documents or determine legal compliance.
    """
    if not isinstance(company_facts, dict):
        raise ValueError("company_facts must be an object.")
    if not isinstance(assessment_date, date):
        raise ValueError("assessment_date must be a date.")

    checklist = []
    missing_information = []
    potential_actions = []

    for fact_key, item in RULE_3_CHECKS.items():
        value = company_facts.get(fact_key)
        if value is True:
            status = "REPORTED_PRESENT"
            explanation = "The company reports that this notice element is present."
        elif value is False:
            status = "REPORTED_MISSING"
            explanation = "The company reports that this notice element is missing."
            potential_actions.append({
                "action": item["action"],
                "legal_reference": item["legal_reference"],
                "fact": fact_key,
            })
        else:
            status = "UNKNOWN"
            explanation = "The company has not provided enough information to assess this notice element."
            missing_information.append(fact_key)

        checklist.append({
            "fact": fact_key,
            "requirement": item["question"],
            "legal_reference": item["legal_reference"],
            "source_document": "Digital Personal Data Protection Rules, 2025 (G.S.R. 846(E))",
            "source_page": item["source_page"],
            "status": status,
            "company_answer": value if isinstance(value, bool) else None,
            "explanation": explanation,
        })

    reported_missing = [x for x in checklist if x["status"] == "REPORTED_MISSING"]
    reported_present = [x for x in checklist if x["status"] == "REPORTED_PRESENT"]

    if reported_missing:
        checklist_status = "REVIEW_REQUIRED"
    elif missing_information:
        checklist_status = "INCOMPLETE"
    else:
        checklist_status = "ALL_ELEMENTS_REPORTED_PRESENT"

    return {
        "provision_id": "DPDP-RULE-3",
        "title": "Notice given by Data Fiduciary to Data Principal",
        "assessment_date": assessment_date.isoformat(),
        "legal_state": "UNKNOWN",
        "legal_state_reason": (
            "This is a company-reported checklist, not a legal compliance conclusion. "
            "A definitive assessment requires review of the actual notice, verified legal sources, "
            "commencement and human legal interpretation."
        ),
        "checklist_status": checklist_status,
        "checklist_summary": {
            "total_checks": len(RULE_3_CHECKS),
            "reported_present": len(reported_present),
            "reported_missing": len(reported_missing),
            "unknown": len(missing_information),
        },
        "checklist": checklist,
        "missing_information": missing_information,
        "potential_actions": potential_actions,
        "limitations": [
            "Answers are supplied by the company and are not independently verified.",
            "This is a preliminary checklist mapped to Rule 3, not a complete legal interpretation.",
            "A reported present answer does not prove that the notice satisfies the law.",
            "The checklist does not yet inspect or authenticate uploaded documents.",
            "Human legal review is required before a definitive legal conclusion.",
        ],
    }
