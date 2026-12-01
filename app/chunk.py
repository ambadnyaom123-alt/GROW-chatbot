"""Phase 4 — section/table-aware chunking (``section_table_v1``).

Chunks are built from the loaded text snapshots. Tables are detected as lines
containing ``|`` and are kept as atomic blocks; oversized tables are split by
row with the header repeated. Overlap is applied only within one section.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import load_config, resolve_path
from app.load import load_all

MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")

KNOWN_HEADINGS = {
    "about",
    "amc overview",
    "return calculator",
    "holdings",
    "minimum investments",
    "understand terms",
    "returns and rankings",
    "expense ratio",
    "tax",
    "exit load",
    "stamp duty",
    "exit load, stamp duty and tax",
    "compare similar funds",
    "fund management",
    "investment objective",
    "fund benchmark",
    "fund house",
    "tax implication",
}


def _heading(line: str) -> tuple[int, str] | None:
    stripped = line.strip()
    if not stripped:
        return None

    match = MARKDOWN_HEADING.match(stripped)
    if match:
        return len(match.group(1)), match.group(2).strip()

    key = re.sub(r"\s+", " ", stripped.lower()).strip(" :")
    key = re.sub(r"\s*([()])\s*", r"\1", key)
    key = re.sub(r"\s+\d+\s*$", "", key)

    if key in KNOWN_HEADINGS:
        return 2, stripped
    if key.startswith("holdings") or (
        key.startswith("about hdfc") and len(stripped) <= 100
    ):
        return 2, stripped
    return None


def _split_sections(lines: list[str], title: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    stack: list[tuple[int, str]] = []
    current_lines: list[str] = []
    had_heading = False

    def flush() -> None:
        path = " > ".join(name for _, name in stack) or "Full Page"
        if current_lines:
            sections.append(
                {"section_path": path, "lines": list(current_lines), "fallback": False}
            )

    for line in lines:
        heading = _heading(line)
        if heading:
            had_heading = True
            flush()
            level, name = heading
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, name))
            current_lines = []
        else:
            current_lines.append(line)

    flush()

    if not had_heading:
        sections = [
            {
                "section_path": "Full Page",
                "lines": list(lines),
                "fallback": True,
            }
        ]
    return sections


def _blocks(lines: list[str]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            blocks.append({"type": "text", "lines": list(buffer)})
            buffer.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        if "|" in line:
            flush()
            rows: list[str] = []
            while index < len(lines) and "|" in lines[index]:
                rows.append(lines[index])
                index += 1
            blocks.append({"type": "table", "rows": rows})
            continue
        buffer.append(line)
        index += 1

    flush()
    return blocks


def _split_long_text(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        pieces.append(text[start:end])
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return pieces


def _split_table(rows: list[str], max_chars: int, overlap: int) -> list[str]:
    if not rows:
        return []
    header = rows[0]
    if len(header) > max_chars:
        return _split_long_text(header, max_chars, overlap)

    chunks: list[str] = []
    current = [header]
    for row in rows[1:]:
        candidate = "\n".join(current + [row])
        if len(candidate) > max_chars and len(current) > 1:
            chunks.append("\n".join(current))
            current = [header, row]
        else:
            current.append(row)
    if len(current) > 1:
        chunks.append("\n".join(current))
    return chunks


def _chunk_section(
    section: dict[str, Any],
    doc: dict[str, Any],
    chunking: dict[str, Any],
) -> list[str]:
    target = int(chunking.get("target_chars", 1000))
    max_chars = int(chunking.get("max_chars", 1200))
    overlap = int(chunking.get("overlap_chars", 150))

    prefix = f"{doc['title']} — {section['section_path']}\n"
    prefix_len = len(prefix)

    content_chunks: list[str] = []
    current = ""
    previous = ""

    def flush() -> None:
        nonlocal current, previous
        if current.strip():
            content_chunks.append(current)
            previous = current
        current = ""

    def start_with_overlap() -> str:
        return previous[-overlap:] if overlap and previous else ""

    for block in _blocks(section["lines"]):
        if block["type"] == "table":
            pieces = _split_table(block["rows"], max_chars - prefix_len, overlap)
        else:
            pieces = _split_long_text(
                "\n".join(block["lines"]), max_chars - prefix_len, overlap
            )

        for piece in pieces:
            addition = piece if not current else f"\n{piece}"
            if current and len(prefix) + len(current) + len(addition) > max_chars:
                flush()
                current = start_with_overlap()
                addition = piece if not current else f"\n{piece}"
                if len(prefix) + len(current) + len(addition) > max_chars:
                    current = ""
                    addition = piece

            current += addition
            if len(prefix) + len(current) >= target:
                flush()

    flush()
    return [prefix + content for content in content_chunks if content.strip()]


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:60] or "full_page"


def chunk_document(
    doc: dict[str, Any], config: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sections = _split_sections(doc["text"].splitlines(), doc["title"])
    chunking = config["chunking"]
    records: list[dict[str, Any]] = []
    section_summary: list[dict[str, Any]] = []
    page_chunk_index = 0

    for section in sections:
        texts = _chunk_section(section, doc, chunking)
        section_summary.append(
            {
                "page_id": doc["page_id"],
                "section_path": section["section_path"],
                "chunk_count": len(texts),
                "fallback": section["fallback"],
            }
        )
        for text in texts:
            records.append(
                {
                    "chunk_id": f"{doc['page_id']}::{_slug(section['section_path'])}::{page_chunk_index:03d}",
                    "page_id": doc["page_id"],
                    "scheme_id": doc["page_id"],
                    "source_url": doc["source_url"],
                    "section_path": section["section_path"],
                    "text": text,
                    "char_count": len(text),
                    "strategy": chunking["strategy"],
                    "doc_version": doc["doc_version"],
                    "fallback": section["fallback"],
                    "order": len(records),
                }
            )
            page_chunk_index += 1

    return records, section_summary


def chunk_all(
    bundle: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    bundle = bundle or load_config()
    documents = load_all(bundle)
    all_chunks: list[dict[str, Any]] = []
    all_sections: list[dict[str, Any]] = []

    for doc in documents:
        chunks, sections = chunk_document(doc, bundle["config"])
        all_chunks.extend(chunks)
        all_sections.extend(sections)

    return all_chunks, all_sections


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def run() -> None:
    bundle = load_config()
    chunks, sections = chunk_all(bundle)
    out_dir = resolve_path("data/chunks")
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_jsonl(out_dir / "chunks.jsonl", chunks)
    (out_dir / "sections.json").write_text(
        json.dumps(sections, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    report = {
        "phase": 4,
        "strategy": bundle["config"]["chunking"]["strategy"],
        "target_chars": bundle["config"]["chunking"]["target_chars"],
        "max_chars": bundle["config"]["chunking"]["max_chars"],
        "overlap_chars": bundle["config"]["chunking"]["overlap_chars"],
        "chunk_count": len(chunks),
        "section_count": len(sections),
        "fallback_section_count": sum(1 for section in sections if section["fallback"]),
        "per_page": {
            doc["page_id"]: sum(1 for chunk in chunks if chunk["page_id"] == doc["page_id"])
            for doc in load_all(bundle)
        },
    }
    (out_dir / "chunking_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"Created {len(chunks)} chunks from {len(sections)} sections in data/chunks/")
