"""Phase 6 — store and query embeddings in a ChromaDB collection.

The collection is rebuilt from the Phase 5 artifacts. IDs, documents, and
embeddings come directly from ``chunks.jsonl`` and ``embeddings.npy``; only the
four approved metadata fields are stored.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import numpy as np

from app import embed
from app.config import load_config, resolve_path

METADATA_FIELDS = ("source_url", "scheme_id", "section_path", "doc_version")
DEFAULT_SMOKE_QUERY = "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"


def load_index_inputs(
    bundle: dict[str, Any] | None = None,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Validate Phase 5 artifacts and return aligned vectors and chunks."""
    bundle = bundle or load_config()
    embed.validate_config_match(bundle)

    vectors = embed.load_vectors()
    chunks = embed.load_chunks()

    if vectors.ndim != 2:
        raise ValueError(f"Embeddings must be 2-dimensional, got {vectors.shape}")
    if vectors.shape[0] != len(chunks):
        raise ValueError(
            f"Embedding count {vectors.shape[0]} does not match chunk count {len(chunks)}"
        )
    return vectors, chunks


def build_metadatas(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only the metadata fields approved for the vector store."""
    metadatas: list[dict[str, Any]] = []
    for chunk in chunks:
        metadata: dict[str, Any] = {}
        for field in METADATA_FIELDS:
            value = chunk.get(field)
            if not isinstance(value, str) or not value:
                raise ValueError(f"Chunk {chunk.get('chunk_id')} has invalid {field}")
            metadata[field] = value
        metadatas.append(metadata)
    return metadatas


def get_client(bundle: dict[str, Any] | None = None) -> Any:
    """Create a persistent Chroma client at the configured path."""
    import chromadb
    from chromadb.config import Settings

    bundle = bundle or load_config()
    persist_dir = resolve_path(bundle["config"]["vector_db"]["persist_dir"])
    persist_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(persist_dir),
        settings=Settings(anonymized_telemetry=False),
    )


def rebuild_collection(client: Any, collection_name: str) -> Any:
    """Delete any existing collection and create a fresh cosine collection."""
    existing_names = set()
    for item in client.list_collections():
        if isinstance(item, str):
            existing_names.add(item)
            continue
        try:
            existing_names.add(item.name)
        except NotImplementedError:
            existing_names.add(str(item))

    if collection_name in existing_names:
        client.delete_collection(collection_name)

    return client.create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def insert_chunks(
    collection: Any,
    vectors: np.ndarray,
    chunks: list[dict[str, Any]],
) -> None:
    """Insert IDs, texts, vectors, and approved metadata into Chroma."""
    collection.add(
        ids=[chunk["chunk_id"] for chunk in chunks],
        documents=[chunk["text"] for chunk in chunks],
        embeddings=vectors.astype("float32").tolist(),
        metadatas=build_metadatas(chunks),
    )


def verify_collection(collection: Any, chunks: list[dict[str, Any]]) -> int:
    """Verify that the stored ID set exactly matches the chunk set."""
    count = int(collection.count())
    if count != len(chunks):
        raise ValueError(f"Vector count {count} does not match chunk count {len(chunks)}")

    stored_ids = set(collection.get(include=[]).get("ids") or [])
    expected_ids = {chunk["chunk_id"] for chunk in chunks}
    if stored_ids != expected_ids:
        raise ValueError("Stored vector IDs do not match chunk IDs")
    return count


def run_smoke_query(
    collection: Any,
    bundle: dict[str, Any] | None = None,
    model: Any | None = None,
    query: str = DEFAULT_SMOKE_QUERY,
    query_vector: np.ndarray | list[float] | None = None,
) -> dict[str, Any]:
    """Run one similarity query and return the top grounded chunk."""
    bundle = bundle or load_config()

    if query_vector is None:
        vector = embed.embed_query(query, bundle, model=model)
    else:
        vector = np.asarray(query_vector, dtype="float32")
        if vector.ndim == 2 and vector.shape[0] == 1:
            vector = vector[0]
        if vector.ndim != 1:
            raise ValueError(f"Unexpected smoke query vector shape: {vector.shape}")

    results = collection.query(
        query_embeddings=[vector.tolist()],
        n_results=1,
        include=["metadatas", "documents", "distances"],
    )
    ids = results.get("ids") or []
    if not ids or not ids[0]:
        raise RuntimeError("Smoke query returned no results")

    distances = results.get("distances") or []
    distance = float(distances[0][0]) if distances and distances[0] else None
    metadatas = results.get("metadatas") or []
    metadata = metadatas[0][0] if metadatas and metadatas[0] else {}
    documents = results.get("documents") or []
    document = documents[0][0] if documents and documents[0] else ""

    return {
        "query": query,
        "top_chunk_id": ids[0][0],
        "distance": distance,
        "cosine_similarity": 1 - distance if distance is not None else None,
        "source_url": metadata.get("source_url"),
        "scheme_id": metadata.get("scheme_id"),
        "section_path": metadata.get("section_path"),
        "document_preview": document[:240],
    }


def build_report(
    bundle: dict[str, Any],
    collection_name: str,
    vector_count: int,
    chunk_count: int,
    smoke: dict[str, Any],
) -> dict[str, Any]:
    """Build the visible Phase 6 stage report."""
    embedding_meta = embed.load_meta()
    return {
        "phase": 6,
        "backend": bundle["config"]["vector_db"]["backend"],
        "collection": collection_name,
        "persist_dir": bundle["config"]["vector_db"]["persist_dir"],
        "vector_count": vector_count,
        "chunk_count": chunk_count,
        "model": embedding_meta["model"],
        "embedding_fingerprint": embedding_meta.get("fingerprint"),
        "smoke_query": smoke,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def write_report(report: dict[str, Any]) -> Any:
    """Write the Phase 6 stage report to data/vector/index_report.json."""
    path = resolve_path("data/vector/index_report.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


def run() -> None:
    """Rebuild the Chroma collection, verify it, and run a smoke query."""
    bundle = load_config()
    vectors, chunks = load_index_inputs(bundle)
    collection_name = bundle["config"]["vector_db"]["collection"]

    client = get_client(bundle)
    collection = rebuild_collection(client, collection_name)
    insert_chunks(collection, vectors, chunks)
    vector_count = verify_collection(collection, chunks)

    model = embed.get_embedding_model(bundle)
    smoke = run_smoke_query(collection, bundle, model=model)
    report = build_report(bundle, collection_name, vector_count, len(chunks), smoke)
    report_path = write_report(report)

    print(f"Indexed {vector_count} vectors into collection '{collection_name}'")
    similarity = smoke["cosine_similarity"]
    similarity_text = f"{similarity:.4f}" if similarity is not None else "n/a"

    print(f"Smoke query: {smoke['query']}")
    print(f"  top result : {smoke['top_chunk_id']}")
    print(f"  similarity : {similarity_text}")
    print(f"  source     : {smoke['source_url']}")
    print(f"Wrote {report_path}")
