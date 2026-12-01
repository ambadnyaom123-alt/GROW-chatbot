"""Stage Viewer tabs for the Streamlit UI.

Only allowlisted artifact fields are rendered. Log fields are additionally
sanitised so secrets and raw PII-bearing queries can never reach the page.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app import guardrails, retrieve
from app.config import resolve_path
from app.core.logging import (
    answer_log_path,
    generation_log_path,
    query_log_path,
    read_jsonl,
)

TAB_NAMES = [
    "Scraped Pages",
    "Loaded Documents",
    "Chunks",
    "Embeddings",
    "Vector DB",
    "Retrieval",
    "Answer",
]
DISCLAIMER = "Facts-only. No investment advice."

_SECRET_KEY_PARTS = ("api_key", "apikey", "secret", "password", "token", "authorization")
_QUERY_KEYS = {"query", "question", "raw_query", "normalized_query"}


def _artifact_status(path: Path) -> str:
    if not path.exists():
        return "missing"
    return f"present ({path.stat().st_size} bytes)"


def _read_json(path: Path) -> Any:
    if not path.exists():
        return {"status": "missing", "path": str(path)}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return {"status": "invalid_json", "path": str(path), "error": str(exc)}


def _read_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        return read_jsonl(path, limit=limit)
    except (json.JSONDecodeError, OSError):
        return []


def _safe_query(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    cleaned = guardrails.redact_pii(value)
    return "[REDACTED]" if cleaned != value else cleaned


def _safe_text(value: Any, limit: int = 4000) -> Any:
    if not isinstance(value, str):
        return value
    return guardrails.redact_pii(value)[:limit]


def _sanitize(value: Any) -> Any:
    """Remove secret-bearing keys and redact PII from anything rendered."""
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, item in value.items():
            key_name = str(key).lower()
            if any(part in key_name for part in _SECRET_KEY_PARTS):
                continue
            if key_name in _QUERY_KEYS:
                clean[key] = _safe_query(item)
            else:
                clean[key] = _sanitize(item)
        return clean
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        return _safe_text(value)
    if isinstance(value, Path):
        return str(value)
    return value


def _caption(st: Any, path: Path, label: str) -> None:
    st.caption(f"{label}: {_artifact_status(path)}")


def _collection_name(collection: Any, fallback: str) -> str:
    try:
        name = getattr(collection, "name")
    except Exception:
        return fallback
    return str(name) if name else fallback


def _collection_metadata(collection: Any) -> dict[str, Any]:
    try:
        metadata = getattr(collection, "metadata", None) or {}
    except Exception:
        return {}
    return dict(metadata) if isinstance(metadata, dict) else {}


def _collection_samples(collection: Any, limit: int = 5) -> dict[str, Any]:
    try:
        if hasattr(collection, "peek"):
            sample = collection.peek(limit=limit)
        else:
            sample = collection.get(include=["metadatas"], limit=limit)
    except Exception as exc:
        return {"status": "unavailable", "error": _safe_text(str(exc), 200)}
    return {
        "ids": list(sample.get("ids") or []),
        "metadatas": list(sample.get("metadatas") or []),
    }


def _render_scraped_pages(st: Any) -> None:
    report_path = resolve_path("data/raw/fetch_report.json")
    _caption(st, report_path, "fetch_report.json")
    st.json(_sanitize(_read_json(report_path)))

    raw_dir = resolve_path("data/raw")
    meta_paths = sorted(raw_dir.glob("*.meta.json"))
    st.write(f"Scraped page metadata files: {len(meta_paths)}")

    summaries: list[dict[str, Any]] = []
    for meta_path in meta_paths:
        meta = _read_json(meta_path)
        if not isinstance(meta, dict):
            continue
        page_id = str(meta.get("page_id") or meta_path.name.replace(".meta.json", ""))
        text_path = raw_dir / f"{page_id}.txt"
        preview = ""
        if text_path.exists():
            try:
                preview = text_path.read_text(encoding="utf-8-sig")[:600]
            except OSError:
                preview = ""
        summaries.append(
            {
                "page_id": page_id,
                "source_url": meta.get("source_url"),
                "fetched_at": meta.get("fetched_at"),
                "http_status": meta.get("http_status"),
                "sha256": meta.get("sha256"),
                "render_mode": meta.get("render_mode"),
                "title": meta.get("title"),
                "text_status": _artifact_status(text_path),
                "text_preview": _safe_text(preview, 600),
            }
        )
    st.json(_sanitize(summaries))


def _render_loaded_documents(st: Any) -> None:
    path = resolve_path("data/raw/loaded_documents.json")
    _caption(st, path, "loaded_documents.json")
    payload = _read_json(path)
    docs = payload.get("documents", []) if isinstance(payload, dict) else []
    st.write(f"Loaded documents: {len(docs)}")
    st.json(
        _sanitize(
            [
                {
                    "page_id": doc.get("page_id"),
                    "source_url": doc.get("source_url"),
                    "title": doc.get("title"),
                    "doc_version": doc.get("doc_version"),
                    "text_chars": doc.get("text_chars"),
                    "text_preview": _safe_text(str(doc.get("text", "")), 600),
                }
                for doc in docs[:10]
                if isinstance(doc, dict)
            ]
        )
    )


def _render_chunks(st: Any) -> None:
    path = resolve_path("data/chunks/chunks.jsonl")
    _caption(st, path, "chunks.jsonl")
    chunks = _read_jsonl(path)
    st.write(f"Staged chunks: {len(chunks)}")
    st.json(
        _sanitize(
            [
                {
                    "chunk_id": chunk.get("chunk_id"),
                    "source_url": chunk.get("source_url"),
                    "scheme_id": chunk.get("scheme_id"),
                    "section_path": chunk.get("section_path"),
                    "char_count": chunk.get("char_count"),
                    "strategy": chunk.get("strategy"),
                    "doc_version": chunk.get("doc_version"),
                    "text_preview": _safe_text(str(chunk.get("text", "")), 600),
                }
                for chunk in chunks[:10]
            ]
        )
    )


def _render_embeddings(st: Any) -> None:
    meta_path = resolve_path("data/embeddings/embedding_meta.json")
    vector_path = resolve_path("data/embeddings/embeddings.npy")
    _caption(st, meta_path, "embedding_meta.json")
    _caption(st, vector_path, "embeddings.npy")

    meta = _read_json(meta_path)
    summary: dict[str, Any] = {}
    if isinstance(meta, dict):
        summary = {
            key: meta.get(key)
            for key in (
                "model",
                "runtime_model",
                "dimensions",
                "chunk_count",
                "normalized",
                "runtime",
                "fingerprint",
                "created_at",
            )
        }

    if vector_path.exists():
        try:
            import numpy as np

            vectors = np.load(vector_path, mmap_mode="r")
            dimensions = int(vectors.shape[1])
            summary["stored_vector_count"] = int(vectors.shape[0])
            summary["sample_vector"] = [
                round(float(value), 6) for value in vectors[0][:12]
            ]
            summary["sample_vector_note"] = f"First 12 of {dimensions} dimensions"
        except (OSError, ValueError, IndexError) as exc:
            summary["sample_vector_error"] = _safe_text(str(exc), 200)

    st.json(_sanitize(summary))


def _render_vector_db(
    st: Any,
    bundle: dict[str, Any] | None,
    collection: Any | None,
) -> None:
    report_path = resolve_path("data/vector/index_report.json")
    _caption(st, report_path, "index_report.json")
    report = _read_json(report_path)
    st.json(_sanitize(report))

    if collection is None:
        try:
            collection = retrieve.get_collection(bundle)
        except Exception as exc:
            st.caption(f"Chroma collection: unavailable ({_safe_text(str(exc), 200)})")
            return

    metadata = _collection_metadata(collection)
    fallback_name = report.get("collection", "groww_mf_faq") if isinstance(report, dict) else "groww_mf_faq"
    try:
        count = int(collection.count())
    except Exception as exc:
        st.caption(f"Chroma collection: unavailable ({_safe_text(str(exc), 200)})")
        return

    samples = _collection_samples(collection)
    st.json(
        _sanitize(
            {
                "status": "present",
                "collection": _collection_name(collection, str(fallback_name)),
                "distance": metadata.get("hnsw:space", "cosine"),
                "vector_count": count,
                "sample_ids": samples.get("ids", []),
                "sample_metadata": samples.get("metadatas", []),
                "sample_status": samples.get("status", "present"),
            }
        )
    )


def _render_retrieval(st: Any, last_result: dict[str, Any] | None) -> None:
    path = query_log_path()
    _caption(st, path, "retrieval.jsonl")

    if last_result and last_result.get("chunks"):
        chunks = last_result["chunks"]
        st.write("Current retrieval scores")
        st.json(
            _sanitize(
                {
                    "route": last_result.get("route"),
                    "top_k": len(chunks),
                    "results": [
                        {
                            "chunk_id": chunk.get("chunk_id"),
                            "score": chunk.get("score"),
                        }
                        for chunk in chunks
                    ],
                    "selected_context": [chunk.get("chunk_id") for chunk in chunks],
                }
            )
        )

    records = _read_jsonl(path, limit=20)
    if not records:
        st.write("No retrieval log entries yet.")
        return
    st.write(f"Last {len(records)} retrieval entries")
    st.json(_sanitize(records))


def _answer_view(record: dict[str, Any]) -> dict[str, Any]:
    citation = (
        record.get("citation")
        or record.get("citation_url")
        or record.get("source_url")
    )
    return {
        "created_at": record.get("created_at"),
        "route": record.get("route"),
        "query": record.get("query"),
        "provider": record.get("provider", ""),
        "model": record.get("model", ""),
        "prompt_version": record.get("prompt_version", ""),
        "answer": record.get("answer", ""),
        "citation": citation,
        "citation_url": citation,
        "sentence_count": record.get("sentence_count"),
        "latency_ms": record.get("latency_ms"),
        "validation": record.get("validation"),
    }


def _render_answer(st: Any, last_result: dict[str, Any] | None) -> None:
    generation_path = generation_log_path()
    answers_path = answer_log_path()
    _caption(st, generation_path, "generation.jsonl")
    _caption(st, answers_path, "answers.jsonl")
    st.caption(DISCLAIMER)

    if last_result:
        st.write("Current answer")
        st.json(_sanitize(_answer_view(last_result)))

    records = _read_jsonl(generation_path, limit=10)
    source_name = "generation.jsonl"
    if not records:
        records = _read_jsonl(answers_path, limit=10)
        source_name = "answers.jsonl"

    if not records:
        st.write("No answer log entries yet.")
        return
    st.write(f"Last {len(records)} answer entries from {source_name}")
    st.json(_sanitize([_answer_view(record) for record in records]))


def render_stage_viewer(
    st: Any,
    last_result: dict[str, Any] | None = None,
    collection: Any | None = None,
    bundle: dict[str, Any] | None = None,
) -> None:
    """Render all seven Stage Viewer tabs."""
    tabs = st.tabs(TAB_NAMES)

    with tabs[0]:
        _render_scraped_pages(st)
    with tabs[1]:
        _render_loaded_documents(st)
    with tabs[2]:
        _render_chunks(st)
    with tabs[3]:
        _render_embeddings(st)
    with tabs[4]:
        _render_vector_db(st, bundle, collection)
    with tabs[5]:
        _render_retrieval(st, last_result)
    with tabs[6]:
        _render_answer(st, last_result)
