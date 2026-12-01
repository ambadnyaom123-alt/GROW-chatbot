"""Chat rendering for the Streamlit UI.

The module never imports Streamlit at import time so the components can be unit
tested with a lightweight fake ``st`` object.
"""

from __future__ import annotations

from typing import Any, Callable

WELCOME_LINE = "Hi — I answer facts about HDFC mutual fund schemes from official public pages."
NOTE = "Facts-only. No investment advice."
CHAT_INPUT_LABEL = "Ask a factual scheme question..."
EXAMPLES = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
    "How do I download a capital-gains statement?",
]

AskFn = Callable[[str], dict[str, Any]]


def render_chat(st: Any, ask: AskFn | None = None) -> dict[str, Any] | None:
    """Render the chat header, examples, input, and latest answer."""
    if ask is None:
        from app.generate import handle_question as ask

    st.write(WELCOME_LINE)
    st.caption(NOTE)

    st.write("Try an example:")
    for example in EXAMPLES:
        if st.button(example, key=f"example::{example}"):
            st.session_state["pending_question"] = example

    question = st.chat_input(CHAT_INPUT_LABEL) or st.session_state.pop(
        "pending_question", None
    )

    if question:
        with st.spinner("Checking sources..."):
            result = ask(question)
        st.session_state["last_result"] = result

        st.markdown("**Answer**")
        st.write(result.get("answer", ""))
        st.caption(f"Route: {result.get('route', '')}")
        citation = (
            result.get("citation")
            or result.get("citation_url")
            or result.get("source_url")
        )
        if citation:
            st.caption(f"Citation: {citation}")

    last_result = st.session_state.get("last_result")
    if last_result and last_result.get("chunks"):
        st.caption(
            f"Retrieved {len(last_result['chunks'])} grounded chunks. "
            "Open Stage data for details."
        )

    return last_result
