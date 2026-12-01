"""Phase 3 tests: saved snapshots load cleanly and stay within the allowlist."""

from __future__ import annotations

import json

import pytest

from app import load
from app.config import load_config, resolve_path


def test_load_all_returns_five_valid_documents() -> None:
    documents = load.load_all()

    assert len(documents) == 5
    for doc in documents:
        assert doc["text_chars"] > 200
        assert doc["html_sha256"]
        assert doc["doc_version"] == doc["fetched_at"][:10]
        assert doc["followed_links"] == 0


def test_manifest_excludes_full_html_but_keeps_stage_data() -> None:
    documents = load.load_all()
    manifest_path = load.write_manifest(documents)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["phase"] == 3
    assert manifest["loaded_count"] == 5
    assert manifest["followed_links_total"] == 0
    assert all("html_path" in doc for doc in manifest["documents"])
    assert all("html" not in doc for doc in manifest["documents"])


def test_missing_raw_artifact_is_rejected() -> None:
    bundle = load_config()
    bundle["sources"]["pages"][0] = {
        "id": "missing-page",
        "label": "Missing",
        "url": "https://groww.in/mutual-funds/not-present",
    }

    with pytest.raises(FileNotFoundError, match="Missing raw artifact"):
        load.load_all(bundle)


def test_loaded_document_text_is_readable() -> None:
    documents = load.load_all()
    elss = next(doc for doc in documents if doc["page_id"] == "hdfc-elss")

    assert "Lock-in" in elss["text"]
    assert "Fund benchmark" in elss["text"]
