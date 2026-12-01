"""UI tests using a fake Streamlit object instead of launching Streamlit."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app import main as app_main
from app.ui import chat, stage_viewer

EXPECTED_TABS = [
    "Scraped Pages",
    "Loaded Documents",
    "Chunks",
    "Embeddings",
    "Vector DB",
    "Retrieval",
    "Answer",
]


class FakeContext:
    def __init__(self, st: "FakeSt", kind: str, label: str) -> None:
        self.st = st
        self.kind = kind
        self.label = label

    def __enter__(self) -> "FakeContext":
        self.st.calls.append((self.kind, "enter", self.label))
        return self

    def __exit__(self, *args: Any) -> bool:
        self.st.calls.append((self.kind, "exit", self.label))
        return False


class FakeTab:
    def __init__(self, st: "FakeSt", name: str) -> None:
        self.st = st
        self.name = name

    def __enter__(self) -> "FakeTab":
        self.st.current_tab = self.name
        self.st.calls.append(("tab", "enter", self.name))
        return self

    def __exit__(self, *args: Any) -> bool:
        self.st.calls.append(("tab", "exit", self.name))
        self.st.current_tab = None
        return False


class FakeSt:
    def __init__(self, question: str | None = None, buttons: dict[str, bool] | None = None) -> None:
        self.session_state: dict[str, Any] = {}
        self.calls: list[tuple[str, str | None, Any]] = []
        self.current_tab: str | None = None
        self._question = question
        self._buttons = buttons or {}

    def _record(self, kind: str, value: Any) -> None:
        self.calls.append((kind, self.current_tab, value))

    def write(self, value: Any) -> None:
        self._record("write", value)

    def caption(self, value: Any) -> None:
        self._record("caption", value)

    def markdown(self, value: Any, unsafe_allow_html: bool | None = None) -> None:
        self._record("markdown", value)

    def code(self, value: Any, language: str | None = None) -> None:
        self._record("code", value)

    def json(self, value: Any) -> None:
        self._record("json", value)

    def button(self, label: str, key: str | None = None) -> bool:
        self._record("button", label)
        return bool(self._buttons.get(key or label, False))

    def chat_input(self, label: str) -> str | None:
        self._record("chat_input", label)
        return self._question

    def columns(self, spec: Any, gap: str | None = None) -> list[FakeContext]:
        self._record("columns", spec)
        count = len(spec) if isinstance(spec, (list, tuple)) else int(spec)
        return [FakeContext(self, "column", f"column::{index}") for index in range(count)]

    def chat_message(self, role: str) -> FakeContext:
        self._record("chat_message", role)
        return FakeContext(self, "chat_message", role)

    def download_button(
        self,
        label: str,
        data: Any = None,
        file_name: str | None = None,
        mime: str | None = None,
    ) -> bool:
        self._record("download_button", {"label": label, "data": data})
        return False

    def spinner(self, label: str) -> FakeContext:
        return FakeContext(self, "spinner", label)

    def expander(self, label: str) -> FakeContext:
        return FakeContext(self, "expander", label)

    def tabs(self, names: list[str]) -> list[FakeTab]:
        self._record("tabs", list(names))
        return [FakeTab(self, name) for name in names]

    def set_page_config(self, **kwargs: Any) -> None:
        self._record("page_config", kwargs)

    def rendered_text(self) -> str:
        return "\n".join(str(value) for _, _, value in self.calls)

    def json_payloads(self) -> str:
        return "\n".join(json.dumps(value, ensure_ascii=False) for kind, _, value in self.calls if kind == "json")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )


def _seed_artifacts(root: Path) -> None:
    _write_json(
        root / "data/raw/fetch_report.json",
        {"phase": 2, "fetched_page_count": 5, "followed_links_total": 0, "pages": []},
    )
    _write_json(
        root / "data/raw/hdfc-large-cap.meta.json",
        {
            "page_id": "hdfc-large-cap",
            "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
            "fetched_at": "2026-11-20T10:00:00Z",
            "http_status": 200,
            "sha256": "abc123",
            "render_mode": "webfetch",
            "title": "HDFC Large Cap Fund",
        },
    )
    (root / "data/raw/hdfc-large-cap.txt").write_text(
        "Public page text about HDFC Large Cap Fund.", encoding="utf-8"
    )
    _write_json(
        root / "data/raw/loaded_documents.json",
        {
            "documents": [
                {
                    "page_id": "hdfc-large-cap",
                    "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                    "title": "HDFC Large Cap Fund",
                    "doc_version": "2026-11-20",
                    "text_chars": 1234,
                    "text": "Public page text about HDFC Large Cap Fund.",
                }
            ]
        },
    )
    _write_jsonl(
        root / "data/chunks/chunks.jsonl",
        [
            {
                "chunk_id": "hdfc-large-cap::expense_ratio::000",
                "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                "scheme_id": "hdfc-large-cap",
                "section_path": "Expense ratio",
                "char_count": 120,
                "strategy": "section_table_v1",
                "doc_version": "2026-11-20",
                "text": "Expense ratio\n0.99%",
            }
        ],
    )
    _write_json(
        root / "data/embeddings/embedding_meta.json",
        {
            "model": "sentence-transformers/all-MiniLM-L6-v2",
            "runtime_model": "Xenova/all-MiniLM-L6-v2",
            "dimensions": 4,
            "chunk_count": 2,
            "normalized": True,
            "runtime": "sentence-transformers",
            "fingerprint": "fingerprint-123",
            "created_at": "2026-11-20T10:00:00Z",
        },
    )
    vectors_dir = root / "data/embeddings"
    vectors_dir.mkdir(parents=True, exist_ok=True)
    np.save(str(vectors_dir / "embeddings.npy"), np.zeros((2, 4), dtype="float32"))
    _write_json(
        root / "data/vector/index_report.json",
        {
            "collection": "groww_mf_faq",
            "vector_count": 2,
            "chunk_count": 2,
            "model": "sentence-transformers/all-MiniLM-L6-v2",
        },
    )
    _write_jsonl(
        root / "data/logs/retrieval.jsonl",
        [
            {
                "route": "ANSWER",
                "query": "My PAN is ABCDE1234F",
                "query_hash": "hash",
                "top_k": 1,
                "results": [{"chunk_id": "chunk-1", "score": 0.9}],
                "selected_context": ["chunk-1"],
            }
        ],
    )
    _write_jsonl(
        root / "data/logs/generation.jsonl",
        [
            {
                "route": "ANSWER",
                "query": "Email user@example.com",
                "provider": "groq",
                "model": "qwen/qwen3.8-27b",
                "prompt_version": "v1",
                "answer": "The expense ratio is 0.99%.",
                "citation": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                "citation_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                "sentence_count": 1,
                "latency_ms": 12,
                "api_key": "sk-secret-123",
            }
        ],
    )


class FakeCollection:
    name = "groww_mf_faq"
    metadata = {"hnsw:space": "cosine"}

    def count(self) -> int:
        return 2

    def peek(self, limit: int = 5) -> dict[str, Any]:
        return {
            "ids": ["hdfc-large-cap::expense_ratio::000"],
            "metadatas": [
                {
                    "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                    "scheme_id": "hdfc-large-cap",
                    "section_path": "Expense ratio",
                    "doc_version": "2026-11-20",
                }
            ],
        }


def test_render_chat_shows_required_elements_and_answer() -> None:
    result = {
        "route": "ANSWER",
        "answer": "The expense ratio is 0.99%.\n\nLast updated from sources: 2026-11-20\nSource: https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "citation": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "chunks": [{"chunk_id": "chunk-1"}],
    }
    st = FakeSt(question=chat.EXAMPLES[0])

    returned = chat.render_chat(st, ask=lambda question: result)
    text = st.rendered_text()

    assert returned == result
    assert chat.TRUST_BADGE in text
    assert chat.HEADLINE in text
    assert "grow-pill--ok" in text
    assert chat.SUPPORT_TITLE in text
    assert chat.WELCOME_LINE in text
    assert chat.NOTE in text
    assert all(example in text for example in chat.EXAMPLES)
    assert chat.CHAT_INPUT_LABEL in text
    assert "The expense ratio is 0.99%." in text
    assert result["citation"] in text
    assert st.session_state["last_result"] == result


def test_render_chat_details_feedback_and_redaction() -> None:
    result = {
        "route": "ANSWER",
        "answer": "The expense ratio is 0.99%.\n\nLast updated from sources: 2026-11-20\nSource: https://groww.in/help",
        "citation": "https://groww.in/help",
        "provider": "groq",
        "model": "qwen/qwen3.8-27b",
        "latency_ms": 42,
        "chunks": [{"chunk_id": "chunk-1", "score": 0.9}],
        "validation": {"valid": True},
    }
    st = FakeSt(
        question="My PAN is ABCDE1234F",
        buttons={"details::0": True, "not_helpful::0": True},
    )

    chat.render_chat(st, ask=lambda question: result)
    blob = st.rendered_text() + "\n" + st.json_payloads()

    assert "ABCDE1234F" not in blob
    assert "[REDACTED]" in blob
    assert "qwen/qwen3.8-27b" in blob
    assert "Thanks — marked as not helpful for this session." in blob
    assert any(kind == "chat_message" for kind, _, _ in st.calls)


def test_render_chat_route_badge_escapes_unknown_route() -> None:
    result = {
        "route": "<script>alert(1)</script>",
        "answer": "Facts only.",
    }
    st = FakeSt(question="What is the expense ratio?")

    chat.render_chat(st, ask=lambda question: result)
    blob = st.rendered_text()

    assert "<script>alert(1)</script>" not in blob
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in blob
    assert "grow-pill--neutral" in blob


def test_render_chat_clear_chat_button_empties_history() -> None:
    st = FakeSt(buttons={"clear_chat": True})
    st.session_state["messages"] = [{"question": "Old question", "result": {"route": "ANSWER"}}]

    chat.render_chat(st, ask=lambda question: pytest.fail("no question expected"))

    assert st.session_state["messages"] == []
    assert "Chat cleared." in st.rendered_text()


def test_render_chat_follow_up_button_sends_question() -> None:
    asked: list[str] = []
    follow_up = chat.FOLLOW_UPS[0]
    st = FakeSt(buttons={f"follow_up::{follow_up}": True})

    chat.render_chat(st, ask=lambda question: asked.append(question) or {"route": "ANSWER"})

    assert asked == [follow_up]


def test_render_stage_viewer_has_all_tabs_and_visible_artifacts(monkeypatch, tmp_path: Path) -> None:
    _seed_artifacts(tmp_path)
    monkeypatch.setattr(stage_viewer, "resolve_path", lambda rel: tmp_path / rel)
    monkeypatch.setattr(
        stage_viewer, "query_log_path", lambda: tmp_path / "data/logs/retrieval.jsonl"
    )
    monkeypatch.setattr(
        stage_viewer, "generation_log_path", lambda: tmp_path / "data/logs/generation.jsonl"
    )
    monkeypatch.setattr(
        stage_viewer, "answer_log_path", lambda: tmp_path / "data/logs/answers.jsonl"
    )

    st = FakeSt()
    stage_viewer.render_stage_viewer(st, collection=FakeCollection())

    tabs_call = next(value for kind, _, value in st.calls if kind == "tabs")
    assert tabs_call == EXPECTED_TABS

    payloads = st.json_payloads()
    for field in (
        "sample_vector",
        "sample_metadata",
        "sample_ids",
        "distance",
        "provider",
        "model",
        "prompt_version",
        "latency_ms",
        "citation",
        "score",
    ):
        assert field in payloads


def test_stage_viewer_hides_secrets_and_raw_pii(monkeypatch, tmp_path: Path) -> None:
    _seed_artifacts(tmp_path)
    monkeypatch.setattr(stage_viewer, "resolve_path", lambda rel: tmp_path / rel)
    monkeypatch.setattr(
        stage_viewer, "query_log_path", lambda: tmp_path / "data/logs/retrieval.jsonl"
    )
    monkeypatch.setattr(
        stage_viewer, "generation_log_path", lambda: tmp_path / "data/logs/generation.jsonl"
    )
    monkeypatch.setattr(
        stage_viewer, "answer_log_path", lambda: tmp_path / "data/logs/answers.jsonl"
    )

    st = FakeSt()
    stage_viewer.render_stage_viewer(st, collection=FakeCollection())
    blob = st.rendered_text() + "\n" + st.json_payloads()

    assert "ABCDE1234F" not in blob
    assert "user@example.com" not in blob
    assert "sk-secret-123" not in blob
    assert "[REDACTED]" in blob


def test_main_wires_chat_and_stage_viewer(monkeypatch) -> None:
    fake_streamlit = types.SimpleNamespace(
        set_page_config=lambda **kwargs: None,
        markdown=lambda value, unsafe_allow_html=None: None,
        expander=lambda label: FakeContext(FakeSt(), "expander", label),
    )
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit)

    seen: list[dict[str, Any] | None] = []
    monkeypatch.setattr(app_main, "render_chat", lambda st: {"route": "ANSWER"})
    monkeypatch.setattr(
        app_main,
        "render_stage_viewer",
        lambda st, last_result: seen.append(last_result),
    )

    app_main.main()

    assert seen == [{"route": "ANSWER"}]
