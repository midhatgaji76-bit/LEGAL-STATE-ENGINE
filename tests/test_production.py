from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import api
import operations
import production_store as store
import backup
from cryptography.fernet import Fernet
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from io import BytesIO
from safe_documents import analyze_safely, DocumentError


def test_isolated_parser_and_invalid_file():
    result = analyze_safely("notice.txt", b"Withdraw consent using the settings button.")
    assert result["matches"]["consent_withdrawal_method_explained"]
    with pytest.raises(DocumentError):
        analyze_safely("bad.pdf", b"not a PDF")


def test_production_requires_configuration(monkeypatch):
    monkeypatch.setenv("LSE_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        operations.validate_config()


def test_privacy_notice_escapes_operator(monkeypatch):
    monkeypatch.setenv("LSE_PRIVACY_CONTROLLER", "<script>alert(1)</script>")
    with TestClient(api.app) as client:
        response = client.get("/privacy")
    assert "&lt;script&gt;" in response.text
    assert "<script>alert" not in response.text


@pytest.fixture
def pg(monkeypatch):
    url = os.environ.get("LSE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set LSE_TEST_DATABASE_URL to a disposable PostgreSQL database.")
    monkeypatch.setenv("DATABASE_URL", url)
    store.initialize()
    return store


def test_postgres_owner_scoping_and_expiry(pg):
    owner = uuid.uuid4().hex + uuid.uuid4().hex
    other = uuid.uuid4().hex + uuid.uuid4().hex
    ident = str(uuid.uuid4())
    record = {"assessment_id": ident, "_owner": owner, "created_at": datetime.now(timezone.utc).isoformat(),
              "request": {"provision_id": "DPDP-RULE-3"}, "result": {}}
    try:
        pg.create(record)
        assert pg.get(ident, other) is None
        assert pg.get(ident, owner)["assessment_id"] == ident
        assert len(pg.list_owned(owner)) == 1
        record["result"] = {"updated": True}
        assert pg.update(record)
        assert pg.get(ident, owner)["result"]["updated"]
        assert not pg.delete(ident, other)
        assert pg.delete(ident, owner)
        record["created_at"] = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        pg.create(record)
        assert pg.get(ident, owner) is None
        assert pg.cleanup() >= 1
    finally:
        pg.delete(ident, owner)


def test_postgres_rate_limit_is_atomic(pg):
    key = "test:" + uuid.uuid4().hex
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: pg.allow_rate(key, 4, 3600), range(12)))
        assert sum(results) == 4
    finally:
        with pg.connect() as conn:
            conn.execute("DELETE FROM lse_rate_limits WHERE key=%s", (key,))


def test_postgres_http_roundtrip(pg, monkeypatch):
    monkeypatch.setenv("LSE_ENV", "production")
    monkeypatch.setenv("LSE_SESSION_SECRET", "test-secret-" * 4)
    monkeypatch.setenv("LSE_PUBLIC_ORIGIN", "https://example.test")
    for key in ("LSE_PRIVACY_CONTACT", "LSE_PRIVACY_CONTROLLER", "LSE_PRIVACY_HOSTING", "LSE_BACKUP_RETENTION"):
        monkeypatch.setenv(key, "Test configuration")
    with TestClient(api.app, base_url="https://example.test") as first, TestClient(
            api.app, base_url="https://example.test") as second:
        response = first.post("/assess", json={"provision_id": "DPDP-RULE-3",
            "assessment_date": "2026-12-01", "company_facts": {"company_name": "Test"}})
        assert response.status_code == 200, response.text
        assert "secure" in response.headers["set-cookie"].lower()
        ident = response.json()["assessment_id"]
        try:
            assert second.get("/assessments/" + ident).status_code == 404
            assert first.get("/assessments/" + ident).status_code == 200
            assert first.get("/ready").status_code == 200
            assert first.post("/sources/DPDP-RULES-2025/review", json={
                "reviewer": "Test", "official_source_confirmed": True,
                "legal_interpretation_confirmed": True}).status_code == 403
        finally:
            first.delete("/assessments/" + ident)


def test_encrypted_backup_and_restore(pg, monkeypatch):
    class Bucket:
        def __init__(self):
            self.objects = {}
        def put_object(self, **kwargs):
            self.objects[kwargs["Key"]] = kwargs["Body"]
            assert kwargs["ServerSideEncryption"] == "AES256"
        def get_object(self, **kwargs):
            return {"Body": BytesIO(self.objects[kwargs["Key"]])}
    bucket = Bucket()
    monkeypatch.setattr(backup.boto3, "client", lambda _: bucket)
    monkeypatch.setenv("LSE_BACKUP_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("LSE_BACKUP_BUCKET", "test-only")
    name = "lse_restore_" + uuid.uuid4().hex
    url = os.environ["DATABASE_URL"]
    target = make_conninfo(**{**conninfo_to_dict(url), "dbname": name})
    monkeypatch.setenv("RESTORE_DATABASE_URL", target)
    with psycopg_connection_autocommit(url) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        key = backup.backup()
        assert not bucket.objects[key].startswith(b"PGDMP")
        backup.restore(key)
        with psycopg_connection_autocommit(target) as conn:
            assert conn.execute("SELECT count(*) FROM lse_assessments").fetchone()[0] >= 0
    finally:
        with psycopg_connection_autocommit(url) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def psycopg_connection_autocommit(url):
    import psycopg
    return psycopg.connect(url, autocommit=True)
