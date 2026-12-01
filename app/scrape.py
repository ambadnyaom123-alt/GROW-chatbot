"""Phase 2 — scrape only the five shared public pages.

Hard rules:
- The only fetchable URLs are those listed in ``config/sources.yaml``.
- Link discovery/parsing for navigation is not performed.
- Redirects are blocked so a page cannot cause a second URL to be fetched.
- Playwright fallback, if needed, navigates to the same single URL only.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

from app.config import load_config, resolve_path

ALLOWED_URL_PREFIX = "https://groww.in/mutual-funds/"


def _validate_allowlist(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    pages = bundle["sources"]["pages"]
    if len(pages) != 5:
        raise ValueError(f"Expected exactly 5 source pages, got {len(pages)}")

    urls = [page["url"] for page in pages]
    if len(set(urls)) != len(urls):
        raise ValueError("Duplicate URLs found in config/sources.yaml")

    for url in urls:
        if not url.startswith(ALLOWED_URL_PREFIX):
            raise ValueError(f"URL is outside the approved corpus: {url}")

    if bundle["config"]["scraping"].get("follow_links") is not False:
        raise ValueError("config.scraping.follow_links must be false")

    return pages


def _headers(config: dict[str, Any]) -> dict[str, str]:
    return {"User-Agent": config["scraping"].get("user_agent", "groww-faq-rag-demo/0.2")}


def _fetch_static(url: str, config: dict[str, Any]) -> tuple[str, str]:
    timeout = float(config["scraping"].get("timeout_s", 30))
    response = requests.get(
        url,
        headers=_headers(config),
        timeout=timeout,
        allow_redirects=False,
    )

    if 300 <= response.status_code < 400:
        raise RuntimeError(f"Redirect blocked for {url}; only the shared URL may be fetched")
    if response.status_code >= 400:
        raise RuntimeError(f"Fetch failed for {url}: HTTP {response.status_code}")

    encoding = getattr(response, "encoding", None) or "utf-8"
    return response.content.decode(encoding, errors="replace"), "requests"


def _fetch_rendered(url: str, config: dict[str, Any]) -> tuple[str, str]:
    """Render the same URL only. Never clicks or follows anchors."""
    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(config["scraping"].get("timeout_s", 30)) * 1000)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(user_agent=_headers(config)["User-Agent"])
        try:
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            html = page.content()
        finally:
            browser.close()
    return html, "playwright"


def _readable_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        tag.decompose()
    return soup.get_text(separator="\n", strip=True)


def _extract_title(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("title")
    return title.get_text(strip=True) if title else None


def _write_snapshot(page: dict[str, Any], html: str, text: str, meta: dict[str, Any]) -> None:
    raw_dir = resolve_path("data/raw")
    raw_dir.mkdir(parents=True, exist_ok=True)

    page_id = page["id"]
    (raw_dir / f"{page_id}.html").write_text(html, encoding="utf-8")
    (raw_dir / f"{page_id}.txt").write_text(text, encoding="utf-8")
    (raw_dir / f"{page_id}.meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def fetch_all(bundle: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Fetch and store all approved pages. No internal links are followed."""
    bundle = bundle or load_config()
    pages = _validate_allowlist(bundle)
    config = bundle["config"]

    snapshots: list[dict[str, Any]] = []
    for page in pages:
        url = page["url"]
        html, render_mode = _fetch_static(url, config)

        if config["scraping"].get("render_js") and len(_readable_text(html)) < 200:
            html, render_mode = _fetch_rendered(url, config)

        text = _readable_text(html)
        if not text:
            raise RuntimeError(f"No readable text extracted from {url}")

        meta = {
            "page_id": page["id"],
            "label": page["label"],
            "source_url": url,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "http_status": 200,
            "sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
            "title": _extract_title(html) or page["label"],
            "render_mode": render_mode,
            "followed_links": 0,
        }
        _write_snapshot(page, html, text, meta)
        snapshots.append(meta)

    return snapshots


def run() -> None:
    snapshots = fetch_all()
    print(f"Scraped {len(snapshots)} approved pages into data/raw/")
    for meta in snapshots:
        print(f"  - {meta['page_id']}: {meta['source_url']} ({meta['render_mode']})")
