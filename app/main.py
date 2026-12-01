"""Streamlit entrypoint for the facts-only RAG demo."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.ui.chat import render_chat
from app.ui.stage_viewer import render_stage_viewer

CUSTOM_CSS = """
<style>
  .block-container { padding-top: 2rem; padding-bottom: 4rem; max-width: 1180px; }
  [data-testid="stChatMessage"] {
    border-radius: 14px;
    padding: 0.6rem 0.9rem;
    margin: 0.4rem 0;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.08);
  }
  [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
    background: #eef6ff;
  }
  [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
    background: #f6fbf7;
  }
  .stButton button { border-radius: 10px; }
  .stDownloadButton button { border-radius: 10px; }
  h2 { margin-bottom: 0.4rem; }
</style>
"""


def main() -> None:
    import streamlit as st

    st.set_page_config(
        page_title="Groww Mutual Fund FAQ",
        page_icon="📘",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    last_result: dict[str, Any] | None = render_chat(st)

    with st.expander("Stage data"):
        render_stage_viewer(st, last_result)


if __name__ == "__main__":
    main()
