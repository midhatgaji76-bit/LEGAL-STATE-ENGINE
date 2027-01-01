
from datetime import date, datetime, timezone, timedelta
from functools import wraps
from functools import lru_cache
from pathlib import Path
import json
import sys
import uuid
import hashlib
import hmac
import os
import secrets
import base64
import asyncio
import time
from threading import RLock

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form, Header, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, ConfigDict

SRC_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SRC_DIR.parent

FRONTEND_FILE = PROJECT_DIR / "frontend" / "index.html"
OUTPUT_DIR = Path(os.environ.get("LSE_DATA_DIR", str(PROJECT_DIR / "outputs"))).resolve()
HISTORY_FILE = OUTPUT_DIR / "assessment_history.json"
SOURCE_REGISTRY_FILE = PROJECT_DIR / "legal_data" / "legal_sources.json"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from legal_rule_evaluator import evaluate_rule_by_id
from legal_source_loader import (
    load_legal_sources,
    validate_legal_source,
)
from legal_commencement_evaluator import evaluate_source_commencement
from dpdp_rule3_assessor import assess_dpdp_rule_3, RULE_3_CHECKS
from document_evidence_analyzer import analyze_document, DocumentError, MAX_BYTES, DISCLAIMER
from rule3_report import synthesize_findings, render_report
import production_store as store
import operations
from privacy_notice import privacy_html
from safe_documents import analyze_safely
import psycopg

app = FastAPI(title="Legal State Engine API", version="1.1.0", lifespan=operations.lifespan,
              docs_url=None if operations.production() else "/docs",
              redoc_url=None if operations.production() else "/redoc",
              openapi_url=None if operations.production() else "/openapi.json")

_history_lock = RLock()
_source_lock = RLock()
_key_lock = RLock()


@lru_cache(maxsize=8)
def session_secret(data_dir: str) -> bytes:
    encoded = os.environ.get("LSE_SESSION_SECRET_B64")
    if encoded:
        key = base64.b64decode(encoded, validate=True)
        if len(key) < 32:
            raise RuntimeError("The session key must contain at least 32 bytes.")
        return key
    configured = os.environ.get("LSE_SESSION_SECRET")
    if configured:
        if len(configured.encode()) < 32:
            raise RuntimeError("LSE_SESSION_SECRET must contain at least 32 bytes.")
        return configured.encode()
    directory = Path(data_dir)
    with _key_lock:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / ".session-key"
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            key = path.read_bytes()
        else:
            key = secrets.token_bytes(32)
            with os.fdopen(fd, "wb") as file:
                file.write(key)
        if len(key) < 32:
            raise RuntimeError("The session key file is invalid.")
        return key


def serialized_source_update(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _source_lock:
            return function(*args, **kwargs)
    return wrapped


def sign_session(value: str) -> str:
    return hmac.new(session_secret(str(OUTPUT_DIR)), value.encode(), hashlib.sha256).hexdigest()


@app.middleware("http")
async def session_and_security(request: Request, call_next):
    cookie = request.cookies.get("lse_session", "")
    parts = cookie.split(".")
    valid = (len(parts) == 2 and len(parts[0]) == 64
             and all(c in "0123456789abcdef" for c in parts[0])
             and len(parts[1]) == 64 and all(c in "0123456789abcdef" for c in parts[1])
             and hmac.compare_digest(sign_session(parts[0]), parts[1]))
    token = parts[0] if valid else secrets.token_hex(32)
    request.state.owner = hashlib.sha256(token.encode()).hexdigest()
    if request.url.path == "/documents/analyze-rule3" and request.method == "POST":
        length = request.headers.get("content-length")
        if not length or len(length) > 12 or not length.isascii() or not length.isdecimal():
            return JSONResponse({"detail": "A valid upload length is required."}, status_code=411)
        if int(length) > MAX_BYTES + 65536:
            return JSONResponse({"detail": "The file exceeds the 10 MB limit."}, status_code=413)
        receive = request._receive
        received = 0
        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BYTES + 65536:
                raise HTTPException(status_code=413, detail="Upload exceeds the size limit.")
            return message
        request._receive = limited_receive
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        expected_origin = operations.public_origin() if operations.production() else str(request.base_url).rstrip("/")
        if origin and origin.rstrip("/") != expected_origin:
            return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
    response = await call_next(request)
    if not valid:
        response.set_cookie("lse_session", token + "." + sign_session(token),
                            httponly=True, samesite="strict", max_age=30 * 86400,
                            secure=operations.production() or os.environ.get("LSE_SECURE_COOKIE") == "1")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.middleware("http")
async def production_controls(request: Request, call_next):
    started = time.monotonic()
    path = request.url.path
    if operations.production():
        if path not in {"/health", "/ready"}:
            from urllib.parse import urlparse
            hostname = urlparse(operations.public_origin()).hostname
            if request.url.scheme != "https" or request.url.hostname != hostname:
                return JSONResponse({"detail": "A trusted HTTPS connection is required."}, status_code=400)
        if path not in {"/health", "/ready", "/app.js", "/navigation.js", "/workflow.js", "/theme.css"}:
            address = request.client.host if request.client else "unknown"
            key = sign_session("rate:" + address)
            try:
                allowed = await asyncio.to_thread(store.allow_rate, "all:" + key, 120)
                if allowed and path == "/documents/analyze-rule3":
                    allowed = await asyncio.to_thread(store.allow_rate, "upload:" + key, 8)
            except psycopg.Error:
                operations.event("rate_store_unavailable")
                return JSONResponse({"detail": "Service temporarily unavailable."}, status_code=503)
            if not allowed:
                operations.event("rate_limited")
                return JSONResponse({"detail": "Too many requests. Try again shortly."},
                                    status_code=429, headers={"Retry-After": "60"})
        if request.method in {"POST", "PUT", "PATCH"} and path != "/documents/analyze-rule3":
            length = request.headers.get("content-length")
            if length and (not length.isascii() or not length.isdecimal() or len(length) > 10 or int(length) > 65536):
                return JSONResponse({"detail": "Request is too large."}, status_code=413)
            receive = request._receive
            size = 0
            async def bounded_receive():
                nonlocal size
                message = await receive()
                size += len(message.get("body", b""))
                if size > 65536:
                    raise HTTPException(413, "Request is too large.")
                return message
            request._receive = bounded_receive
    try:
        response = await call_next(request)
    except Exception as exc:
        if not operations.production():
            raise
        operations.event("request_failed", error_type=type(exc).__name__)
        return JSONResponse({"detail": "Service temporarily unavailable."}, status_code=500)
    if operations.production():
        route = request.scope.get("route")
        operations.event("request", route=getattr(route, "path", "unmatched"), status=response.status_code,
                         duration_ms=round((time.monotonic() - started) * 1000))
    return response


@app.exception_handler(psycopg.Error)
async def database_error(request, exc):
    operations.event("database_error", error_type=type(exc).__name__)
    return JSONResponse({"detail": "Service temporarily unavailable."}, status_code=503)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request, exc):
    return JSONResponse({"detail": "Invalid request. Check the submitted fields."}, status_code=422)


def require_reviewer(x_reviewer_token: str | None = Header(default=None)):
    if operations.production():
        raise HTTPException(403, "Production source records are updated through reviewed releases.")
    expected = os.environ.get("LSE_REVIEWER_TOKEN", "")
    if not expected or not x_reviewer_token or not hmac.compare_digest(expected.encode(), x_reviewer_token.encode()):
        raise HTTPException(status_code=403, detail="Source review is restricted to authorized reviewers.")


class AssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provision_id: str = Field(min_length=1, max_length=100)
    assessment_date: date
    company_facts: dict[str, object]


class SourceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer: str = Field(min_length=1, max_length=150)
    official_source_confirmed: bool
    legal_interpretation_confirmed: bool
    publication_date: date | None = None


def load_assessment_history():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not HISTORY_FILE.exists():
        return []

    try:
        with HISTORY_FILE.open("r", encoding="utf-8") as file:
            history = json.load(file)

        if not isinstance(history, list):
            raise ValueError("Assessment history must be a JSON list.")

        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        retained = []
        for record in history:
            if record.get("_owner"):
                try:
                    created = datetime.fromisoformat(record["created_at"])
                    if created.tzinfo is None or created < cutoff:
                        continue
                except (KeyError, TypeError, ValueError):
                    continue
            retained.append(record)
        if len(retained) != len(history):
            save_assessment_history(retained)
        return retained

    except (json.JSONDecodeError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read assessment history: {error}",
        ) from error


def save_assessment_history(history):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    temporary_file = HISTORY_FILE.with_suffix(".tmp")

    try:
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(
                history,
                file,
                indent=4,
                ensure_ascii=False,
            )

        temporary_file.replace(HISTORY_FILE)

    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not save assessment history: {error}",
        ) from error


def read_legal_sources():
    try:
        return load_legal_sources()

    except (FileNotFoundError, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not load legal source registry: {error}",
        ) from error


def save_legal_source_registry(data):
    """Save the source registry atomically."""

    temporary_file = SOURCE_REGISTRY_FILE.with_suffix(".tmp")

    try:
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False,
            )

        temporary_file.replace(SOURCE_REGISTRY_FILE)

    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not save legal source registry: {error}",
        ) from error


@app.get("/")
def home():
    if not FRONTEND_FILE.exists():
        raise HTTPException(
            status_code=500,
            detail="Dashboard file not found in the frontend folder.",
        )

    return FileResponse(FRONTEND_FILE)


@app.get("/workflow.js", include_in_schema=False)
def workflow_script():
    return FileResponse(PROJECT_DIR / "frontend" / "workflow.js", media_type="text/javascript")


@app.get("/app.js", include_in_schema=False)
@app.get("/navigation.js", include_in_schema=False)
@app.get("/theme.css", include_in_schema=False)
def frontend_asset(request: Request):
    name = request.url.path.lstrip("/")
    media_type = "text/css" if name == "theme.css" else "text/javascript"
    return FileResponse(PROJECT_DIR / "frontend" / name, media_type=media_type)


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/ready")
def ready():
    if store.enabled():
        try:
            if not store.healthy():
                raise RuntimeError("Database unavailable")
        except (psycopg.Error, RuntimeError):
            raise HTTPException(503, "Database unavailable.")
    elif operations.production():
        raise HTTPException(503, "Database required.")
    return {"status": "ready"}


@app.get("/privacy", include_in_schema=False)
def privacy():
    return HTMLResponse(privacy_html())


# --------------------------------------------------
# LEGAL SOURCE REGISTRY
# --------------------------------------------------

@app.get("/sources")
def get_legal_source_registry():
    sources = read_legal_sources()

    verified_count = sum(
        1 for source in sources
        if source.get("verification_status") == "VERIFIED"
    )

    unverified_count = sum(
        1 for source in sources
        if source.get("verification_status") == "UNVERIFIED"
    )

    needs_review_count = sum(
        1 for source in sources
        if source.get("verification_status") == "NEEDS_REVIEW"
    )

    return {
        "count": len(sources),
        "verified_count": verified_count,
        "unverified_count": unverified_count,
        "needs_review_count": needs_review_count,
        "sources": sources,
        "notice": (
            "Source records are not automatically verified. "
            "Legal verification requires documented human review."
        ),
    }


@app.get("/sources/{source_id}")
def get_legal_source(source_id: str):
    sources = read_legal_sources()

    for source in sources:
        if source.get("source_id") == source_id:
            return source

    raise HTTPException(
        status_code=404,
        detail="Legal source not found.",
    )


@app.post("/sources/{source_id}/review")
@serialized_source_update
def submit_legal_source_review(
    source_id: str,
    request: SourceReviewRequest,
    authorized=Depends(require_reviewer),
):
    """
    Record a human review of a legal source.

    A source becomes VERIFIED only when both confirmations are true.
    This endpoint records the reviewer's declaration; it does not
    independently establish that the legal source is accurate.
    """

    try:
        with SOURCE_REGISTRY_FILE.open("r", encoding="utf-8") as file:
            registry_data = json.load(file)

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=500,
            detail="Legal source registry file was not found.",
        ) from error

    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read legal source registry: {error}",
        ) from error

    if (
        not isinstance(registry_data, dict)
        or not isinstance(registry_data.get("sources"), list)
    ):
        raise HTTPException(
            status_code=500,
            detail="Legal source registry has an invalid structure.",
        )

    source = next(
        (
            item
            for item in registry_data["sources"]
            if item.get("source_id") == source_id
        ),
        None,
    )

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Legal source not found.",
        )

    reviewer_name = request.reviewer.strip()

    if not reviewer_name:
        raise HTTPException(
            status_code=422,
            detail="Reviewer name cannot be blank.",
        )

    both_confirmations_complete = (
        request.official_source_confirmed
        and request.legal_interpretation_confirmed
    )

    reviewed_at = datetime.now(timezone.utc).isoformat()

    review_record = {
        "status": (
            "COMPLETED"
            if both_confirmations_complete
            else "PENDING"
        ),
        "reviewer": reviewer_name,
        "reviewed_at": reviewed_at,
        "official_source_confirmed": request.official_source_confirmed,
        "legal_interpretation_confirmed": (
            request.legal_interpretation_confirmed
        ),
    }

    source["human_review"] = review_record

    if request.publication_date is not None:
        source["publication_date"] = request.publication_date.isoformat()

    if both_confirmations_complete:
        source["verification_status"] = "VERIFIED"
        message = (
            "Both human-review confirmations were recorded. "
            "The source status is now VERIFIED."
        )
    else:
        source["verification_status"] = "NEEDS_REVIEW"
        message = (
            "The review was saved, but both confirmations are not complete. "
            "The source remains unavailable for definitive legal assessment."
        )

    try:
        validate_legal_source(source)

    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail=f"Review record failed validation: {error}",
        ) from error

    save_legal_source_registry(registry_data)

    return {
        "message": message,
        "source_id": source_id,
        "verification_status": source["verification_status"],
        "human_review": source["human_review"],
        "publication_date": source.get("publication_date"),
        "notice": (
            "This status records the reviewer's confirmations. "
            "The system does not independently verify legal accuracy."
        ),
    }


# --------------------------------------------------
# REGULATORY ASSESSMENTS
# --------------------------------------------------

@app.post("/assess")
def assess(request: AssessmentRequest, http_request: Request):
    if operations.production() and request.provision_id != "DPDP-RULE-3":
        raise HTTPException(422, "Only Rule 3 assessments are available in production.")
    try:
        if request.provision_id == "DPDP-RULE-3":

            facts = request.company_facts
            allowed = set(RULE_3_CHECKS) | {"company_name", "business_type", "website", "personal_data_context"}
            if set(facts) - allowed:
                raise HTTPException(422, "Unrecognized business fields.")
            for key in RULE_3_CHECKS:
                if facts.get(key) is not None and type(facts[key]) is not bool:
                    raise HTTPException(422, "Rule 3 answers must be Yes, No or unknown.")
            for key in ("company_name", "business_type", "website", "personal_data_context"):
                value = facts.get(key)
                if value is not None and (not isinstance(value, str) or len(value) > 500):
                    raise HTTPException(422, "Business fields must be short text.")
            # Run the individual Rule 3 checklist checks.
            result = assess_dpdp_rule_3(
                company_facts=request.company_facts,
                assessment_date=request.assessment_date,
            )

            # Evaluate commencement separately from the checklist.
            commencement = evaluate_source_commencement(
                assessment_date=request.assessment_date,
                source_id="DPDP-RULES-2025",
                provision="Rule 3",
            )

            result["commencement"] = commencement
            result["source_status"] = commencement.get("evidence", {}).get("verification_status", "UNVERIFIED")
            result["findings"] = synthesize_findings(request.company_facts, None, commencement)
            result["disclaimer"] = DISCLAIMER

            # A checklist answer cannot establish legal applicability.
            # Do not produce a definitive legal state from company answers.
            result["legal_state"] = "UNKNOWN"
            result["legal_state_reason"] = (
                "The checklist records company-reported information only. "
                "A definitive legal state requires verified legal sources, "
                "established commencement, and human legal interpretation."
            )

            result["evidence"] = {
                "provision_id": "DPDP-RULE-3",
                "commencement_evidence": commencement.get("evidence", {}),
                "company_answers_are_self_reported": True,
                "legal_source_verification_status": (
                    commencement.get("evidence", {}).get(
                        "verification_status",
                        "UNKNOWN",
                    )
                ),
            }

        else:
            # Preserve the existing evaluator for other provisions.
            result = evaluate_rule_by_id(
                provision_id=request.provision_id,
                assessment_date=request.assessment_date,
                commencement_status="UNKNOWN",
                company_facts=request.company_facts,
            )

        assessment_id = str(uuid.uuid4())
        if request.provision_id == "DPDP-RULE-3":
            result["assessment_id"] = assessment_id
        record = {
            "assessment_id": assessment_id,
            "_owner": http_request.state.owner,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "request": request.model_dump(mode="json"),
            "result": json.loads(json.dumps(result, default=str)),
        }
        if store.enabled():
            store.create(record)
        else:
            with _history_lock:
                history = load_assessment_history()
                history.insert(0, record)
                save_assessment_history(history)
        return result

    except HTTPException:
        raise

    except (KeyError, ValueError, TypeError) as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except (FileNotFoundError, OSError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Assessment could not access a required file: {error}",
        ) from error


def owned_record(history, assessment_id, owner):
    for record in history:
        if record.get("assessment_id") == assessment_id and record.get("_owner") == owner:
            return record
    raise HTTPException(404, "Assessment record not found.")


def public_record(record):
    return {key: value for key, value in record.items() if key != "_owner"}


def fetch_owned(ident, owner):
    if store.enabled():
        record = store.get(ident, owner)
        if record is None:
            raise HTTPException(404, "Assessment record not found.")
        return record
    with _history_lock:
        return owned_record(load_assessment_history(), ident, owner)


def persist_owned(record):
    if store.enabled():
        if not store.update(record):
            raise HTTPException(404, "Assessment record not found.")
    else:
        with _history_lock:
            history = load_assessment_history()
            old = owned_record(history, record["assessment_id"], record["_owner"])
            old.update(record)
            save_assessment_history(history)


@app.get("/assessments")
def get_assessments(request: Request):
    if store.enabled():
        records = [public_record(r) for r in store.list_owned(request.state.owner)]
    else:
        with _history_lock:
            records = [public_record(r) for r in load_assessment_history()
                       if r.get("_owner") == request.state.owner]
    return {"count": len(records), "assessments": records}


@app.get("/assessments/{assessment_id}")
def get_assessment(assessment_id: str, request: Request):
    return public_record(fetch_owned(assessment_id, request.state.owner))


@app.get("/assessments/{assessment_id}/report")
def download_report(assessment_id: str, request: Request):
    record = fetch_owned(assessment_id, request.state.owner)
    if record["request"]["provision_id"] != "DPDP-RULE-3":
        raise HTTPException(422, "HTML reports are available for Rule 3 assessments.")
    content = render_report(record)
    return HTMLResponse(content, headers={"Content-Disposition": 'attachment; filename="rule3-assessment.html"'})


@app.delete("/assessments/{assessment_id}")
def delete_assessment(assessment_id: str, request: Request):
    if store.enabled():
        if not store.delete(assessment_id, request.state.owner):
            raise HTTPException(404, "Assessment record not found.")
        return {"deleted": True}
    with _history_lock:
        history = load_assessment_history()
        record = owned_record(history, assessment_id, request.state.owner)
        history.remove(record)
        save_assessment_history(history)
    return {"deleted": True}


@app.post("/documents/analyze-rule3")
def analyze_rule3(request: Request, assessment_id: str = Form(...), file: UploadFile = File(...)):
    try:
        record = fetch_owned(assessment_id, request.state.owner)
        if record["request"]["provision_id"] != "DPDP-RULE-3":
            raise HTTPException(422, "Select a Rule 3 assessment.")
        filename = (file.filename or "").replace("\\", "/").split("/")[-1]
        content = file.file.read(MAX_BYTES + 1)
        try:
            analysis = analyze_safely(filename, content)
        except DocumentError as error:
            raise HTTPException(422, str(error)) from error
        record["document_analysis"] = analysis
        result = record["result"]
        result["findings"] = synthesize_findings(record["request"]["company_facts"], analysis,
                                                result["commencement"])
        persist_owned(record)
        return {"assessment_id": assessment_id, "document_analysis": analysis, "result": result}
    finally:
        file.file.close()




