
import copy
import json

import pytest

from legal_source_loader import (
    load_legal_sources,
    validate_legal_source,
)


def test_load_legal_sources_successfully():
    sources = load_legal_sources()

    assert len(sources) == 2

    source_ids = [
        source["source_id"]
        for source in sources
    ]

    assert "DPDP-ACT-COMMENCEMENT-2025" in source_ids
    assert "DPDP-RULES-2025" in source_ids


def test_duplicate_source_ids_are_rejected(tmp_path, monkeypatch):
    import legal_source_loader

    sources = load_legal_sources()

    duplicate_sources = copy.deepcopy(sources)
    duplicate_sources.append(copy.deepcopy(sources[0]))

    test_file = tmp_path / "legal_sources.json"

    test_file.write_text(
        json.dumps({"sources": duplicate_sources}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        legal_source_loader,
        "SOURCES_FILE",
        test_file,
    )

    with pytest.raises(ValueError, match="Duplicate source_id"):
        load_legal_sources()


def test_invalid_commencement_trigger_is_rejected():
    sources = load_legal_sources()

    invalid_source = copy.deepcopy(sources[0])

    invalid_source["commencement_schedule"][0]["trigger"] = (
        "INVALID_TRIGGER"
    )

    with pytest.raises(
        ValueError,
        match="Invalid commencement trigger",
    ):
        validate_legal_source(invalid_source)


def test_unreviewed_source_cannot_be_verified():
    sources = load_legal_sources()

    invalid_source = copy.deepcopy(sources[0])

    invalid_source["verification_status"] = "VERIFIED"

    with pytest.raises(
        ValueError,
        match="requires completed human review",
    ):
        validate_legal_source(invalid_source)


def test_verified_source_requires_both_confirmations():
    sources = load_legal_sources()

    invalid_source = copy.deepcopy(sources[0])

    invalid_source["verification_status"] = "VERIFIED"
    invalid_source["human_review"] = {
        "status": "COMPLETED",
        "reviewer": "Test Reviewer",
        "reviewed_at": "2026-11-05",
        "official_source_confirmed": True,
        "legal_interpretation_confirmed": False,
    }

    with pytest.raises(
        ValueError,
        match="requires completed human review",
    ):
        validate_legal_source(invalid_source)
