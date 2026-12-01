"""Phase 6 tests: Chroma inputs, metadata, verification, and reporting."""

from __future__ import annotations

import pytest

from app import vector_db
from app.config import load_config


class FakeCollection:
    def __init__(self, ids: list[str]) -> None:
        self.ids = ids

    def count(self) -> int:
        return len(self.ids)

    def get(self, include: list[str] | None = None) -> dict[str, list[str]]:
        return {"ids": list(self.ids)}


class FakeQueryCollection(FakeCollection):
    def query(
        self,
        query_embeddings: list[list[float]],
        n_results: int,
        include: list[str],
    ) -> dict[str, object]:
        return {
            "ids": [["hdfc-large-cap::fees::000"]],
            "metadatas": [
                [
                    {
                        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                        "scheme_id": "hdfc-large-cap",
                        "section_path": "Fees & Expenses",
                        "doc_version": "2026-11-20",
                    }
                ]
            ],
            "documents": [["HDFC Large Cap Fund Direct Growth — Fees & Expenses"]],
            "distances": [[0.2]],
        }


def test_load_index_inputs_are_aligned() -> None:
    vectors, chunks = vector_db.load_index_inputs()

    assert vectors.ndim == 2
    assert vectors.shape[0] == len(chunks)
    assert all(chunk["chunk_id"] for chunk in chunks)


def test_build_metadatas_uses_only_approved_fields() -> None:
    chunks = [
        {
            "chunk_id": "chunk-1",
            "text": "ignored",
            "source_url": "https://groww.in/mutual-funds/example",
            "scheme_id": "example",
            "section_path": "Fees",
            "doc_version": "2026-11-20",
            "fallback": False,
        }
    ]

    assert vector_db.build_metadatas(chunks) == [
        {
            "source_url": "https://groww.in/mutual-funds/example",
            "scheme_id": "example",
            "section_path": "Fees",
            "doc_version": "2026-11-20",
        }
    ]


def test_build_metadatas_rejects_missing_values() -> None:
    with pytest.raises(ValueError, match="invalid source_url"):
        vector_db.build_metadatas([{"chunk_id": "chunk-1", "source_url": ""}])


def test_verify_collection_accepts_matching_ids() -> None:
    chunks = [{"chunk_id": "a"}, {"chunk_id": "b"}]

    assert vector_db.verify_collection(FakeCollection(["b", "a"]), chunks) == 2


def test_verify_collection_rejects_count_mismatch() -> None:
    with pytest.raises(ValueError, match="Vector count"):
        vector_db.verify_collection(FakeCollection(["a"]), [{"chunk_id": "a"}, {"chunk_id": "b"}])


def test_verify_collection_rejects_id_mismatch() -> None:
    with pytest.raises(ValueError, match="Stored vector IDs"):
        vector_db.verify_collection(FakeCollection(["a", "c"]), [{"chunk_id": "a"}, {"chunk_id": "b"}])


def test_smoke_query_with_precomputed_vector() -> None:
    collection = FakeQueryCollection(["hdfc-large-cap::fees::000"])

    smoke = vector_db.run_smoke_query(collection, query_vector=[0.0] * 384)

    assert smoke["top_chunk_id"] == "hdfc-large-cap::fees::000"
    assert smoke["cosine_similarity"] == pytest.approx(0.8)
    assert smoke["source_url"].startswith("https://groww.in/mutual-funds/")


def test_build_report_has_required_fields() -> None:
    bundle = load_config()
    smoke = {"query": "q", "top_chunk_id": "c", "cosine_similarity": 0.9}

    report = vector_db.build_report(bundle, "groww_mf_faq", 159, 159, smoke)

    assert report["phase"] == 6
    assert report["backend"] == "chroma"
    assert report["collection"] == "groww_mf_faq"
    assert report["vector_count"] == report["chunk_count"] == 159
    assert report["smoke_query"] == smoke
