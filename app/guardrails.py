"""Phase 7 — PII detection, intent routing, citation and brevity validation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.config import load_config

MAX_QUERY_CHARS = 500

ROUTE_ANSWER = "ANSWER"
ROUTE_VALIDATION = "VALIDATION"
ROUTE_REFUSE_PII = "REFUSE_PII"
ROUTE_REFUSE_RETURNS = "REFUSE_RETURNS"
ROUTE_REFUSE_ADVICE = "REFUSE_ADVICE"
ROUTE_REFUSE_NO_EVIDENCE = "REFUSE_NO_EVIDENCE"
ROUTE_SERVICE_ERROR = "SERVICE_ERROR"

_LINK_RE = re.compile(r"https?://[^\s<>]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pan", re.compile(r"\bpan\b[\s:#-]*(?:number\s*)?(?:is\s*)?[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    ("my_pan", re.compile(r"\bmy\s+pan\b", re.I)),
    ("aadhaar", re.compile(r"\baadhaar\b[\s:#-]*\d{12}\b|\b\d{12}\b", re.I)),
    ("otp", re.compile(r"\botp\b[\s:#-]*\d{4,6}\b", re.I)),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("phone", re.compile(r"\b(?:\+?91[\s-]?)?[6-9]\d{9}\b")),
    ("account", re.compile(r"\b(?:account|acct)\b[\s:#-]*\d{6,}\b", re.I)),
)

RETURNS_RE = re.compile(
    r"\b(?:returns?|cagr|rank(?:ing|ings)?|performance|past performance|historical returns?)\b",
    re.I,
)
ADVICE_RE = re.compile(
    r"\b(?:should i|buy|sell|recommend(?:ation|ations)?|best|portfolio|invest now|worth investing)\b",
    re.I,
)
STATEMENT_RE = re.compile(
    r"\b(?:capital[- ]gains?|capital gain)\b.*\bstatement\b|\bstatement\b.*\bdownload\b",
    re.I,
)
OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:balanced|small[- ]cap|hybrid|debt|liquid|gold|index fund|nifty|balanced advantage)\b",
    re.I,
)

SYNONYMS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bexpence\b", re.I), "expense"),
    (re.compile(r"\bexpences\b", re.I), "expenses"),
    (re.compile(r"\block\s*in\b", re.I), "lock-in"),
    (re.compile(r"\bflexicap\b", re.I), "flexi cap"),
)

SCHEMES: dict[str, tuple[str, ...]] = {
    "hdfc-amc": (
        "hdfc mutual fund",
        "hdfc amc",
        "fund house",
    ),
    "hdfc-large-cap": (
        "hdfc large cap fund direct growth",
        "hdfc large cap fund",
        "hdfc large cap",
        "large cap fund",
        "large cap",
    ),
    "hdfc-flexi-cap": (
        "hdfc flexi cap fund direct growth",
        "hdfc flexi cap fund",
        "hdfc flexi cap",
        "flexi cap fund",
        "flexi cap",
        "flexicap",
    ),
    "hdfc-elss": (
        "hdfc elss tax saver fund direct plan growth",
        "hdfc elss tax saver fund",
        "hdfc elss",
        "elss tax saver",
        "tax saver",
        "elss",
    ),
    "hdfc-mid-cap": (
        "hdfc mid cap fund direct growth",
        "hdfc mid cap fund",
        "hdfc mid cap",
        "mid cap fund",
        "mid cap",
    ),
}

_TOPIC_TO_USE = {
    "pii_refusal": "advice_refusal",
    "advice_refusal": "advice_refusal",
    "returns_refusal": "returns_refusal",
    "statement_download": "statement_download",
    "factsheet_pointer": "factsheet_pointer",
    "no_evidence": "statement_download",
    "service_error": "statement_download",
    "validation": "statement_download",
}


@dataclass
class Decision:
    route: str
    reason: str = ""
    normalized_query: str = ""
    redacted_query: str = ""
    scheme_ids: list[str] = field(default_factory=list)
    reference_topic: str | None = None
    message: str = ""


def normalize_query(query: str) -> str:
    text = re.sub(r"\s+", " ", query or "").strip().lower()
    for pattern, replacement in SYNONYMS:
        text = pattern.sub(replacement, text)
    return text


def redact_pii(text: str) -> str:
    redacted = text or ""
    for _, pattern in PII_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def safe_query(query: str, decision: Decision | None = None) -> str:
    """Return a value safe to persist in stage logs."""
    if decision is not None and decision.route == ROUTE_REFUSE_PII:
        return "[REDACTED]"
    cleaned = redact_pii(query)
    return "[REDACTED]" if cleaned != query else query


def detect_schemes(query: str) -> list[str]:
    text = normalize_query(query)
    matches: list[str] = []
    for scheme_id, aliases in SCHEMES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            pattern = re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])")
            if pattern.search(text):
                matches.append(scheme_id)
                break
    return matches


def extract_links(text: str) -> list[str]:
    links: list[str] = []
    for raw in _LINK_RE.findall(text or ""):
        link = raw.rstrip(".,;:!?)")
        if link not in links:
            links.append(link)
    return links


def body_only(text: str) -> str:
    lines = [
        line
        for line in (text or "").splitlines()
        if not line.strip().startswith("Last updated from sources:")
        and not line.strip().startswith("Source:")
    ]
    return "\n".join(lines).strip()


def sentence_count(text: str) -> int:
    body = body_only(text)
    if not body:
        return 0
    return len([part for part in _SENTENCE_RE.split(body) if part.strip()])


def allowed_urls(bundle: dict[str, Any] | None = None) -> set[str]:
    bundle = bundle or load_config()
    urls = {page["url"] for page in bundle["sources"]["pages"]}
    urls.update(link["url"] for link in bundle["reference_links"]["links"])
    return urls


def link_for_topic(topic: str, bundle: dict[str, Any] | None = None) -> str:
    bundle = bundle or load_config()
    used_for = _TOPIC_TO_USE.get(topic, topic)
    for link in bundle["reference_links"]["links"]:
        values = {value.strip() for value in str(link.get("used_for", "")).split(",")}
        if used_for in values or topic in values:
            return str(link["url"])
    raise ValueError(f"No official reference link configured for topic: {topic}")


def format_answer(body: str, source_url: str, doc_version: str | None = None) -> str:
    clean_body = body_only(body)
    if not clean_body:
        raise ValueError("Answer body is empty")
    updated = doc_version or date.today().isoformat()
    return f"{clean_body}\n\nLast updated from sources: {updated}\nSource: {source_url}"


def validate_answer(
    text: str,
    allowed: set[str] | None = None,
    max_sentences: int = 3,
    bundle: dict[str, Any] | None = None,
) -> tuple[bool, list[str]]:
    """Validate the one-link, one-source, brevity, and no-PII contract."""
    errors: list[str] = []
    links = extract_links(text)
    if len(links) != 1:
        errors.append(f"Expected exactly one link, found {len(links)}")
    else:
        allowed_set = allowed if allowed is not None else allowed_urls(bundle)
        if links[0] not in allowed_set:
            errors.append("Citation is not in the allowlist")

    body = body_only(text)
    if sentence_count(text) > max_sentences:
        errors.append(f"Answer body exceeds {max_sentences} sentences")
    if redact_pii(body) != body:
        errors.append("Answer body contains PII")
    return (not errors), errors


class QueryRouter:
    """Classify a user question before any retrieval or logging happens."""

    def classify(self, query: str) -> Decision:
        raw = query or ""
        stripped = raw.strip()
        if not stripped:
            return Decision(
                route=ROUTE_VALIDATION,
                reason="empty_query",
                redacted_query="",
                message="Please enter a question.",
            )
        if len(stripped) > MAX_QUERY_CHARS:
            return Decision(
                route=ROUTE_VALIDATION,
                reason="query_too_long",
                redacted_query=safe_query(stripped),
                message="Please ask a shorter question.",
            )

        redacted = redact_pii(stripped)
        if redacted != stripped:
            return Decision(
                route=ROUTE_REFUSE_PII,
                reason="pii_detected",
                redacted_query="[REDACTED]",
                message=(
                    "I can’t use personal or account details. Please don’t share PAN, "
                    "Aadhaar, OTP, email, phone, or account numbers."
                ),
            )

        normalized = normalize_query(stripped)
        schemes = detect_schemes(normalized)
        reference_topic = "statement_download" if STATEMENT_RE.search(normalized) else None

        if RETURNS_RE.search(normalized):
            return Decision(
                route=ROUTE_REFUSE_RETURNS,
                reason="returns_or_performance",
                normalized_query=normalized,
                redacted_query=redacted,
                message=(
                    "I can’t compare returns, CAGR, rank, or performance. "
                    "Please check the official factsheet for that information."
                ),
            )

        if ADVICE_RE.search(normalized):
            return Decision(
                route=ROUTE_REFUSE_ADVICE,
                reason="investment_advice",
                normalized_query=normalized,
                redacted_query=redacted,
                message=(
                    "I can’t recommend investments or tell you what to buy or sell. "
                    "I can only share facts from the listed public sources."
                ),
            )

        if len(schemes) > 1:
            return Decision(
                route=ROUTE_REFUSE_NO_EVIDENCE,
                reason="multiple_schemes",
                normalized_query=normalized,
                redacted_query=redacted,
                scheme_ids=schemes,
                message="Please ask about one scheme at a time.",
            )

        if OUT_OF_SCOPE_RE.search(normalized) or (
            "hdfc" in normalized and "fund" in normalized and not schemes
        ):
            return Decision(
                route=ROUTE_REFUSE_NO_EVIDENCE,
                reason="scheme_not_in_corpus",
                normalized_query=normalized,
                redacted_query=redacted,
                scheme_ids=schemes,
                message="That scheme is not in the listed sources.",
            )

        if not schemes and not reference_topic:
            return Decision(
                route=ROUTE_REFUSE_NO_EVIDENCE,
                reason="no_scheme_or_reference",
                normalized_query=normalized,
                redacted_query=redacted,
                message="That is not in the listed sources.",
            )

        return Decision(
            route=ROUTE_ANSWER,
            reason="factual",
            normalized_query=normalized,
            redacted_query=redacted,
            scheme_ids=schemes,
            reference_topic=reference_topic,
        )
