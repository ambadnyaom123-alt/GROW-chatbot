"""Phase 4 tests: chunking stays section-aware and table-safe."""

from __future__ import annotations

from app import chunk
from app.config import load_config


def test_chunk_all_covers_all_five_documents() -> None:
    bundle = load_config()
    chunks, sections = chunk.chunk_all(bundle)

    assert len(chunks) > 5
    assert len(sections) > 5
    assert {record["page_id"] for record in chunks} == {
        page["id"] for page in bundle["sources"]["pages"]
    }


def test_chunk_records_have_required_metadata() -> None:
    chunks, _ = chunk.chunk_all()
    max_chars = load_config()["config"]["chunking"]["max_chars"]

    assert len({record["chunk_id"] for record in chunks}) == len(chunks)
    for record in chunks:
        assert record["strategy"] == "section_table_v1"
        assert record["source_url"].startswith("https://groww.in/mutual-funds/")
        assert record["section_path"]
        assert record["char_count"] == len(record["text"])
        assert record["char_count"] <= max_chars
        assert " — " in record["text"]


def test_tables_are_preserved_as_pipe_rows() -> None:
    chunks, _ = chunk.chunk_all()
    table_chunks = [record for record in chunks if "|" in record["text"]]

    assert table_chunks
    assert any("Name | Sector | Instruments | Assets" in record["text"] for record in table_chunks)


def test_section_paths_are_present_in_text_prefix() -> None:
    chunks, _ = chunk.chunk_all()
    for record in chunks[:10]:
        assert record["section_path"] in record["text"]
