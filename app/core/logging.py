"""JSONL helpers for visible retrieval, answer, and generation logs.

PII-bearing queries are redacted or replaced before they reach these files.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import ROOT_DIR, resolve_path

RETRIEVAL_LOG_NAME = "retrieval.jsonl"
ANSWER_LOG_NAME = "answers.jsonl"
GENERATION_LOG_NAME = "generation.jsonl"


def logs_dir(root: Path | str | None = None) -> Path:
    if root is None:
        return resolve_path("data/logs")
    return Path(root) / "data" / "logs"


def query_log_path(root: Path | str | None = None) -> Path:
    return logs_dir(root) / RETRIEVAL_LOG_NAME


def answer_log_path(root: Path | str | None = None) -> Path:
    return logs_dir(root) / ANSWER_LOG_NAME


def generation_log_path(root: Path | str | None = None) -> Path:
    return logs_dir(root) / GENERATION_LOG_NAME


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return records[-limit:] if limit else records


def default_query_log_path() -> Path:
    return query_log_path(ROOT_DIR)


def default_answer_log_path() -> Path:
    return answer_log_path(ROOT_DIR)


def default_generation_log_path() -> Path:
    return generation_log_path(ROOT_DIR)
