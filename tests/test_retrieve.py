"""Phase 7 tests: Chroma search cleanup and redacted retrieval logs."""

from __future__ import annotations

import json

from app import guardrails, retrieve
from app.config import load_config


class FakeCollection:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def count(self) -> int:
        return 2

    def query(self, **kwargs) -> dict[str, object]:
        self.calls.append(kwargs)
        return {
            "ids": [
                [
                    "hdfc-large-cap::expense_ratio::000",
                    "hdfc-elss::expense_ratio::000",
                ]
            ],
            "metadatas": [
                [
                    {
                        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
                        "scheme_id": "hdfc-large-cap",
                        "section_path": "Expense ratio",
                        "doc_version": "2026-11-20",
                    },
                    {
                        "source_url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
                        "scheme_id": "hdfc-elss",
                        "section_path": "Expense ratio",
                        "doc_version": "2026-11-20",
                    },
                ]
            ],
            "documents": [["Large cap text", "ELSS text"]],
            "distances": [[0.05, 0.20]],
        }


class LowScoreCollection(FakeCollection):
    def query(self, **kwargs) -> dict[str, object]:
        result = super().query(**kwargs)
        result["distances"] = [[0.90, 0.95]]
        return result


def test_scheme_filter_keeps_only_named_scheme(tmp_path) -> None:
    bundle = load_config()
    question = "What is the expense ratio of HDFC ELSS Tax Saver Fund Direct Plan Growth?"
    decision = guardrails.QueryRouter().classify(question)
    log_path = tmp_path / "retrieval.jsonl"

    chunks = retrieve.retrieve(
        question,
        decision=decision,
        bundle=bundle,
        collection=FakeCollection(),
        query_vector=[0.0] * 384,
        log_path=log_path,
    )

    log = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])

    assert [chunk.scheme_id for chunk in chunks] == ["hdfc-elss"]
    assert chunks[0].score == 0.8
    assert log["scheme_filter"] == "hdfc-elss"
    assert log["top_k"] == 4
    assert log["results"][0]["chunk_id"].startswith("hdfc-elss")


def test_low_score_chunks_are_dropped(tmp_path) -> None:
    bundle = load_config()
    question = "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"

    chunks = retrieve.retrieve(
        question,
        bundle=bundle,
        collection=LowScoreCollection(),
        query_vector=[0.0] * 384,
        log_path=tmp_path / "retrieval.jsonl",
    )

    assert chunks == []


def test_retrieval_log_redacts_pii_queries(tmp_path) -> None:
    bundle = load_config()
    question = "My PAN is ABCDE1234F, check my account."
    decision = guardrails.QueryRouter().classify(question)
    log_path = tmp_path / "retrieval.jsonl"

    retrieve.log_retrieval(question, decision, [], bundle, log_path=log_path)
    text = log_path.read_text(encoding="utf-8")

    assert "ABCDE1234F" not in text
    assert "[REDACTED]" in text
