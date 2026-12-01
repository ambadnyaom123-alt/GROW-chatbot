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


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="Groww Mutual Fund FAQ", page_icon="📘")
    last_result: dict[str, Any] | None = render_chat(st)

    with st.expander("Stage data"):
        render_stage_viewer(st, last_result)


if __name__ == "__main__":
    main()
