"""Phase commands.

Phases 1–7 are implemented. The Phase 8 evaluation command is registered but
still reports that it is not implemented yet.
"""

from __future__ import annotations

import typer

from app.chunk import run as run_chunk
from app.config import load_config
from app.embed import run as run_embed
from app.generate import handle_question
from app.load import run as run_load
from app.scrape import run as run_scrape
from app.vector_db import run as run_index

app = typer.Typer(help="Groww Mutual Fund FAQ Assistant — RAG demo")


def _not_ready(command: str, phase: str) -> None:
    typer.echo(f"`{command}` is not implemented yet ({phase}).")


@app.command("check_config")
def check_config() -> None:
    """Validate config.yaml and sources.yaml."""
    bundle = load_config()
    llm = bundle["config"].get("llm", {})
    typer.echo("Phase 1 config OK")
    typer.echo(f"  source pages   : {len(bundle['sources']['pages'])}")
    typer.echo(f"  follow_links   : {bundle['config']['scraping']['follow_links']}")
    typer.echo(f"  chunk strategy : {bundle['config']['chunking']['strategy']}")
    typer.echo(f"  embedding      : {bundle['config']['embedding']['model']}")
    typer.echo(f"  vector DB      : {bundle['config']['vector_db']['backend']}")
    typer.echo(f"  LLM            : {llm.get('provider')} / {llm.get('model')}")


@app.command()
def scrape() -> None:
    """Fetch only the five approved URLs and save raw snapshots."""
    run_scrape()


@app.command()
def load() -> None:
    """Validate raw snapshots and write loaded_documents.json."""
    run_load()


@app.command()
def chunk() -> None:
    """Build section/table-aware chunks from loaded documents."""
    run_chunk()


@app.command()
def embed() -> None:
    """Embed chunks with the configured sentence-transformer model."""
    run_embed()


@app.command()
def index() -> None:
    """Rebuild the Chroma collection from staged chunks and embeddings."""
    run_index()


@app.command()
def ask(question: str) -> None:
    """Ask one factual question and print the grounded answer."""
    result = handle_question(question)
    typer.echo(result["answer"])


@app.command("eval")
def evaluate() -> None:
    _not_ready("eval", "Phase 8")


if __name__ == "__main__":
    app()
