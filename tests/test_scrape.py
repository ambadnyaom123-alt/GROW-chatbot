"""Phase 2 tests: only the five shared URLs may be fetched."""

from __future__ import annotations

import pytest

from app import scrape
from app.config import load_config


class FakeResponse:
    def __init__(self, html: str, status_code: int = 200) -> None:
        self.status_code = status_code
        self.encoding = "utf-8"
        self.content = html.encode("utf-8")
        self.text = html


def _fake_html(url: str) -> str:
    body = "Approved public page content. " * 40
    return f"<html><head><title>{url}</title></head><body><h1>{url}</h1><p>{body}</p></body></html>"


def test_fetch_all_requests_only_allowlisted_urls(monkeypatch) -> None:
    bundle = load_config()
    allowed = [page["url"] for page in bundle["sources"]["pages"]]
    seen: list[str] = []

    def fake_get(url: str, **kwargs) -> FakeResponse:
        seen.append(url)
        assert url in allowed
        assert kwargs["allow_redirects"] is False
        return FakeResponse(_fake_html(url))

    monkeypatch.setattr(scrape.requests, "get", fake_get)
    monkeypatch.setattr(scrape, "_write_snapshot", lambda *args, **kwargs: None)

    snapshots = scrape.fetch_all(bundle)

    assert seen == allowed
    assert len(snapshots) == 5
    assert all(snapshot["followed_links"] == 0 for snapshot in snapshots)


def test_redirect_is_blocked(monkeypatch) -> None:
    bundle = load_config()
    url = bundle["sources"]["pages"][0]["url"]
    monkeypatch.setattr(scrape.requests, "get", lambda *args, **kwargs: FakeResponse("", 302))

    with pytest.raises(RuntimeError, match="Redirect blocked"):
        scrape._fetch_static(url, bundle["config"])


def test_non_allowlisted_url_is_rejected() -> None:
    bundle = load_config()
    bundle["sources"]["pages"][0] = {
        "id": "not-allowed",
        "label": "Internal link",
        "url": "https://groww.in/blog/some-article",
    }

    with pytest.raises(ValueError, match="outside the approved corpus"):
        scrape.fetch_all(bundle)
