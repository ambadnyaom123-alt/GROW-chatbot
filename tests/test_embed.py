"""Phase 5 tests: embedding artifacts match the chunk corpus."""

from __future__ import annotations

import json

import numpy as np
import pytest

from app import embed
from app.config import load_config, resolve_path


def _chunk_ids() -> list[str]:
    path = resolve_path("data/chunks/chunks.jsonl")
    return [
        json.loads(line)["chunk_id"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_embedding_shape_matches_chunks() -> None:
    vectors = embed.load_vectors()
    meta = embed.load_meta()

    assert vectors.ndim == 2
    assert vectors.shape[0] == len(_chunk_ids())
    assert vectors.shape[1] == 384
    assert meta["chunk_count"] == vectors.shape[0]
    assert meta["dimensions"] == vectors.shape[1]


def test_metadata_uses_configured_model_and_chunk_order() -> None:
    bundle = load_config()
    meta = embed.load_meta()

    assert meta["model"] == bundle["config"]["embedding"]["model"]
    assert meta["chunk_ids"] == _chunk_ids()
    assert meta["normalized"] is True


def test_vectors_are_unit_length() -> None:
    vectors = embed.load_vectors()
    norms = np.linalg.norm(vectors, axis=1)

    assert np.allclose(norms, 1.0, atol=1e-3)


def test_config_model_mismatch_is_rejected() -> None:
    bundle = load_config()
    bundle["config"]["embedding"]["model"] = "some-other-model"

    with pytest.raises(ValueError, match="Embedding model mismatch"):
        embed.validate_config_match(bundle)
