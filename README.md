# Groww Mutual Fund FAQ Assistant — RAG Demo

Facts-only FAQ assistant for a fixed set of HDFC mutual fund scheme facts, grounded in exactly five official public Groww pages.

> **Facts-only. No investment advice.**

## Current Status

- **Phase 1 — Creating the directory:** complete.
- **Phase 2 — Scraping documents:** complete for the five shared URLs only.
- **Phase 3 — Loading documents:** complete; raw snapshots are validated and staged.
- **Phase 4 — Chunking:** complete; section/table-aware chunks are staged.
- **Phase 5 — Embedding:** complete; MiniLM vectors and metadata are staged.
- **Phase 6 — Vector DB:** complete; Chroma collection is rebuilt from staged vectors.
- **Phase 7 — Retrieval logic:** complete; guarded retrieval and grounded answers are implemented.
- **Step 8 — UI:** complete; chat component, seven-tab Stage Viewer, and visible generation artifacts are implemented.
- Phase 8 evaluation is scaffolded but not implemented yet.

## Phase 1 Structure

```text
app/
  config.py      # config.yaml + .env loader
  cli.py         # phase commands
  scrape.py      # Phase 2 scraper
  load.py        # Phase 3 loader
  chunk.py       # Phase 4 chunker
  embed.py       # Phase 5 embedder
  vector_db.py   # Phase 6 Chroma indexer
  retrieve.py    # Phase 7 Chroma retriever
  generate.py    # Phase 7 answer orchestrator
  guardrails.py  # Phase 7 router and validators
  main.py        # Streamlit entrypoint
  ui/
    chat.py      # welcome, examples, disclaimer, chat input
    stage_viewer.py  # seven Stage Viewer tabs
  core/          # redacting JSONL logs (retrieval, answers, generation)
config/
  config.yaml
  sources.yaml
  reference_links.yaml
data/
  raw/ | chunks/ | embeddings/ | vector/ | logs/
  logs/retrieval.jsonl | answers.jsonl | generation.jsonl
tests/
  test_guardrails.py
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Add GROQ_API_KEY to .env for live LLM answers
```

## Verify implemented phases

```bash
python -m app.cli check_config
python -m app.cli scrape
python -m app.cli load
python -m app.cli chunk
python -m app.cli embed
python -m app.cli index
python -m app.cli ask "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
pytest -q
streamlit run app/main.py
```

`scrape` fetches only the five URLs in `config/sources.yaml`. Redirects and internal-link crawling are blocked.

## UI

`streamlit run app/main.py` opens a Groww-themed, interactive chat built from the reference design system: Plus Jakarta Sans, emerald/mint pills, rounded cards, hairline borders, and micro-shadows. The page includes a verified trust badge, the welcome line, three example chips, follow-up prompts, a help expander, and the persistent `Facts-only. No investment advice.` note. Answers appear as chat messages with a route pill, a **Why this answer?** details panel, session-only thumbs feedback, a clear-chat action, and a redacted transcript download. The **Stage data** expander exposes seven tabs: Scraped Pages, Loaded Documents, Chunks, Embeddings, Vector DB, Retrieval, and Answer. The Stage Viewer shows artifact status, a sample embedding vector, Chroma sample IDs/metadata, retrieval scores, and generation metadata; it never renders secrets or raw PII-bearing queries.

## Deploy to Streamlit Cloud

This app uses Streamlit websockets, so deploy it with Streamlit Cloud rather than Vercel serverless functions.

1. Push this repo to GitHub (branch `main`).
2. Go to https://share.streamlit.io/ and choose **New app**.
3. Set:
   - Repository: `ambadnyaom123-alt/GROW-chatbot`
   - Branch: `main`
   - Main file path: `app/main.py`
   - Python version: `3.11`
4. Open **Advanced settings** and add this secret:

```toml
GROQ_API_KEY = "gsk_your_actual_groq_key"
```

5. Click **Deploy**. Without a valid `GROQ_API_KEY`, routed refusals and the statement example work, but factual questions return `SERVICE_ERROR`.

## Scope

- **Ingested sources:** exactly the five URLs in `config/sources.yaml`.
- **No internal-link crawling.**
- **Reference links:** `config/reference_links.yaml` is used only for refusal/factsheet links and is never ingested.

## Known Limits

- Phase 8 evaluation harness and metrics are not implemented yet.
- `GROQ_API_KEY` is required only for live LLM-generated answer bodies; retrieval and validation work locally.

See `PRD.md`, `architecture.md`, and `implementation.md` for the full plan.
