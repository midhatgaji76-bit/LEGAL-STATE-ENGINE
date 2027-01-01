from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import api
import legal_commencement_evaluator as commencement
from document_evidence_analyzer import analyze_document, DocumentError, MAX_BYTES
from dpdp_rule3_assessor import RULE_3_CHECKS


NOTICE = """This notice is understandable independently on its own.
This notice uses clear and plain language.
This notice gives a fair account for specific and informed consent.
We collect personal data including name and email.
We process data for each purpose to provide account access.
Processing enables services for your account.
Visit our website at https://example.com.
Contact our email for consent withdrawal.
Withdraw consent using the settings button.
Withdrawing consent is as easy as giving consent.
Exercise your rights through the portal.
File a complaint to the Board through its website."""


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(api, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.delenv("LSE_REVIEWER_TOKEN", raising=False)
    with TestClient(api.app) as first, TestClient(api.app) as second:
        yield first, second


def create(client, facts=None):
    response = client.post("/assess", json={
        "provision_id": "DPDP-RULE-3", "assessment_date": "2026-12-01",
        "company_facts": facts if facts is not None else {
            "company_name": "Example", "business_type": "Technology / Software",
            **dict.fromkeys(RULE_3_CHECKS, True),
        },
    })
    assert response.status_code == 200, response.text
    return response.json()


def upload(client, assessment_id, name, data):
    return client.post("/documents/analyze-rule3", data={"assessment_id": assessment_id},
                       files={"file": (name, data, "application/octet-stream")})


def test_complete_notice_and_report_roundtrip(clients):
    first, _ = clients
    result = create(first)
    ident = result["assessment_id"]
    response = upload(first, ident, "notice.txt", NOTICE.encode())
    assert response.status_code == 200, response.text
    data = response.json()
    assert all(data["document_analysis"]["matches"].values())
    assert len(data["result"]["findings"]) == 12
    assert all(f["legal_state"] == f["applicability_state"] == "UNKNOWN" for f in data["result"]["findings"])
    saved = first.get("/assessments/" + ident).json()
    assert saved["result"] == data["result"]
    assert saved["document_analysis"] == data["document_analysis"]
    assert first.get("/assessments").json()["count"] == 1
    report = first.get("/assessments/" + ident + "/report")
    assert report.status_code == 200
    assert "attachment" in report.headers["content-disposition"]
    assert report.text.count("<section>") == 15
    assert "UNKNOWN" in report.text and "G.S.R. 846(E)" in report.text
    assert "13 May 2027" not in report.text
    assert "_owner" not in saved


def test_missing_elements_and_unknown_answers(clients):
    first, _ = clients
    result = create(first, {"company_name": "Example", "purposes_specified": False,
                            "notice_is_independent": None})
    data = upload(first, result["assessment_id"], "notice.txt", b"We collect personal data including email.").json()
    by_key = {f["fact"]: f for f in data["result"]["findings"]}
    assert by_key["purposes_specified"]["reported_state"] == "FALSE"
    assert by_key["notice_is_independent"]["reported_state"] == "UNKNOWN"
    assert by_key["purposes_specified"]["legal_state"] == "UNKNOWN"
    assert by_key["purposes_specified"]["missing_information"]
    assert by_key["purposes_specified"]["actions"]


def test_unrelated_and_negated_keywords_do_not_match():
    text = b"Example: withdraw consent using the settings button. We do not explain how to withdraw consent in settings. The board game lets you file complaints."
    matches = analyze_document("notice.txt", text)["matches"]
    assert not matches["consent_withdrawal_method_explained"]
    assert not matches["board_complaint_method_explained"]


@pytest.mark.parametrize("name,content,message", [
    ("empty.txt", b"", "empty"),
    ("bad.exe", b"hello", "Choose"),
    ("large.txt", b"x" * (MAX_BYTES + 1), "10 MB"),
    ("bad.txt", b"\xff\xfe", "UTF-8"),
    ("bad.pdf", b"%PDF-corrupt", "could not be read"),
    ("bad.docx", b"not a zip", "extension"),
    ("wrong.txt", b"%PDF-1.4", "extension"),
])
def test_invalid_uploads(clients, name, content, message):
    first, _ = clients
    ident = create(first)["assessment_id"]
    response = upload(first, ident, name, content)
    assert response.status_code in (413, 422)
    assert message in response.json()["detail"]
    assert "document_analysis" not in first.get("/assessments/" + ident).json()


def test_image_only_pdf_is_helpful(clients):
    first, _ = clients
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    response = upload(first, create(first)["assessment_id"], "scan.pdf", buf.getvalue())
    assert response.status_code == 422
    assert "OCR" in response.json()["detail"]


def test_pdf_page_numbers_and_deduplication():
    writer = PdfWriter()
    for text in ["Unrelated text", "Withdraw consent using the settings button."]:
        page = writer.add_blank_page(width=400, height=400)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(("BT /F1 12 Tf 20 100 Td (" + text + ") Tj ET").encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    buf = BytesIO()
    writer.write(buf)
    analysis = analyze_document("notice.pdf", buf.getvalue())
    assert analysis["metadata"]["page_count"] == 2
    assert analysis["matches"]["consent_withdrawal_method_explained"][0]["page"] == 2
    duplicate = analyze_document("notice.txt", (NOTICE + "\n\n" + NOTICE).encode())
    original = analyze_document("notice.txt", NOTICE.encode())
    assert duplicate["matches"]["consent_withdrawal_method_explained"] == original["matches"]["consent_withdrawal_method_explained"]


def test_docx_and_path_traversal(clients):
    first, _ = clients
    doc = Document()
    doc.add_paragraph("Withdraw consent using the settings button.")
    buf = BytesIO()
    doc.save(buf)
    ident = create(first)["assessment_id"]
    response = upload(first, ident, "../../private/notice.docx", buf.getvalue())
    assert response.status_code == 200
    assert response.json()["document_analysis"]["metadata"]["filename"] == "notice.docx"


def test_session_isolation_and_deletion(clients):
    first, second = clients
    ident = create(first)["assessment_id"]
    assert second.get("/assessments").json()["count"] == 0
    for path in ("/assessments/" + ident, "/assessments/" + ident + "/report"):
        assert second.get(path).status_code == 404
    assert upload(second, ident, "notice.txt", b"hello").status_code == 404
    assert second.delete("/assessments/" + ident).status_code == 404
    assert first.delete("/assessments/" + ident).status_code == 200
    assert first.get("/assessments/" + ident).status_code == 404


def test_source_review_requires_configured_token(clients, monkeypatch):
    first, _ = clients
    body = {"reviewer": "Someone", "official_source_confirmed": True,
            "legal_interpretation_confirmed": True}
    path = "/sources/DPDP-RULES-2025/review"
    assert first.post(path, json=body).status_code == 403
    monkeypatch.setenv("LSE_REVIEWER_TOKEN", "secret")
    assert first.post(path, json=body, headers={"X-Reviewer-Token": "wrong"}).status_code == 403


def test_rule3_never_calculates_commencement_even_with_verified_source(monkeypatch):
    source = {"source_id": "DPDP-RULES-2025", "title": "Rules", "notification_reference": "G.S.R. 846(E)",
              "verification_status": "VERIFIED", "publication_date": "2025-11-14",
              "human_review": {"status": "COMPLETED", "reviewer": "Test", "reviewed_at": "2026-01-01",
                               "official_source_confirmed": True, "legal_interpretation_confirmed": True},
              "commencement_schedule": [{"provisions": ["Rule 3"], "trigger": "EIGHTEEN_MONTHS_AFTER_PUBLICATION"}]}
    monkeypatch.setattr(commencement, "load_legal_sources", lambda: [source])
    result = commencement.evaluate_source_commencement(date(2030, 1, 1), "DPDP-RULES-2025", "Rule 3")
    assert result["commencement_status"] == "UNKNOWN"
    assert "calculated_commencement_date" not in result["evidence"]


def test_not_in_force_never_means_false():
    from legal_state_engine import evaluate_legal_state
    result = evaluate_legal_state(date(2026, 1, 1), "NOT_IN_FORCE", {"fact": False}, ["fact"], "fact", True)
    assert result["legal_state"] == "UNKNOWN"


def test_html_escapes_business_and_excerpts(clients):
    first, _ = clients
    ident = create(first, {"company_name": "<script>alert(1)</script>"})["assessment_id"]
    upload(first, ident, "notice.txt", b"Withdraw consent using the settings button <script>bad</script>.")
    report = first.get("/assessments/" + ident + "/report").text
    assert "<script>" not in report
    assert "&lt;script&gt;" in report


def test_origin_and_invalid_facts_rejected(clients):
    first, _ = clients
    assert first.post("/assess", headers={"Origin": "https://evil.example"}, json={}).status_code == 403
    response = first.post("/assess", json={"provision_id": "DPDP-RULE-3",
        "assessment_date": "2026-12-01", "company_facts": {"purposes_specified": "yes"}})
    assert response.status_code == 422


def test_expired_owned_records_are_removed_on_access(clients):
    first, _ = clients
    ident = create(first)["assessment_id"]
    records = json.loads(api.HISTORY_FILE.read_text(encoding="utf-8"))
    records[0]["created_at"] = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
    api.HISTORY_FILE.write_text(json.dumps(records), encoding="utf-8")
    assert first.get("/assessments/" + ident).status_code == 404
    assert json.loads(api.HISTORY_FILE.read_text(encoding="utf-8")) == []
