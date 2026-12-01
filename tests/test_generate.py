"""Phase 7 tests: grounded answer formatting, refusals, and retries."""

from __future__ import annotations

import json

import pytest

from app import generate, guardrails, retrieve
from app.config import load_config


def _chunk() -> retrieve.ScoredChunk:
    bundle = load_config()
    return retrieve.ScoredChunk(
        chunk_id="hdfc-large-cap::expense_ratio::011",
        text="HDFC Large Cap Fund Direct Growth — Expense ratio\n0.99%\nRating\n4",
        source_url=bundle["sources"]["pages"][1]["url"],
        scheme_id="hdfc-large-cap",
        section_path="Expense ratio",
        doc_version="2026-11-20",
        score=0.85,
    )


def _use_fake_chunk(monkeypatch) -> None:
    monkeypatch.setattr(generate, "retrieve_chunks", lambda *args, **kwargs: [_chunk()])


def test_grounded_answer_has_one_link_and_required_footer(monkeypatch, tmp_path) -> None:
    bundle = load_config()
    _use_fake_chunk(monkeypatch)

    result = generate.handle_question(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        bundle=bundle,
        llm_fn=lambda system, prompt, cfg: "The expense ratio is 0.99%.",
        log_path=tmp_path / "answers.jsonl",
    )

    assert result["route"] == guardrails.ROUTE_ANSWER
    assert len(guardrails.extract_links(result["answer"])) == 1
    assert result["source_url"] == _chunk().source_url
    assert "Last updated from sources: 2026-11-20" in result["answer"]
    assert guardrails.sentence_count(result["answer"]) <= 3


def test_generation_log_has_stage_viewer_fields(monkeypatch, tmp_path) -> None:
    bundle = load_config()
    _use_fake_chunk(monkeypatch)

    result = generate.handle_question(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        bundle=bundle,
        llm_fn=lambda system, prompt, cfg: "The expense ratio is 0.99%.",
        log_path=tmp_path / "answers.jsonl",
    )
    lines = (tmp_path / "generation.jsonl").read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[-1])

    for field in (
        "provider",
        "model",
        "prompt_version",
        "answer",
        "citation",
        "citation_url",
        "sentence_count",
        "latency_ms",
    ):
        assert field in record
    assert record["answer"] == result["answer"]
    assert record["citation_url"] == result["source_url"]
    assert isinstance(record["latency_ms"], int)


def test_refusal_routes_never_call_llm(monkeypatch, tmp_path) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("LLM must not be called for refusals")

    cases = [
        ("Should I buy HDFC Mid Cap Fund now?", guardrails.ROUTE_REFUSE_ADVICE),
        ("Which fund has the best returns?", guardrails.ROUTE_REFUSE_RETURNS),
        ("My PAN is ABCDE1234F, check my account.", guardrails.ROUTE_REFUSE_PII),
        ("Expense ratio of HDFC Balanced Fund?", guardrails.ROUTE_REFUSE_NO_EVIDENCE),
    ]
    for question, expected_route in cases:
        result = generate.handle_question(
            question,
            bundle=load_config(),
            llm_fn=forbidden,
            log_path=tmp_path / "answers.jsonl",
        )
        assert result["route"] == expected_route
        assert len(guardrails.extract_links(result["answer"])) == 1


def test_pii_answer_log_is_redacted(monkeypatch, tmp_path) -> None:
    log_path = tmp_path / "answers.jsonl"
    generate.handle_question(
        "Email me at user@example.com",
        bundle=load_config(),
        llm_fn=lambda *args, **kwargs: pytest.fail("LLM must not be called"),
        log_path=log_path,
    )

    text = log_path.read_text(encoding="utf-8")
    assert "user@example.com" not in text
    assert "[REDACTED]" in text


def test_invalid_llm_output_retries_then_uses_fallback(monkeypatch, tmp_path) -> None:
    _use_fake_chunk(monkeypatch)

    def bad_llm(system, prompt, bundle):
        return "See https://fake.invalid and https://groww.in/help."

    result = generate.handle_question(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        bundle=load_config(),
        llm_fn=bad_llm,
        log_path=tmp_path / "answers.jsonl",
    )

    assert result["validation"]["retries"] == 1
    assert len(guardrails.extract_links(result["answer"])) == 1
    assert guardrails.sentence_count(result["answer"]) <= 3
    assert "https://fake.invalid" not in result["answer"]


def test_llm_failure_returns_service_error(monkeypatch, tmp_path) -> None:
    _use_fake_chunk(monkeypatch)

    def offline(system, prompt, bundle):
        raise RuntimeError("offline")

    result = generate.handle_question(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        bundle=load_config(),
        llm_fn=offline,
        log_path=tmp_path / "answers.jsonl",
    )

    assert result["route"] == guardrails.ROUTE_SERVICE_ERROR
    assert len(guardrails.extract_links(result["answer"])) == 1


def test_statement_question_uses_reference_link(monkeypatch, tmp_path) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("LLM must not be called for reference answers")

    result = generate.handle_question(
        "How do I download a capital-gains statement?",
        bundle=load_config(),
        llm_fn=forbidden,
        log_path=tmp_path / "answers.jsonl",
    )

    assert result["route"] == guardrails.ROUTE_ANSWER
    assert result["source_url"] == "https://groww.in/help"
    assert len(guardrails.extract_links(result["answer"])) == 1
