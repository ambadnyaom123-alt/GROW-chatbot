"""Phase 7 — generate grounded answers or safe refusals."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app import guardrails
from app import retrieve as retrieval
from app.config import get_secret, load_config
from app.core.logging import answer_log_path, append_jsonl, generation_log_path
from app.guardrails import Decision

PROMPT_VERSION = "v1"

SYSTEM_PROMPT = (
    "You are a facts-only assistant for public Groww mutual fund scheme pages. "
    "Use only the provided context. Never give investment advice, predictions, "
    "performance comparisons, or figures not present in the context. "
    "Do not include URLs, citations, or source labels in the body. "
    "Answer in at most {max_sentences} short sentences. "
    "If the answer is not in the context, reply exactly: NOT_IN_CONTEXT"
)


@dataclass
class AnswerResult:
    route: str
    answer: str
    source_url: str | None
    chunks: list[retrieval.ScoredChunk]
    validation: dict[str, Any]
    provider: str = ""
    model: str = ""
    prompt_version: str = PROMPT_VERSION
    latency_ms: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "answer": self.answer,
            "source_url": self.source_url,
            "citation": self.source_url,
            "citation_url": self.source_url,
            "provider": self.provider,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "sentence_count": guardrails.sentence_count(self.answer),
            "latency_ms": self.latency_ms,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
            "validation": self.validation,
        }


def call_llm(system_prompt: str, user_prompt: str, bundle: dict[str, Any]) -> str:
    """Call the configured Groq model, with one retry on transport errors."""
    llm_cfg = bundle["config"]["llm"]
    provider = llm_cfg.get("provider")
    if provider != "groq":
        raise RuntimeError(f"Unsupported LLM provider: {provider}")

    api_key = get_secret("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set")

    from groq import Groq

    client = Groq(api_key=api_key)
    last_error: Exception | None = None
    for _ in range(2):
        try:
            response = client.chat.completions.create(
                model=llm_cfg["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0,
                max_tokens=300,
            )
            content = response.choices[0].message.content or ""
            return content.strip()
        except Exception as exc:  # one retry for transient provider errors
            last_error = exc
    raise RuntimeError(f"Groq request failed after retry: {last_error}")


def build_context(chunks: list[retrieval.ScoredChunk]) -> str:
    parts: list[str] = []
    for index, chunk in enumerate(chunks, 1):
        parts.append(
            "\n".join(
                [
                    f"[{index}] chunk_id={chunk.chunk_id}",
                    f"source_url={chunk.source_url}",
                    f"section_path={chunk.section_path}",
                    f"text={chunk.text}",
                ]
            )
        )
    return "\n\n".join(parts)


def fallback_body(chunk: retrieval.ScoredChunk) -> str:
    """Deterministic extractive fallback when the LLM output fails validation."""
    lines = [line.strip() for line in chunk.text.splitlines()[1:] if line.strip()]
    fact = " ".join(lines[:4])[:240].rstrip()
    if not fact:
        fact = chunk.section_path or "the listed source"
    return f"From the listed source: {fact}."


def retrieve_chunks(
    question: str,
    decision: Decision,
    bundle: dict[str, Any],
    model: Any | None,
    collection: Any | None,
    query_vector: Any | None,
    log_path: Any,
) -> list[retrieval.ScoredChunk]:
    return retrieval.retrieve(
        question,
        decision=decision,
        bundle=bundle,
        collection=collection,
        model=model,
        query_vector=query_vector,
        log_path=log_path,
    )


def _log_answer(
    question: str,
    decision: Decision,
    result: AnswerResult,
    bundle: dict[str, Any] | None,
    log_path: Any,
) -> None:
    path = log_path or answer_log_path()
    created_at = datetime.now(timezone.utc).isoformat()
    record = {
        "created_at": created_at,
        "route": result.route,
        "query": guardrails.safe_query(question, decision),
        "source_url": result.source_url,
        "chunk_ids": [chunk.chunk_id for chunk in result.chunks],
        "validation": result.validation,
    }
    append_jsonl(path, record)

    generation_record = {
        "created_at": created_at,
        "route": result.route,
        "query": guardrails.safe_query(question, decision),
        "provider": result.provider,
        "model": result.model,
        "prompt_version": result.prompt_version,
        "answer": result.answer,
        "citation": result.source_url,
        "citation_url": result.source_url,
        "source_url": result.source_url,
        "sentence_count": guardrails.sentence_count(result.answer),
        "latency_ms": result.latency_ms,
        "chunk_ids": [chunk.chunk_id for chunk in result.chunks],
        "validation": result.validation,
    }
    generation_path = (
        Path(log_path).with_name("generation.jsonl")
        if log_path is not None
        else generation_log_path()
    )
    append_jsonl(generation_path, generation_record)


def _result(
    route: str,
    answer: str,
    question: str,
    decision: Decision,
    chunks: list[retrieval.ScoredChunk],
    bundle: dict[str, Any],
    validation: dict[str, Any],
    log_path: Any,
    latency_ms: int = 0,
) -> AnswerResult:
    links = guardrails.extract_links(answer)
    llm_cfg = bundle["config"].get("llm", {})
    result = AnswerResult(
        route=route,
        answer=answer,
        source_url=links[0] if links else None,
        chunks=chunks,
        validation=validation,
        provider=str(llm_cfg.get("provider", "")),
        model=str(llm_cfg.get("model", "")),
        prompt_version=PROMPT_VERSION,
        latency_ms=latency_ms,
    )
    _log_answer(question, decision, result, bundle, log_path)
    return result


def _refusal(
    route: str,
    message: str,
    topic: str,
    question: str,
    decision: Decision,
    bundle: dict[str, Any],
    log_path: Any,
    latency_ms: int = 0,
) -> AnswerResult:
    link = guardrails.link_for_topic(topic, bundle)
    answer = guardrails.format_answer(message, link)
    ok, errors = guardrails.validate_answer(answer, bundle=bundle)
    return _result(
        route,
        answer,
        question,
        decision,
        [],
        bundle,
        {"valid": ok, "errors": errors, "retries": 0},
        log_path,
        latency_ms=latency_ms,
    )


def _generate_body(
    question: str,
    chunks: list[retrieval.ScoredChunk],
    bundle: dict[str, Any],
    llm_fn: Any,
    source_url: str,
    doc_version: str,
) -> tuple[str, int, list[str], bool]:
    """Return body, attempts, validation errors, and whether the LLM failed."""
    max_sentences = int(bundle["config"]["llm"].get("max_answer_sentences", 3))
    system_prompt = SYSTEM_PROMPT.format(max_sentences=max_sentences)
    user_prompt = (
        f"Question: {question}\n\n"
        f"Context:\n{build_context(chunks)}\n\n"
        "Return only the answer body."
    )
    errors: list[str] = []
    saw_response = False

    for attempt in range(2):
        prompt = user_prompt
        if attempt == 1:
            prompt += (
                "\n\nThe previous answer failed validation. Return one factual answer body "
                f"of at most {max_sentences} sentences, with no links and no PII."
            )
        try:
            raw = llm_fn(system_prompt, prompt, bundle)
        except Exception as exc:
            errors = [f"LLM error: {exc}"]
            continue

        saw_response = True
        body = guardrails.body_only(str(raw))
        if body.upper() == "NOT_IN_CONTEXT":
            return "", attempt + 1, ["not_in_context"], False

        candidate = guardrails.format_answer(body, source_url, doc_version)
        ok, errors = guardrails.validate_answer(candidate, bundle=bundle)
        if ok:
            return body, attempt + 1, [], False

    if not saw_response:
        return "", 2, errors, True
    return fallback_body(chunks[0]), 2, errors, False


def handle_question(
    question: str,
    bundle: dict[str, Any] | None = None,
    model: Any | None = None,
    collection: Any | None = None,
    query_vector: Any | None = None,
    llm_fn: Any | None = None,
    log_path: Any = None,
) -> dict[str, Any]:
    """Run PII/intent routing, retrieval, generation, and validation."""
    started_at = time.perf_counter()

    def elapsed_ms() -> int:
        return int((time.perf_counter() - started_at) * 1000)

    bundle = bundle or load_config()
    decision = guardrails.QueryRouter().classify(question)
    llm = llm_fn or call_llm

    if decision.route == guardrails.ROUTE_VALIDATION:
        return _refusal(
            guardrails.ROUTE_VALIDATION,
            decision.message,
            "validation",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if decision.route == guardrails.ROUTE_REFUSE_PII:
        return _refusal(
            guardrails.ROUTE_REFUSE_PII,
            decision.message,
            "pii_refusal",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if decision.route == guardrails.ROUTE_REFUSE_RETURNS:
        return _refusal(
            guardrails.ROUTE_REFUSE_RETURNS,
            decision.message,
            "returns_refusal",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if decision.route == guardrails.ROUTE_REFUSE_ADVICE:
        return _refusal(
            guardrails.ROUTE_REFUSE_ADVICE,
            decision.message,
            "advice_refusal",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if decision.route == guardrails.ROUTE_REFUSE_NO_EVIDENCE:
        return _refusal(
            guardrails.ROUTE_REFUSE_NO_EVIDENCE,
            decision.message,
            "no_evidence",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if decision.reference_topic == "statement_download":
        link = guardrails.link_for_topic("statement_download", bundle)
        body = "Groww's help centre explains how to download a capital-gains statement."
        answer = guardrails.format_answer(body, link)
        ok, errors = guardrails.validate_answer(answer, bundle=bundle)
        result = _result(
            guardrails.ROUTE_ANSWER,
            answer,
            question,
            decision,
            [],
            bundle,
            {"valid": ok, "errors": errors, "retries": 0},
            log_path,
            latency_ms=elapsed_ms(),
        )
        return result.as_dict()

    chunks = retrieve_chunks(
        question, decision, bundle, model, collection, query_vector, log_path
    )
    if not chunks:
        return _refusal(
            guardrails.ROUTE_REFUSE_NO_EVIDENCE,
            "That is not in the listed sources.",
            "no_evidence",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    top = chunks[0]
    source_url = top.source_url
    if source_url not in guardrails.allowed_urls(bundle):
        return _refusal(
            guardrails.ROUTE_SERVICE_ERROR,
            "The retrieved citation is outside the allowlist. Please try again.",
            "service_error",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    doc_version = top.doc_version or date.today().isoformat()
    body, attempts, errors, llm_failed = _generate_body(
        decision.normalized_query or question,
        chunks,
        bundle,
        llm,
        source_url,
        doc_version,
    )

    if llm_failed:
        return _refusal(
            guardrails.ROUTE_SERVICE_ERROR,
            "The answer service is unavailable right now. Please try again later.",
            "service_error",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    if errors and "not_in_context" in errors:
        return _refusal(
            guardrails.ROUTE_REFUSE_NO_EVIDENCE,
            "That is not in the listed sources.",
            "no_evidence",
            question,
            decision,
            bundle,
            log_path,
            latency_ms=elapsed_ms(),
        ).as_dict()

    answer = guardrails.format_answer(body, source_url, doc_version)
    ok, final_errors = guardrails.validate_answer(answer, bundle=bundle)
    if not ok:
        answer = guardrails.format_answer(fallback_body(top), source_url, doc_version)
        ok, final_errors = guardrails.validate_answer(answer, bundle=bundle)

    result = _result(
        guardrails.ROUTE_ANSWER,
        answer,
        question,
        decision,
        chunks,
        bundle,
        {
            "valid": ok,
            "errors": final_errors,
            "retries": max(attempts - 1, 0),
            "validation_errors_before_fallback": errors,
        },
        log_path,
        latency_ms=elapsed_ms(),
    )
    return result.as_dict()
