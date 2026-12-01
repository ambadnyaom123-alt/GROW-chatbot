"""Chat rendering for the Streamlit UI.

The module never imports Streamlit at import time so the components can be unit
tested with a lightweight fake ``st`` object.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any, Callable

from app import guardrails

TRUST_BADGE = "Groww Fund Facts · Verified"
HEADLINE = "Mutual Funds & FAQ Guide"
WELCOME_LINE = "Hi — I answer facts about HDFC mutual fund schemes from official public pages."
NOTE = "Facts-only. No investment advice."
CHAT_INPUT_LABEL = "Ask a factual scheme question..."
SUPPORT_TITLE = "Still have a factual question?"
SUPPORT_BODY = (
    "Ask above for scheme facts from the five approved Groww pages. Advice, returns "
    "comparisons, and personal account questions are refused by design."
)
EXAMPLES = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
    "How do I download a capital-gains statement?",
]

FOLLOW_UPS = [
    "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?",
    "What is the expense ratio of HDFC Equity Fund Direct Growth?",
    "How do I download a capital-gains statement?",
    "Should I buy HDFC Mid Cap Fund now?",
]

ROUTE_LABELS = {
    "ANSWER": "Grounded answer",
    "REFUSE_ADVICE": "Advice refused",
    "REFUSE_RETURNS": "Returns refused",
    "REFUSE_PII": "PII refused",
    "REFUSE_VALIDATION": "Question needs detail",
    "REFUSE_NO_EVIDENCE": "Not in listed sources",
    "SERVICE_ERROR": "Service unavailable",
}
ROUTE_BADGE_CLASSES = {
    "ANSWER": "grow-pill--ok",
    "REFUSE_ADVICE": "grow-pill--warn",
    "REFUSE_RETURNS": "grow-pill--warn",
    "REFUSE_PII": "grow-pill--warn",
    "REFUSE_VALIDATION": "grow-pill--neutral",
    "REFUSE_NO_EVIDENCE": "grow-pill--neutral",
    "SERVICE_ERROR": "grow-pill--warn",
}

HISTORY_LIMIT = 8

AskFn = Callable[[str], dict[str, Any]]


def _safe_text(value: Any) -> str:
    return guardrails.redact_pii(str(value))


def _citation(result: dict[str, Any]) -> str | None:
    return (
        result.get("citation")
        or result.get("citation_url")
        or result.get("source_url")
    )


def _route_label(route: str) -> str:
    return ROUTE_LABELS.get(route, route or "Unknown route")


def _route_badge(route: str) -> str:
    """Return a static, escaped pill for the route label."""
    badge_class = ROUTE_BADGE_CLASSES.get(route, "grow-pill--neutral")
    label = escape(_route_label(route))
    return (
        f'<div class="grow-answer-head">'
        f'<span class="grow-pill {badge_class}">{label}</span>'
        f"</div>"
    )


def _transcript(messages: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for item in messages:
        result = item["result"]
        lines.append(
            json.dumps(
                {
                    "question": _safe_text(item["question"]),
                    "route": result.get("route", ""),
                    "answer": _safe_text(result.get("answer", "")),
                    "source": _citation(result),
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines)


def _render_answer_card(st: Any, result: dict[str, Any], index: int) -> None:
    """Render one answer with details, feedback, and privacy-safe metadata."""
    route = str(result.get("route", ""))
    chunks = result.get("chunks") or []

    st.markdown(_route_badge(route), unsafe_allow_html=True)
    st.write(result.get("answer", ""))
    st.caption(f"Route: {escape(route)}")
    if chunks:
        st.caption(
            f"Retrieved {len(chunks)} grounded chunks. Open Stage data for details."
        )

    detail_key = f"details::{index}"
    if st.button(
        "Hide details" if st.session_state.get(detail_key) else "Why this answer?",
        key=detail_key,
    ):
        st.session_state[detail_key] = not bool(st.session_state.get(detail_key))

    if st.session_state.get(detail_key):
        st.json(
            {
                "route": route,
                "provider": result.get("provider", ""),
                "model": result.get("model", ""),
                "prompt_version": result.get("prompt_version", ""),
                "latency_ms": result.get("latency_ms", 0),
                "validation": result.get("validation", {}),
                "chunks": [
                    {
                        "chunk_id": chunk.get("chunk_id"),
                        "score": chunk.get("score"),
                        "source_url": chunk.get("source_url"),
                        "section_path": chunk.get("section_path"),
                    }
                    for chunk in chunks
                ],
            }
        )

    feedback_key = f"feedback::{index}"
    if st.button("👍 Helpful", key=f"helpful::{index}"):
        st.session_state[feedback_key] = "helpful"
    if st.button("👎 Not helpful", key=f"not_helpful::{index}"):
        st.session_state[feedback_key] = "not helpful"
    if st.session_state.get(feedback_key):
        st.caption(f"Thanks — marked as {st.session_state[feedback_key]} for this session.")


def render_chat(st: Any, ask: AskFn | None = None) -> dict[str, Any] | None:
    """Render the interactive chat header, examples, input, and answer history."""
    if ask is None:
        from app.generate import handle_question as ask

    st.markdown(
        f'<div class="grow-verified">{escape(TRUST_BADGE)}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(f"## {HEADLINE}")
    st.write(WELCOME_LINE)
    st.caption(NOTE)

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    pending: str | None = None
    clear_requested = False

    intro_col, action_col = st.columns([4, 1])
    with intro_col:
        st.markdown('<div class="grow-section-label">Try an example:</div>', unsafe_allow_html=True)
        for example in EXAMPLES:
            if st.button(example, key=f"example::{example}"):
                pending = example
    with action_col:
        st.markdown('<div class="grow-section-label">Chat tools</div>', unsafe_allow_html=True)
        if st.button("Clear chat", key="clear_chat"):
            clear_requested = True
        transcript = _transcript(st.session_state["messages"])
        st.download_button(
            "Download transcript",
            data=transcript or "(no messages yet)\n",
            file_name="groww_faq_transcript.jsonl",
            mime="application/x-ndjson",
        )

    for follow_up in FOLLOW_UPS:
        if st.button(follow_up, key=f"follow_up::{follow_up}"):
            pending = follow_up

    with st.expander("What can I ask?"):
        st.write(
            "Ask for factual scheme details that appear in the five approved Groww pages, "
            "such as expense ratio, exit load, or a help-centre procedure. Advice, returns "
            "comparisons, predictions, and personal account questions are refused by design."
        )

    question = st.chat_input(CHAT_INPUT_LABEL) or pending

    if clear_requested:
        st.session_state["messages"] = []
        st.session_state.pop("last_result", None)
        st.caption("Chat cleared.")

    if question:
        with st.spinner("Checking sources..."):
            result = ask(question)
        st.session_state["messages"].append({"question": question, "result": result})
        st.session_state["messages"] = st.session_state["messages"][-HISTORY_LIMIT:]
        st.session_state["last_result"] = result

    for index, item in enumerate(st.session_state["messages"]):
        with st.chat_message("user"):
            st.write(_safe_text(item["question"]))
        with st.chat_message("assistant"):
            _render_answer_card(st, item["result"], index)

    st.markdown(
        '<div class="grow-support">'
        f'<div class="grow-support-title">{escape(SUPPORT_TITLE)}</div>'
        f'<div class="grow-support-body">{escape(SUPPORT_BODY)}</div>'
        "</div>",
        unsafe_allow_html=True,
    )

    return st.session_state.get("last_result")
