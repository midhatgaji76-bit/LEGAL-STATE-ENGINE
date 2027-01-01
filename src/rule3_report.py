"""Conservative Rule 3 findings and a self-contained, escaped HTML report."""
from html import escape
from dpdp_rule3_assessor import RULE_3_CHECKS
from document_evidence_analyzer import DISCLAIMER


def synthesize_findings(facts, analysis, commencement):
    matches = (analysis or {}).get("matches", {})
    findings = []
    for key, check in RULE_3_CHECKS.items():
        value = facts.get(key)
        reported = "TRUE" if value is True else "FALSE" if value is False else "UNKNOWN"
        excerpts = matches.get(key, [])
        missing = []
        if reported == "UNKNOWN":
            missing.append("Confirm the business's answer to this question.")
        if not analysis:
            missing.append("Upload the relevant privacy notice.")
        elif not excerpts:
            missing.append("Locate and review the relevant passage manually.")
        if reported == "FALSE" and excerpts:
            missing.append("Resolve the difference between the answer and the keyword lead.")
        if key in {"notice_is_independent", "notice_uses_clear_plain_language",
                   "notice_gives_fair_account", "withdrawal_ease_comparable"}:
            missing.append("Review the notice and actual user journey in context.")
        missing.append("Obtain qualified review of the source, commencement and applicability.")
        findings.append({
            "fact": key, "requirement": check["question"], "reference": check["legal_reference"],
            "legal_provision": "DPDP-RULE-3", "legal_version": "DPDP-RULES-2025",
            "effective_date": None, "commencement_status": commencement.get("commencement_status", "UNKNOWN"),
            "legal_obligation": check["question"],
            "company_answer": value if isinstance(value, bool) else None,
            "reported_state": reported, "applicability_state": "UNKNOWN", "legal_state": "UNKNOWN",
            "evidence": excerpts, "missing_information": missing,
            "reasoning": "The answer is self-reported. Keyword leads cannot establish legal sufficiency. "
                         "Commencement and legal interpretation remain subject to human review.",
            "actions": [check["action"], "Have a qualified reviewer assess the answer and any excerpts."],
        })
    return findings


def render_report(record):
    request = record["request"]
    facts = request["company_facts"]
    result = record["result"]
    findings = result.get("findings", [])
    analysis = record.get("document_analysis")
    def e(value):
        return escape(str(value if value is not None else "Not provided"), quote=True)
    def listing(values):
        return "<ul>" + "".join("<li>" + e(v) + "</li>" for v in values) + "</ul>" if values else "<p>None recorded.</p>"
    def pairs(items):
        return "<dl>" + "".join("<dt>" + e(k) + "</dt><dd>" + e(v) + "</dd>" for k, v in items) + "</dl>"
    sections = []
    def section(title, body):
        sections.append("<section><h2>" + e(title) + "</h2>" + body + "</section>")
    section("Business information", pairs((k, facts.get(k)) for k in
            ("company_name", "business_type", "website", "personal_data_context")))
    section("Assessment date", "<p>" + e(request["assessment_date"]) + "</p>")
    section("Legal provisions", "<p>Digital Personal Data Protection Act, 2023 and Digital Personal Data "
            "Protection Rules, 2025, Rule 3. Mapping is preliminary.</p>")
    section("Legal source and version", pairs([
        ("Rules", "G.S.R. 846(E), dated 13 November 2025"),
        ("Recorded electronic publication", "14 November 2025"),
        ("Legal version", "2025 Rules / 2023 Act; review pending"),
        ("Source verification", result.get("source_status", "NEEDS_REVIEW")),
        ("Commencement", "UNKNOWN — pending human legal verification"),
    ]))
    section("All 12 assessment answers", pairs((f["requirement"],
            "Yes" if f["company_answer"] is True else "No" if f["company_answer"] is False else "Don't know")
            for f in findings))
    section("Uploaded document metadata", pairs((analysis or {}).get("metadata", {}).items()))
    section("Evidence discovered per area", listing(
        f"{f['reference']} · {f['requirement']} — {len(f['evidence'])} keyword lead(s)" for f in findings))
    section("Excerpts and page references", listing(
        f"{f['reference']} · {'Page ' + str(m['page']) if m['page'] else 'Page unavailable'}: {m['excerpt']}"
        for f in findings for m in f["evidence"]))
    section("Legal states", pairs((f["requirement"], "Legal state " + f["legal_state"] +
            " · Applicability " + f["applicability_state"] + " · Reported answer " + f["reported_state"])
            for f in findings))
    section("Finding explanations", "".join("<article><h3>" + e(f["requirement"]) + "</h3><p>" +
            e(f["reasoning"]) + "</p></article>" for f in findings))
    section("Missing facts and evidence", listing(
        f["reference"] + " — " + m for f in findings for m in f["missing_information"]))
    section("Recommended practical actions", listing(
        f["reference"] + " — " + a for f in findings for a in f["actions"]))
    section("Legal uncertainties", "<p>Rule 3 commencement remains UNKNOWN. Source, version, scope, "
            "and interpretation require human verification. No confirmed commencement date is provided.</p>")
    section("Human review requirements", "<p>Ask a qualified Indian privacy lawyer to verify the official "
            "Gazette and corrigendum, commencement, applicability, notice content and actual consent flows.</p>")
    section("Limitations and disclaimers", "<p>" + e(DISCLAIMER) +
            "</p><p>This report is a preliminary assessment aid and does not provide legal advice or certification.</p>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><title>Rule 3 assessment</title>"
            "<style>body{font:16px/1.55 system-ui;max-width:900px;margin:3rem auto;padding:0 1rem;color:#17283c}"
            "section{border-top:1px solid #ccd4df;padding:1rem 0;break-inside:avoid}dt{font-weight:650}"
            "dd{margin:0 0 .6rem;overflow-wrap:anywhere}li{overflow-wrap:anywhere}</style>"
            "<h1>Regulatory impact assessment</h1><p>India · DPDP Rule 3 · Preliminary report</p>"
            + "".join(sections) + "</html>")
