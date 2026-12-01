"""Phase 1 configuration loader.

Loads config.yaml and sources.yaml, validates the Phase 1 constraints, and
exposes a helper for resolving artifact paths. Secrets are read from .env but
are not required until the LLM phase.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]


def get_secret(name: str) -> str | None:
    """Read a secret from the environment or Streamlit Cloud secrets."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st

        value = st.secrets.get(name)
    except Exception:
        return None
    return str(value) if value is not None else None


def _load_yaml(relative_path: str) -> dict[str, Any]:
    path = ROOT_DIR / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")

    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}

    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a mapping: {path}")
    return data


def load_config() -> dict[str, Any]:
    """Load and validate the Phase 1 configuration."""
    load_dotenv(ROOT_DIR / ".env")

    config = _load_yaml("config/config.yaml")
    sources = _load_yaml("config/sources.yaml")
    reference_links = _load_yaml("config/reference_links.yaml")

    pages = sources.get("pages") or []
    if len(pages) != 5:
        raise ValueError(f"Expected exactly 5 source pages, got {len(pages)}")

    for page in pages:
        missing = {"id", "label", "url"} - set(page)
        if missing:
            raise ValueError(f"Source page missing {sorted(missing)}: {page}")
        if not str(page["url"]).startswith("https://groww.in/mutual-funds/"):
            raise ValueError(f"Source URL is outside the approved corpus: {page['url']}")

    scraping = config.get("scraping", {})
    if scraping.get("follow_links") is not False:
        raise ValueError("config.scraping.follow_links must be false")

    if config.get("chunking", {}).get("strategy") != "section_table_v1":
        raise ValueError("config.chunking.strategy must be 'section_table_v1' in v0.1")

    if config.get("vector_db", {}).get("backend") != "chroma":
        raise ValueError("config.vector_db.backend must be 'chroma'")

    return {
        "config": config,
        "sources": sources,
        "reference_links": reference_links,
        "root_dir": ROOT_DIR,
        "provider_key_present": bool(
            get_secret(config.get("llm", {}).get("provider", "groq").upper() + "_API_KEY")
        ),
    }


def resolve_path(relative_path: str) -> Path:
    """Resolve a project-relative artifact path."""
    return ROOT_DIR / relative_path
