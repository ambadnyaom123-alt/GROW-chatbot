"""Phase 3 — load saved raw pages into document objects for chunking.

This stage makes no network calls. It validates the Phase 2 snapshots and
writes ``data/raw/loaded_documents.json`` so the loaded stage is visible.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.config import load_config, resolve_path


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing metadata file: {path}")
    with path.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Metadata must be a JSON object: {path}")
    return data


def _load_one(page: dict[str, Any], raw_dir: Path) -> dict[str, Any]:
    page_id = page["id"]
    html_path = raw_dir / f"{page_id}.html"
    txt_path = raw_dir / f"{page_id}.txt"
    meta_path = raw_dir / f"{page_id}.meta.json"

    for path in (html_path, txt_path, meta_path):
        if not path.exists():
            raise FileNotFoundError(f"Missing raw artifact for {page_id}: {path}")

    meta = _read_json(meta_path)
    html_bytes = html_path.read_bytes()
    text = txt_path.read_text(encoding="utf-8")

    if meta.get("page_id") != page_id:
        raise ValueError(f"page_id mismatch in {meta_path}")
    if meta.get("source_url") != page["url"]:
        raise ValueError(f"source_url mismatch in {meta_path}")
    if meta.get("http_status") != 200:
        raise ValueError(f"Page {page_id} was not fetched successfully")
    if meta.get("followed_links", 0) != 0:
        raise ValueError(f"Page {page_id} records followed internal links")
    if not html_bytes or not text.strip():
        raise ValueError(f"Empty HTML or text for {page_id}")

    actual_html_sha = hashlib.sha256(html_bytes).hexdigest()
    if meta.get("sha256") and meta["sha256"] != actual_html_sha:
        raise ValueError(f"HTML checksum mismatch for {page_id}")

    fetched_at = str(meta.get("fetched_at", ""))
    if len(fetched_at) < 10:
        raise ValueError(f"Invalid fetched_at for {page_id}")

    return {
        "page_id": page_id,
        "label": page["label"],
        "source_url": page["url"],
        "title": meta.get("title") or page["label"],
        "text": text,
        "text_path": str(txt_path.relative_to(resolve_path("."))),
        "html": html_bytes.decode("utf-8", errors="replace"),
        "html_path": str(html_path.relative_to(resolve_path("."))),
        "meta_path": str(meta_path.relative_to(resolve_path("."))),
        "text_chars": len(text),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "html_sha256": actual_html_sha,
        "doc_version": fetched_at[:10],
        "fetched_at": fetched_at,
        "render_mode": meta.get("render_mode"),
        "followed_links": 0,
    }


def load_all(bundle: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Validate and load all five raw pages into document objects."""
    bundle = bundle or load_config()
    pages = bundle["sources"]["pages"]
    if len(pages) != 5:
        raise ValueError(f"Expected exactly 5 source pages, got {len(pages)}")

    raw_dir = resolve_path("data/raw")
    return [_load_one(page, raw_dir) for page in pages]


def write_manifest(documents: list[dict[str, Any]]) -> Path:
    """Write the explicit loaded-stage artifact without duplicating raw HTML."""
    manifest = {
        "phase": 3,
        "loaded_count": len(documents),
        "followed_links_total": sum(doc["followed_links"] for doc in documents),
        "documents": [
            {key: value for key, value in doc.items() if key != "html"}
            for doc in documents
        ],
    }
    path = resolve_path("data/raw/loaded_documents.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def run() -> None:
    documents = load_all()
    manifest_path = write_manifest(documents)
    print(f"Loaded {len(documents)} documents into {manifest_path}")
    for doc in documents:
        print(f"  - {doc['page_id']}: {doc['text_chars']} chars, version {doc['doc_version']}")
