"""Phase 5 — embed chunks with the configured sentence-transformer model.

The default model is ``sentence-transformers/all-MiniLM-L6-v2``. Embeddings are
normalised so cosine search in ChromaDB is stable.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.config import load_config, resolve_path


def load_chunks() -> list[dict[str, Any]]:
    path = resolve_path("data/chunks/chunks.jsonl")
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}")

    chunks: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            chunks.append(json.loads(line))
    if not chunks:
        raise ValueError("chunks.jsonl is empty")
    return chunks


def get_embedding_model(bundle: dict[str, Any] | None = None) -> Any:
    """Load the configured sentence-transformer model.

    The import is deliberately local so artifact-only stages can import this
    module without downloading the full transformer stack.
    """
    from sentence_transformers import SentenceTransformer

    bundle = bundle or load_config()
    embedding_cfg = bundle["config"]["embedding"]
    model_name = embedding_cfg["model"]
    device = embedding_cfg.get("device")

    if device:
        return SentenceTransformer(model_name, device=device)
    return SentenceTransformer(model_name)


def embed_all(
    bundle: dict[str, Any] | None = None, model: Any | None = None
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    bundle = bundle or load_config()
    embedding_cfg = bundle["config"]["embedding"]
    model_name = embedding_cfg["model"]
    chunks = load_chunks()

    model = model or get_embedding_model(bundle)
    vectors = model.encode(
        [chunk["text"] for chunk in chunks],
        batch_size=32,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    ).astype("float32")

    if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
        raise ValueError(
            f"Embedding shape {vectors.shape} does not match {len(chunks)} chunks"
        )
    return vectors, chunks


def embed_query(
    text: str, bundle: dict[str, Any] | None = None, model: Any | None = None
) -> np.ndarray:
    """Embed one retrieval query with the configured model."""
    bundle = bundle or load_config()
    model = model or get_embedding_model(bundle)

    vector = model.encode(
        [text],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    ).astype("float32")
    if vector.ndim != 2 or vector.shape[0] != 1:
        raise ValueError(f"Unexpected query embedding shape: {vector.shape}")
    return vector[0]


def _fingerprint(model_name: str, chunk_ids: list[str]) -> str:
    payload = model_name + "\n" + "\n".join(chunk_ids)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_artifacts(
    vectors: np.ndarray,
    chunks: list[dict[str, Any]],
    bundle: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    bundle = bundle or load_config()
    model_name = bundle["config"]["embedding"]["model"]
    chunk_ids = [chunk["chunk_id"] for chunk in chunks]

    out_dir = resolve_path("data/embeddings")
    out_dir.mkdir(parents=True, exist_ok=True)

    vector_path = out_dir / "embeddings.npy"
    meta_path = out_dir / "embedding_meta.json"

    np.save(vector_path, vectors)
    meta = {
        "phase": 5,
        "model": model_name,
        "dimensions": int(vectors.shape[1]),
        "chunk_count": int(vectors.shape[0]),
        "chunk_ids": chunk_ids,
        "normalized": True,
        "runtime": "sentence-transformers",
        "fingerprint": _fingerprint(model_name, chunk_ids),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return vector_path, meta_path


def load_meta() -> dict[str, Any]:
    path = resolve_path("data/embeddings/embedding_meta.json")
    if not path.exists():
        raise FileNotFoundError(f"Missing embedding metadata: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_vectors() -> np.ndarray:
    path = resolve_path("data/embeddings/embeddings.npy")
    if not path.exists():
        raise FileNotFoundError(f"Missing embeddings file: {path}")
    return np.load(path)


def validate_config_match(bundle: dict[str, Any] | None = None) -> None:
    """Fail fast if ingestion and retrieval would use different models."""
    bundle = bundle or load_config()
    meta = load_meta()
    configured_model = bundle["config"]["embedding"]["model"]

    if meta.get("model") != configured_model:
        raise ValueError(
            f"Embedding model mismatch: indexed={meta.get('model')}, "
            f"configured={configured_model}"
        )

    vectors = load_vectors()
    if vectors.shape[1] != meta.get("dimensions"):
        raise ValueError("Embedding dimensions do not match metadata")
    if vectors.shape[0] != meta.get("chunk_count"):
        raise ValueError("Embedding count does not match metadata")

    expected_ids = [chunk["chunk_id"] for chunk in load_chunks()]
    if meta.get("chunk_ids") != expected_ids:
        raise ValueError("Embedding chunk_ids do not match chunks.jsonl")


def run() -> None:
    bundle = load_config()
    vectors, chunks = embed_all(bundle)
    vector_path, meta_path = write_artifacts(vectors, chunks, bundle)
    validate_config_match(bundle)
    print(f"Embedded {len(chunks)} chunks into {vector_path}")
    print(f"Wrote metadata to {meta_path}")
