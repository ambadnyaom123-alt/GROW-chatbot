"""Phase 7 — retrieve top-k chunks for a factual question."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np

from app import embed, guardrails
from app.config import load_config, resolve_path
from app.core.logging import append_jsonl, query_log_path
from app.guardrails import Decision


@dataclass
class ScoredChunk:
    chunk_id: str
    text: str
    source_url: str
    scheme_id: str
    section_path: str
    doc_version: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "source_url": self.source_url,
            "scheme_id": self.scheme_id,
            "section_path": self.section_path,
            "doc_version": self.doc_version,
            "score": round(self.score, 4),
        }


def get_collection(bundle: dict[str, Any] | None = None) -> Any:
    """Open the existing Chroma collection without rebuilding it."""
    import chromadb
    from chromadb.config import Settings

    bundle = bundle or load_config()
    persist_dir = resolve_path(bundle["config"]["vector_db"]["persist_dir"])
    if not persist_dir.exists():
        raise RuntimeError(
            "Vector DB not found. Run `python -m app.cli index` before asking questions."
        )

    client = chromadb.PersistentClient(
        path=str(persist_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection_name = bundle["config"]["vector_db"]["collection"]
    try:
        return client.get_collection(collection_name)
    except Exception as exc:
        raise RuntimeError(
            f"Collection '{collection_name}' not found. Run `python -m app.cli index`."
        ) from exc


def _rank_chunks(
    results: dict[str, Any],
    min_score: float,
    scheme_filter: str | None,
) -> list[ScoredChunk]:
    ids = (results.get("ids") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]
    documents = (results.get("documents") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    ranked: list[ScoredChunk] = []
    for index, chunk_id in enumerate(ids):
        metadata = metadatas[index] if index < len(metadatas) else {}
        document = documents[index] if index < len(documents) else ""
        distance = distances[index] if index < len(distances) else None
        if distance is None:
            continue

        score = 1 - float(distance)
        if score < min_score:
            continue
        if scheme_filter and metadata.get("scheme_id") != scheme_filter:
            continue

        ranked.append(
            ScoredChunk(
                chunk_id=str(chunk_id),
                text=str(document),
                source_url=str(metadata.get("source_url", "")),
                scheme_id=str(metadata.get("scheme_id", "")),
                section_path=str(metadata.get("section_path", "")),
                doc_version=str(metadata.get("doc_version", "")),
                score=score,
            )
        )

    ranked.sort(key=lambda chunk: chunk.score, reverse=True)
    deduped: list[ScoredChunk] = []
    seen_ids: set[str] = set()
    for chunk in ranked:
        if chunk.chunk_id not in seen_ids:
            seen_ids.add(chunk.chunk_id)
            deduped.append(chunk)
    return deduped


def _prefer_one_per_source(chunks: list[ScoredChunk]) -> list[ScoredChunk]:
    ordered: list[ScoredChunk] = []
    seen_sources: set[str] = set()
    for chunk in chunks:
        if chunk.source_url not in seen_sources:
            ordered.append(chunk)
            seen_sources.add(chunk.source_url)
    selected = {chunk.chunk_id for chunk in ordered}
    ordered.extend(chunk for chunk in chunks if chunk.chunk_id not in selected)
    return ordered


def search(
    query: str,
    bundle: dict[str, Any] | None = None,
    collection: Any | None = None,
    model: Any | None = None,
    query_vector: np.ndarray | list[float] | None = None,
) -> list[ScoredChunk]:
    """Search Chroma, then filter, deduplicate, and diversify the context."""
    bundle = bundle or load_config()
    retrieval_cfg = bundle["config"]["retrieval"]
    top_k = int(retrieval_cfg.get("top_k", 4))
    min_score = float(retrieval_cfg.get("min_score", 0.25))

    collection = collection or get_collection(bundle)
    total = int(collection.count())
    if total == 0:
        return []

    if query_vector is None:
        model = model or embed.get_embedding_model(bundle)
        vector = embed.embed_query(query, bundle, model=model)
    else:
        vector = np.asarray(query_vector, dtype="float32")
        if vector.ndim == 2 and vector.shape[0] == 1:
            vector = vector[0]

    results = collection.query(
        query_embeddings=[vector.tolist()],
        n_results=min(max(top_k * 4, 8), total),
        include=["metadatas", "documents", "distances"],
    )
    scheme_filter = None
    schemes = guardrails.detect_schemes(query)
    if len(schemes) == 1:
        scheme_filter = schemes[0]

    ranked = _rank_chunks(results, min_score, scheme_filter)
    ranked = _prefer_one_per_source(ranked)
    return ranked[:top_k]


def log_retrieval(
    question: str,
    decision: Decision,
    chunks: list[ScoredChunk],
    bundle: dict[str, Any] | None = None,
    log_path: Any = None,
) -> None:
    """Write a redacted retrieval trace for the Stage Viewer."""
    path = log_path or query_log_path()
    safe_question = guardrails.safe_query(question, decision)
    top_k = int((bundle or load_config())["config"]["retrieval"].get("top_k", 4))
    record = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "route": decision.route,
        "query": safe_question,
        "query_hash": hashlib.sha256(safe_question.encode("utf-8")).hexdigest(),
        "scheme_filter": decision.scheme_ids[0] if len(decision.scheme_ids) == 1 else None,
        "top_k": top_k,
        "chunk_ids": [chunk.chunk_id for chunk in chunks],
        "scores": [round(chunk.score, 4) for chunk in chunks],
        "results": [
            {"chunk_id": chunk.chunk_id, "score": round(chunk.score, 4)}
            for chunk in chunks
        ],
        "selected_context": [chunk.chunk_id for chunk in chunks],
        "source_urls": [chunk.source_url for chunk in chunks],
    }
    append_jsonl(path, record)


def retrieve(
    question: str,
    decision: Decision | None = None,
    bundle: dict[str, Any] | None = None,
    collection: Any | None = None,
    model: Any | None = None,
    query_vector: np.ndarray | list[float] | None = None,
    log_path: Any = None,
) -> list[ScoredChunk]:
    """Retrieve grounded chunks for an already-classified factual question."""
    bundle = bundle or load_config()
    decision = decision or guardrails.QueryRouter().classify(question)
    if decision.route != guardrails.ROUTE_ANSWER:
        return []

    query = decision.normalized_query or guardrails.normalize_query(question)
    chunks = search(
        query,
        bundle=bundle,
        collection=collection,
        model=model,
        query_vector=query_vector,
    )
    log_retrieval(question, decision, chunks, bundle, log_path=log_path)
    return chunks
