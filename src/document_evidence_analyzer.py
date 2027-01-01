"""Deterministic, conservative keyword discovery. Matches are review leads only."""
from io import BytesIO
from pathlib import PurePosixPath
import re
import zipfile
import logging

from docx import Document
from pypdf import PdfReader

# Parser diagnostics may contain document fragments.
logging.getLogger("pypdf").setLevel(logging.CRITICAL + 1)

MAX_BYTES = 10 * 1024 * 1024
DISCLAIMER = (
    "Keyword match ≠ legal compliance. Missing keyword ≠ non-compliance. "
    "Preliminary results require qualified human legal review."
)

# Require context in the same sentence or paragraph. These are intentionally
# narrow English-language signals and do not establish the truth of a claim.
PATTERNS = {
    "notice_is_independent": (r"\bnotice\b", r"\b(independently|standalone|stand.alone|on its own)\b"),
    "notice_uses_clear_plain_language": (r"\bnotice\b", r"\b(clear and plain language|plain language)\b"),
    "notice_gives_fair_account": (r"\bnotice\b", r"\b(specific and informed consent|fair account)\b"),
    "personal_data_itemised": (r"\b(personal data|personal information)\b", r"\b(name|email|phone|address|collect|include)\b"),
    "purposes_specified": (r"\b(process|processing|use|collect|collected)\b", r"\b(purpose|purposes|to provide|to deliver|to process|to verify)\b"),
    "goods_services_or_uses_described": (r"\b(processing|personal data|information)\b", r"\b(provides?|delivers?|enables?|provided|enabled)\b", r"\b(service|services|goods|account|delivery)\b"),
    "website_or_app_link_provided": (r"https?://[^\s]+", r"\b(website|app|access|visit|portal)\b"),
    "other_means_described": (r"\b(email|phone|helpline|contact)\b", r"\b(withdraw|rights|complaint|consent)\b"),
    "consent_withdrawal_method_explained": (r"\b(withdraw|withdrawal|withdrawing)\b", r"\b(consent)\b", r"\b(settings|click|email|portal|account|button|contact)\b"),
    "withdrawal_ease_comparable": (r"\b(withdraw|withdrawal|withdrawing)\b", r"\b(consent)\b", r"\b(as easy as|equally easy|comparable)\b"),
    "rights_exercise_method_explained": (r"\b(rights)\b", r"\b(exercise|request|access|correct|erasure)\b", r"\b(email|portal|contact|settings|submit)\b"),
    "board_complaint_method_explained": (r"\b(data protection board|to (?:the )?board|board complaints?)\b", r"\b(complaint|complain|complaints)\b", r"\b(submit|file|website|portal|at|through)\b"),
}


class DocumentError(ValueError):
    pass


def extract_pages(filename: str, content: bytes) -> tuple[str, list[tuple[int | None, str]]]:
    if not content:
        raise DocumentError("The file is empty. Choose a notice containing text.")
    if len(content) > MAX_BYTES:
        raise DocumentError("The file exceeds the 10 MB limit.")
    extension = PurePosixPath(filename).suffix.lower()
    if extension not in {".txt", ".pdf", ".docx"}:
        raise DocumentError("Choose a PDF, DOCX or UTF-8 TXT file.")
    try:
        if extension == ".txt":
            if content.startswith((b"%PDF", b"PK\x03\x04")):
                raise DocumentError("File contents do not match the TXT extension.")
            text = content.decode("utf-8-sig")
            if "\x00" in text:
                raise DocumentError("TXT must contain UTF-8 text without null bytes.")
            pages = [(None, text)]
        elif extension == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise DocumentError("File contents do not match the PDF extension.")
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise DocumentError("Encrypted PDFs are unsupported. Upload an unlocked copy.")
            if len(reader.pages) > 200:
                raise DocumentError("PDFs must contain at most 200 pages.")
            pages = [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        else:
            if not content.startswith(b"PK\x03\x04"):
                raise DocumentError("File contents do not match the DOCX extension.")
            with zipfile.ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 2000 or sum(e.file_size for e in entries) > 40 * 1024 * 1024:
                    raise DocumentError("The DOCX expands beyond the safe document limit.")
                if any(e.flag_bits & 1 for e in entries):
                    raise DocumentError("Encrypted DOCX files are unsupported.")
            doc = Document(BytesIO(content))
            paragraphs = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    paragraphs.append(" ".join(cell.text for cell in row.cells))
            pages = [(None, "\n".join(paragraphs))]
    except DocumentError:
        raise
    except UnicodeDecodeError as exc:
        raise DocumentError("TXT must use UTF-8 encoding.") from exc
    except Exception as exc:
        raise DocumentError("The document could not be read. Check that it is a valid, uncorrupted file.") from exc
    if not any(text.strip() for _, text in pages):
        raise DocumentError("No selectable text found. For scanned PDFs, run OCR and upload a searchable copy.")
    if sum(len(text) for _, text in pages) > 2_000_000:
        raise DocumentError("Extracted text exceeds the safe processing limit.")
    return extension[1:].upper(), pages


def analyze_document(filename: str, content: bytes) -> dict:
    kind, pages = extract_pages(filename, content)
    matches = {key: [] for key in PATTERNS}
    seen = {key: set() for key in PATTERNS}
    for page, text in pages:
        # Separate paragraphs and sentences without splitting URLs or decimals.
        for segment in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text):
            segment = " ".join(segment.split())
            if not segment or len(segment) > 2000:
                continue
            if re.search(r"\b(example(?![.\w])|sample|test|unrelated|does not|do not|never|not provide|not explain|no longer)\b", segment, re.I):
                continue
            for key, patterns in PATTERNS.items():
                if len(matches[key]) >= 3:
                    continue
                if all(re.search(pattern, segment, re.I) for pattern in patterns):
                    excerpt = segment[:360]
                    fingerprint = excerpt.casefold()
                    if fingerprint not in seen[key]:
                        seen[key].add(fingerprint)
                        matches[key].append({"excerpt": excerpt, "page": page})
    safe_name = re.sub(r"[^\w. -]", "_", filename.replace("\\", "/").split("/")[-1])[:120]
    return {
        "metadata": {"filename": safe_name, "type": kind, "size_bytes": len(content),
                     "page_count": len(pages) if kind == "PDF" else None},
        "method": "DETERMINISTIC_KEYWORD_MATCHING",
        "matches": matches,
        "disclaimer": DISCLAIMER,
    }
