"""Guardrail tests: Phase 1 config constraints and Phase 7 route rules."""

from __future__ import annotations

import json

from app import guardrails
from app.config import load_config, resolve_path
from app.core.logging import append_jsonl, query_log_path


def test_sources_has_exactly_five_pages() -> None:
    bundle = load_config()
    assert len(bundle["sources"]["pages"]) == 5


def test_internal_link_following_is_disabled() -> None:
    assert load_config()["config"]["scraping"]["follow_links"] is False


def test_all_sources_are_approved_groww_urls() -> None:
    bundle = load_config()
    for page in bundle["sources"]["pages"]:
        assert page["url"].startswith("https://groww.in/mutual-funds/")


def test_chunking_strategy_is_fixed_for_v01() -> None:
    assert load_config()["config"]["chunking"]["strategy"] == "section_table_v1"


def test_expense_ratio_question_is_answer_route() -> None:
    decision = guardrails.QueryRouter().classify(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    )

    assert decision.route == guardrails.ROUTE_ANSWER
    assert "hdfc-large-cap" in decision.scheme_ids


def test_pii_query_is_refused_and_not_logged(tmp_path) -> None:
    question = "My PAN is ABCDE1234F, check my account."
    decision = guardrails.QueryRouter().classify(question)

    assert decision.route == guardrails.ROUTE_REFUSE_PII
    assert guardrails.safe_query(question, decision) == "[REDACTED]"

    path = query_log_path(tmp_path)
    append_jsonl(path, {"query": guardrails.safe_query(question, decision)})
    assert "ABCDE1234F" not in path.read_text(encoding="utf-8")


def test_what_is_pan_is_not_treated_as_pii_data() -> None:
    decision = guardrails.QueryRouter().classify("What is PAN?")

    assert decision.route != guardrails.ROUTE_REFUSE_PII


def test_returns_route_precedes_advice_route() -> None:
    decision = guardrails.QueryRouter().classify("Which fund has the best returns?")

    assert decision.route == guardrails.ROUTE_REFUSE_RETURNS


def test_advice_question_is_refused() -> None:
    decision = guardrails.QueryRouter().classify("Should I buy HDFC Mid Cap Fund now?")

    assert decision.route == guardrails.ROUTE_REFUSE_ADVICE


def test_empty_and_long_questions_are_validation_errors() -> None:
    router = guardrails.QueryRouter()
    assert router.classify("   ").route == guardrails.ROUTE_VALIDATION
    assert router.classify("x" * 600).route == guardrails.ROUTE_VALIDATION


def test_multiple_schemes_are_rejected() -> None:
    decision = guardrails.QueryRouter().classify(
        "Compare expense ratios of Large Cap and Mid Cap."
    )

    assert decision.route == guardrails.ROUTE_REFUSE_NO_EVIDENCE


def test_out_of_scope_scheme_is_rejected() -> None:
    decision = guardrails.QueryRouter().classify(
        "Expense ratio of HDFC Balanced Fund?"
    )

    assert decision.route == guardrails.ROUTE_REFUSE_NO_EVIDENCE


def test_statement_question_uses_reference_link_route() -> None:
    decision = guardrails.QueryRouter().classify(
        "How do I download a capital-gains statement?"
    )

    assert decision.route == guardrails.ROUTE_ANSWER
    assert decision.reference_topic == "statement_download"
    assert guardrails.link_for_topic("statement_download").startswith("https://groww.in/")


def test_typo_is_normalized() -> None:
    decision = guardrails.QueryRouter().classify("expence ratio of Large Cap?")

    assert decision.normalized_query.startswith("expense ratio")
    assert decision.route == guardrails.ROUTE_ANSWER


def test_answer_validation_enforces_one_allowed_link_and_brevity() -> None:
    bundle = load_config()
    allowed = guardrails.allowed_urls(bundle)
    source = next(page["url"] for page in bundle["sources"]["pages"])

    good = guardrails.format_answer("The fund size is stated in the source.", source, "2026-11-20")
    assert guardrails.validate_answer(good, allowed, bundle=bundle)[0] is True

    two_links = good + f"\nAlso see {guardrails.link_for_topic('statement_download', bundle)}"
    assert guardrails.validate_answer(two_links, allowed, bundle=bundle)[0] is False

    four_sentences = guardrails.format_answer("One. Two. Three. Four.", source, "2026-11-20")
    assert guardrails.validate_answer(four_sentences, allowed, bundle=bundle)[0] is False

    fake_link = guardrails.format_answer("See this.", "https://fake.invalid", "2026-11-20")
    assert guardrails.validate_answer(fake_link, allowed, bundle=bundle)[0] is False


def test_chunk_file_still_contains_unique_ids() -> None:
    ids = []
    for line in resolve_path("data/chunks/chunks.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            ids.append(json.loads(line)["chunk_id"])
    assert len(ids) == len(set(ids))
