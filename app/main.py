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
  @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

  :root {
    --grow-emerald: #00D09C;
    --grow-teal: #00B386;
    --grow-mint: #E8FAF4;
    --grow-ink: #1E2229;
    --grow-slate: #44475B;
    --grow-muted: #7C7E8C;
    --grow-surface: #F9F9FF;
    --grow-card: #FFFFFF;
    --grow-border: #EAECEF;
    --grow-shadow: 0 4px 16px -2px rgba(30, 34, 41, 0.05), 0 2px 6px -1px rgba(30, 34, 41, 0.03);
  }

  html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif !important;
    color: var(--grow-ink);
  }
  .stApp { background: var(--grow-surface); }
  .block-container { max-width: 960px; padding-top: 2rem; padding-bottom: 4rem; }

  h1, h2, h3, h4 { color: var(--grow-ink); letter-spacing: -0.02em; }
  h2 { font-size: 28px; font-weight: 700; line-height: 36px; margin-bottom: 0.5rem; }
  [data-testid="stCaptionContainer"] p { color: var(--grow-muted); font-size: 12px; }

  .grow-verified {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.3rem 0.75rem;
    border-radius: 9999px;
    background: var(--grow-mint);
    color: #00533C;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
    text-transform: uppercase;
    margin-bottom: 0.75rem;
  }
  .grow-verified::before {
    content: "✓";
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 16px;
    height: 16px;
    border-radius: 9999px;
    background: var(--grow-emerald);
    color: #FFFFFF;
    font-size: 10px;
  }
  .grow-section-label {
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.01em;
    color: var(--grow-slate);
    margin: 0.75rem 0 0.5rem;
  }
  .grow-support {
    margin-top: 1.5rem;
    padding: 1.25rem;
    border-radius: 16px;
    border: 1px solid var(--grow-border);
    background: var(--grow-card);
    box-shadow: var(--grow-shadow);
  }
  .grow-support-title { font-size: 18px; font-weight: 600; color: var(--grow-ink); }
  .grow-support-body { font-size: 14px; line-height: 20px; color: var(--grow-slate); margin-top: 0.35rem; }

  .grow-answer-head { margin-bottom: 0.4rem; }
  .grow-pill {
    display: inline-flex;
    align-items: center;
    padding: 0.25rem 0.7rem;
    border-radius: 9999px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
    text-transform: uppercase;
  }
  .grow-pill--ok { background: var(--grow-mint); color: #00533C; }
  .grow-pill--neutral { background: #F4F6F8; color: var(--grow-slate); }
  .grow-pill--warn { background: #FFDAD6; color: #93000A; }

  .stButton button, .stDownloadButton button {
    min-height: 40px;
    border-radius: 9999px !important;
    border: 1px solid var(--grow-border) !important;
    background: var(--grow-card) !important;
    color: var(--grow-ink) !important;
    font-family: 'Plus Jakarta Sans', sans-serif !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    letter-spacing: 0.01em;
    padding: 0.35rem 0.9rem !important;
    box-shadow: none !important;
    transition: background 160ms ease, border-color 160ms ease, transform 160ms ease;
  }
  .stButton button:hover, .stDownloadButton button:hover {
    background: var(--grow-mint) !important;
    border-color: var(--grow-emerald) !important;
    color: #00533C !important;
    transform: translateY(-1px);
  }
  .stButton button[kind="primary"] {
    background: var(--grow-emerald) !important;
    border-color: var(--grow-emerald) !important;
    color: #FFFFFF !important;
  }

  [data-testid="stChatMessage"] {
    border-radius: 16px;
    border: 1px solid var(--grow-border);
    background: var(--grow-card);
    box-shadow: var(--grow-shadow);
    padding: 0.75rem 1rem;
    margin: 0.65rem 0;
  }
  [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) { background: #F4F6F8; }
  [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) { background: var(--grow-card); }
  [data-testid="stChatMessage"] .stMarkdown p { font-variant-numeric: tabular-nums; }

  [data-testid="stChatInput"] textarea {
    border-radius: 16px !important;
    border: 1px solid var(--grow-border) !important;
    background: var(--grow-card) !important;
    box-shadow: var(--grow-shadow) !important;
    padding: 0.9rem 3.5rem 0.9rem 1rem !important;
    font-family: 'Plus Jakarta Sans', sans-serif !important;
  }
  [data-testid="stChatInput"] textarea:focus {
    border-color: var(--grow-emerald) !important;
    box-shadow: 0 0 0 2px rgba(0, 208, 156, 0.15) !important;
  }

  [data-testid="stExpander"] {
    border-radius: 16px;
    border: 1px solid var(--grow-border);
    background: var(--grow-card);
    box-shadow: var(--grow-shadow);
    overflow: hidden;
    margin-bottom: 1rem;
  }
  [data-testid="stExpander"] summary {
    font-family: 'Plus Jakarta Sans', sans-serif !important;
    font-weight: 600;
    color: var(--grow-ink);
  }

  [data-testid="stTabs"] [role="tablist"] { gap: 0.5rem; border-bottom: none; }
  [data-testid="stTabs"] [role="tab"] {
    border-radius: 9999px;
    border: 1px solid var(--grow-border);
    background: var(--grow-card);
    color: var(--grow-slate);
    font-size: 12px;
    font-weight: 600;
    padding: 0.4rem 0.9rem;
  }
  [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    background: var(--grow-mint);
    border-color: var(--grow-emerald);
    color: #00533C;
  }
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
