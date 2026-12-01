# Architecture — Groww Mutual Fund FAQ Assistant

| Field | Value |
| --- | --- |
| Status | Draft v0.1 |
| Date | 2026-11-20 |
| Source of truth | `PRD.md` |
| Scope | Phase-wise RAG prototype with visible stage artifacts |
| Implementation style | Local-first Python application with a tiny Streamlit UI |

---

## 1. Architecture Summary

The system is a **small, offline-indexed RAG application** with two flows:

1. **Offline index build:** fetch exactly five approved public pages → clean and chunk → embed → store in ChromaDB.
2. **Online query flow:** accept a question → run PII/intent routing → retrieve top-k chunks → build grounded context → call an LLM provider → validate format and citation → return a facts-only answer or a refusal.

Every stage writes inspectable artifacts under `data/`, and the UI exposes them through a **Stage Viewer** so the demo visibly proves where each answer came from.

Key constraints carried from the PRD:

- Exactly five ingested URLs; **no internal-link crawling**.
- One valid source link in every response.
- Answer body ≤3 sentences plus `Last updated from sources: <date>`.
- Refuse advice, returns/performance comparisons, and PII.
- Same embedding model and vector DB for ingestion and retrieval.
- Groq is the default provider; Gemini/OpenAI/Anthropic/Mistral are adapter-ready.

---

## 2. Technology Choices

| Layer | Choice | Reason |
| --- | --- | --- |
| Language | Python 3.11+ | Best support for sentence-transformers, ChromaDB, and LLM SDKs. |
| UI | Streamlit | Fastest way to ship the welcome line, 3 examples, disclaimer, chat, and stage viewer. |
| CLI | Typer or Click | Phase-wise commands for ingest/chunk/embed/index/eval. |
| Config | `config.yaml` + `python-dotenv` | Single source of truth for pipeline settings; secrets stay in `.env`. |
| Fetching | `requests` + Playwright fallback | Handles static and JS-rendered public pages without following links. |
| HTML parsing | BeautifulSoup / lxml | Extract headings, tables, and readable text. |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` | Specified by the brief; small, fast, local. |
| Vector DB | ChromaDB (persistent local collection) | Specified by the brief; easy to inspect for the demo. |
| LLM | Groq via `groq` SDK | Default per brief; `qwen/qwen3.8-27b` configured via `.env`. |
| Other providers | Thin adapter interface | Gemini / OpenAI / Anthropic / Mistral can be enabled without changing core logic. |
| Validation | Pydantic models | Typed configs and stage artifacts with clear failure messages. |
| Tests | pytest | Unit tests for rules plus integration/eval harness. |

**Decision:** no FastAPI is added in v0.1. Streamlit calls the Python service layer directly. An HTTP API can be added later without changing the service contracts.

---

## 3. Component Diagram

```mermaid
flowchart TB
  CFG[config/config.yaml<br/>sources.yaml<br/>reference_links.yaml<br/>.env]

  subgraph OFFLINE[Offline Index Build]
    S[config/sources.yaml] --> L[Loader]
    L --> RAW[(data/raw/pages<br/>html + txt + meta.json)]
    RAW --> C[Chunker<br/>section_table_v1]
    C --> CH[(data/processed<br/>sections.json + chunks.jsonl)]
    CH --> E[Embedding Service<br/>all-MiniLM-L6-v2]
    E --> EMB[(data/embeddings<br/>embeddings.npy + meta)]
    EMB --> IDX[Chroma Indexer]
    IDX --> DB[(data/vector/chroma<br/>collection: groww_mf_faq)]
  end

  subgraph ONLINE[Online Query Flow]
    UI[Streamlit UI] --> O[Query Orchestrator]
    O --> G[Router + PII Guard]
    G -->|answer| QE[Query Embedder]
    QE --> DB
    DB --> CB[Context Builder]
    CB --> GEN[LLM Adapter<br/>Groq default]
    GEN --> V[Response Validator]
    V --> UI
    G -->|refuse| RB[Refusal Builder]
    RB --> V
  end

  DB --> SV[Stage Viewer]
  RAW --> SV
  CH --> SV
  EMB --> SV
  LOG[(data/logs/*.jsonl)] --> SV
  CFG --> OFFLINE
  CFG --> ONLINE
```

---

## 4. Repository Layout

```text
groww-faq-rag/
├─ app/
│  ├─ main.py                      # Streamlit entrypoint
│  ├─ cli.py                       # Phase commands
│  ├─ core/
│  │  ├─ config.py                 # load + validate config.yaml
│  │  ├─ paths.py                  # artifact path helpers
│  │  ├─ logging.py                # redacting JSONL logger
│  │  ├─ errors.py                 # domain exceptions
│  │  └─ models.py                 # Pydantic schemas
│  ├─ ingestion/
│  │  ├─ loader.py                 # fetch only allowlisted URLs
│  │  ├─ extractor.py              # HTML -> sections/tables/text
│  │  └─ snapshot.py               # raw artifact writer
│  ├─ chunking/
│  │  ├─ cleaner.py                # nav/footer/ad removal
│  │  ├─ sectionizer.py            # heading-based splits
│  │  ├─ table_chunker.py          # row-safe table splits
│  │  └─ builder.py                # chunks.jsonl writer
│  ├─ embeddings/
│  │  ├─ encoder.py                # MiniLM wrapper
│  │  └─ store.py                  # embeddings.npy + metadata
│  ├─ vectorstore/
│  │  ├─ chroma_store.py           # upsert/search/rebuild
│  │  └─ consistency.py            # model/DB mismatch checks
│  ├─ retrieval/
│  │  ├─ router.py                 # PII + intent classification
│  │  ├─ retriever.py              # embed query + top-k search
│  │  └─ context.py                # dedupe/filter/budget context
│  ├─ generation/
│  │  ├─ prompts.py                 # versioned prompt builder
│  │  ├─ orchestrator.py           # answer/refuse orchestration
│  │  ├─ refusal.py                # deterministic refusal text
│  │  ├─ providers/
│  │  │  ├─ base.py                # LLMProvider protocol
│  │  │  ├─ groq.py
│  │  │  ├─ gemini.py
│  │  │  ├─ openai.py
│  │  │  ├─ anthropic.py
│  │  │  └─ mistral.py
│  │  └─ validators.py             # citation + brevity checks
│  ├─ ui/
│  │  ├─ chat.py                   # welcome, examples, disclaimer
│  │  └─ stage_viewer.py           # six artifact tabs
│  └─ eval/
│     ├─ golden.py                  # load golden queries
│     └─ runner.py                  # pass/fail report
├─ config/
│  ├─ config.yaml
│  ├─ sources.yaml
│  └─ reference_links.yaml
├─ prompts/
│  └─ answer_v1.txt
├─ data/
│  ├─ raw/pages/
│  ├─ processed/
│  ├─ embeddings/
│  ├─ vector/chroma/
│  ├─ logs/
│  └─ eval/
├─ tests/
│  ├─ test_router.py
│  ├─ test_chunking.py
│  ├─ test_validators.py
│  └─ test_ingestion_allowlist.py
├─ .env.example
├─ .gitignore
├─ PRD.md
├─ architecture.md
├─ README.md
└─ requirements.txt
```

---

## 5. Offline Index Build

### 5.1 Sequence

```mermaid
sequenceDiagram
  participant CLI as python -m app.cli
  participant Cfg as Config
  participant L as Loader
  participant X as Extractor
  participant Ch as Chunker
  participant E as Encoder
  participant DB as ChromaStore

  CLI->>Cfg: load config.yaml + .env
  Cfg-->>CLI: validated AppConfig
  CLI->>L: fetch_all(allowlist=5 URLs, follow_links=false)
  L->>X: rendered HTML/text
  X-->>L: sections + tables
  L-->>CLI: PageSnapshot[]
  CLI->>Ch: chunk(snapshots, section_table_v1)
  Ch-->>CLI: Chunk[]
  CLI->>E: embed(chunk.texts)
  E-->>CLI: vectors + model metadata
  CLI->>DB: rebuild(collection, chunks, vectors)
  DB-->>CLI: indexed count
```

### 5.2 Loader Rules

- Read URLs only from `config/sources.yaml`.
- Assert `follow_links: false` before any network call; fail if changed without an explicit override.
- Render JS when `render_js: true`; Playwright is used only to render the requested URL.
- Save `html`, `txt`, and `meta.json` per page.
- Compute `sha256` of the raw HTML for provenance.
- Record `fetched_at`, `http_status`, `title`, and `render_mode`.
- Never persist cookies, session tokens, or response headers containing credentials.

### 5.3 Chunker Rules

Implemented as `section_table_v1` from the PRD:

1. `cleaner.py` removes nav, footer, scripts, ads, and cookie banners.
2. `sectionizer.py` splits on headings and keeps `heading_path`.
3. `table_chunker.py` preserves tables; oversized tables split by row with header repeated.
4. Target 800–1,200 chars; overlap 150 chars within the same section only.
5. Prefix text with `Scheme name — Section path`.
6. If no headings are found, fall back to one `Full Page` chunk and set `fallback: true`.

### 5.4 Indexer Rules

- Rebuild the collection from scratch during `index` to avoid stale vectors.
- Store chunk text, `source_url`, `section_path`, `scheme_id`, `doc_version`, and `chunk_id` as Chroma metadata.
- Write `embedding_meta.json` with `model_name`, `dimensions`, `chunk_ids`, and `created_at`.
- Verify `len(vectors) == len(chunks)` before upsert.

---

## 6. Online Query Flow

### 6.1 Sequence

```mermaid
sequenceDiagram
  participant U as User
  participant UI as Streamlit UI
  participant O as Orchestrator
  participant R as Router
  participant QE as Query Embedder
  participant DB as ChromaDB
  participant CB as Context Builder
  participant P as LLM Provider
  participant V as Validator

  U->>UI: question
  UI->>O: handle(question)
  O->>R: classify(question)
  alt PII detected
    R-->>O: REFUSE_PII
    O->>V: validate(refusal, one official link)
  else advice/returns detected
    R-->>O: REFUSE_ADVICE / REFUSE_RETURNS
    O->>V: validate(refusal, one official link)
  else factual
    R-->>O: ANSWER
    O->>QE: embed_query(question)
    QE->>DB: search(top_k=4)
    DB-->>CB: ScoredChunk[]
    CB-->>O: grounded context
    O->>P: complete(prompt_v1)
    P-->>V: draft answer
    V-->>O: validated or retry-needed
  end
  O-->>UI: response + citation + last-updated date
  O-->>UI: retrieval/generation artifacts
```

### 6.2 Orchestrator States

| State | Meaning | Output |
| --- | --- | --- |
| `ANSWER` | Factual question with sufficient retrieved evidence. | Grounded answer + one source link. |
| `REFUSE_ADVICE` | Buy/sell/recommendation/portfolio question. | Polite facts-only refusal + one educational link. |
| `REFUSE_RETURNS` | Returns/CAGR/ranking/performance question. | Polite refusal + official factsheet/education link. |
| `REFUSE_PII` | Personal/account data detected. | PII refusal + one official education link. |
| `REFUSE_NO_EVIDENCE` | Retrieval has no usable evidence. | “Not available in the listed sources” + one official link. |
| `SERVICE_ERROR` | Provider/LLM unavailable after retry. | One-link service message; no guessed answer. |

`REFUSE_NO_EVIDENCE` and `SERVICE_ERROR` are implementation extensions of the PRD refusal rule; they preserve the facts-only and one-link guarantees.

---

## 7. Component Responsibilities and Interfaces

### 7.1 Config

```python
def load_config(path: str = "config/config.yaml") -> AppConfig: ...
```

`AppConfig` validates:

- `ingestion.follow_links is False`
- `chunking.strategy == "section_table_v1"` for v0.1
- `embedding.model_name` is non-empty
- `vector_db.backend == "chroma"`
- `llm.provider` exists in `providers`
- required API key env var is present for the selected provider

### 7.2 Loader

```python
class PageLoader:
    def fetch_all(self) -> list[PageSnapshot]: ...
```

### 7.3 Chunker

```python
class SectionTableChunker:
    def chunk(self, snapshot: PageSnapshot) -> list[Chunk]: ...
```

### 7.4 Embedding Service

```python
class EmbeddingService:
    def embed(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...
    def fingerprint(self) -> str: ...
```

The query embedder must call the **same** service/class as ingestion. `consistency.py` asserts that `embedding_meta.json.model_name` matches `config.embedding.model_name` at query startup.

### 7.5 Vector Store

```python
class ChromaStore:
    def rebuild(self, chunks: list[Chunk], vectors: np.ndarray) -> int: ...
    def search(
        self,
        vector: np.ndarray,
        top_k: int,
        scheme_filter: str | None = None,
    ) -> list[ScoredChunk]: ...
```

### 7.6 Router

```python
class QueryRouter:
    def classify(self, query: str) -> RouteDecision: ...
```

Routing is deterministic before any LLM call. Rule order:

1. PII patterns.
2. Returns/performance patterns.
3. Advice/opinion patterns.
4. Otherwise `ANSWER`.

### 7.7 Context Builder

```python
class ContextBuilder:
    def build(self, results: list[ScoredChunk], max_chars: int = 3500) -> Context: ...
```

Rules:

- Drop results below `retrieval.min_score`.
- Apply `scheme_filter` when the query names a scheme and `require_same_scheme: true`.
- Deduplicate by `chunk_id`.
- Prefer distinct source pages before adding a second chunk from the same page.
- Attach `chunk_id`, `source_url`, and `section_path` to every context item.

### 7.8 LLM Provider

```python
class LLMProvider(Protocol):
    def complete(self, prompt: PromptBundle) -> str: ...
```

`GroqProvider` is the default. Other providers implement the same interface and are selected via `llm.provider` / `LLM_PROVIDER`.

### 7.9 Response Validator

```python
class ResponseValidator:
    def validate(
        self,
        draft: str,
        allowed_urls: set[str],
        max_sentences: int,
    ) -> ValidationResult: ...
```

Checks:

- Exactly one HTTP(S) link.
- Link is in `allowed_urls`.
- Answer body has ≤3 sentences.
- No raw PII patterns.
- Required metadata line present for answers.

On failure: one corrective retry with a stricter prompt. If still invalid, return a deterministic one-link fallback message.

---

## 8. Data Contracts

### 8.1 Page Metadata

```json
{
  "page_id": "hdfc-large-cap",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "fetched_at": "2026-11-20T10:15:00Z",
  "http_status": 200,
  "sha256": "<hash>",
  "title": "HDFC Large Cap Fund Direct Growth",
  "render_mode": "playwright"
}
```

### 8.2 Chunk

```json
{
  "chunk_id": "hdfc-large-cap::fees::expense_ratio::000",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "scheme_id": "hdfc-large-cap",
  "section_path": "Fund Details > Fees & Expenses",
  "text": "HDFC Large Cap Fund Direct Growth — Fund Details > Fees & Expenses ...",
  "char_count": 812,
  "strategy": "section_table_v1",
  "doc_version": "2026-11-20",
  "fallback": false
}
```

### 8.3 Retrieval Record

```json
{
  "query_hash": "<sha256-of-normalized-query>",
  "route": "ANSWER",
  "scheme_filter": "hdfc-large-cap",
  "top_k": 4,
  "results": [
    {"chunk_id": "hdfc-large-cap::fees::expense_ratio::000", "score": 0.81}
  ],
  "selected_context": ["hdfc-large-cap::fees::expense_ratio::000"],
  "created_at": "2026-11-20T10:20:00Z"
}
```

### 8.4 Generation Record

```json
{
  "provider": "groq",
  "model": "qwen/qwen3.8-27b",
  "prompt_version": "v1",
  "answer": "...",
  "citation_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "sentence_count": 2,
  "latency_ms": 1240,
  "created_at": "2026-11-20T10:20:01Z"
}
```

Raw user queries are never stored. `query_hash` is computed only after PII checks pass; PII refusals log `route` and `created_at` only.

---

## 9. Prompt and Refusal Design

### 9.1 Prompt Bundle

`prompts/answer_v1.txt` is rendered with:

```text
SYSTEM:
You answer only factual mutual fund questions. Use ONLY the supplied CONTEXT.
Do not give advice, opinions, predictions, return calculations, or comparisons.
Answer in at most 3 sentences. Include exactly one source link from CONTEXT.
If CONTEXT does not contain the fact, say it is not available in the listed sources.

CONTEXT:
[{chunk_id}] source={source_url} section={section_path}
{text}

USER QUESTION:
{query}

OUTPUT FORMAT:
<answer body>
Last updated from sources: {doc_version}
Source: <one URL from CONTEXT>
```

### 9.2 Refusal Templates

Refusals are generated by `refusal.py`, not by the LLM, to maximize safety:

- Advice: “I can only share factual information from the listed public pages, so I can’t advise on buy/sell decisions. You can learn more here: `<educational URL>`.”
- Returns: “I don’t compute or compare returns. Please refer to the official factsheet here: `<factsheet URL>`.”
- PII: “I can’t accept personal or account details… Learn more here: `<official education URL>`.”

Each template includes the `Last updated from sources` line from the latest `doc_version`.

---

## 10. Stage Viewer Design

| UI Tab | Reads | Displays |
| --- | --- | --- |
| Chat | `generation.jsonl` | Current answer, citation, disclaimer. |
| Loaded Pages | `data/raw/pages/*/meta.json`, `*.txt` | URL, fetched date, status, hash, text preview. |
| Chunks | `data/processed/chunks.jsonl` | Chunk ID, section path, char count, text preview. |
| Embeddings | `embedding_meta.json`, `embeddings.npy` | Model name, dimensions, vector count, sample vector. |
| Vector DB | Chroma collection | Collection name, distance, sample IDs/metadata. |
| Retrieval | `data/logs/retrieval.jsonl` | Last route, top-k scores, selected context. |
| Answer | `data/logs/generation.jsonl` | Provider, model, prompt version, answer, citation, latency. |

The Stage Viewer never renders secrets or raw PII-bearing queries.

---

## 11. Configuration and Secrets

### 11.1 Config Boundaries

| Config file | Purpose |
| --- | --- |
| `config/config.yaml` | Pipeline parameters, models, paths, top-k, display labels. |
| `config/sources.yaml` | The five allowed ingestion URLs with IDs and labels. |
| `config/reference_links.yaml` | Curated official links for refusals/factsheets; never ingested. |
| `.env` | API keys and provider/model overrides only. |

### 11.2 Startup Validation

```text
✗ ingestion.follow_links = true        → fail immediately
✗ source count != 5                    → fail immediately
✗ embedding mismatch (ingest/query)    → fail immediately
✗ unknown provider                     → fail immediately
✗ missing API key for selected provider→ fail with setup hint
✗ citation URL outside allowlist       → reject response
```

`.env` is gitignored; `.env.example` is committed. Logs use a redaction filter that masks any value matching known key names and PII patterns.

---

## 12. Error Handling and Fallbacks

| Failure | Behavior |
| --- | --- |
| Page fetch blocked or non-200 | Stop phase 1; write `error.json`; do not produce a partial index. |
| No headings detected | Whole-page fallback chunk with `fallback: true`; log warning. |
| Embedding model download fails | Fail fast with a clear setup command. |
| Vector count mismatch | Abort index rebuild; keep previous collection intact. |
| Config model/DB mismatch | Fail at query startup. |
| Provider 401/invalid key | Clear config error; key never logged. |
| Provider timeout | Retry once, then return one-link `SERVICE_ERROR`. |
| Citation validator fails | Corrective retry once, then deterministic one-link fallback. |
| PII detected | Refuse; do not store raw query. |

---

## 13. Security and Privacy Controls

- **Allowlist enforcement twice:** at loader (what is fetched) and validator (what can be cited).
- **No crawling:** `follow_links: false`; test asserts only five network fetches during ingest.
- **PII filter before logging:** PII patterns are checked before query hashing or prompt construction.
- **No PII persistence:** raw queries with suspected PII are dropped.
- **Secret hygiene:** keys loaded from `.env`, redacted in logs, never sent to the UI.
- **Source integrity:** `sha256` + `fetched_at` on every raw page.
- **Official domains only:** reference links restricted to allowlisted domains in `reference_links.yaml`.
- **No screenshots/back-end data:** not part of ingestion or evidence.

---

## 14. Evaluation and Testing

### 14.1 Commands

```bash
python -m app.cli ingest
python -m app.cli chunk
python -m app.cli embed
python -m app.cli index
python -m app.cli eval
streamlit run app/main.py
```

### 14.2 Test Layers

| Layer | Tests |
| --- | --- |
| Unit | PII regexes, advice/returns routing, sentence counting, citation counting, table splitting. |
| Ingestion | Exactly five URLs fetched; no link following; metadata fields present. |
| Retrieval | Top-k scores logged; scheme filtering; embedding/DB consistency. |
| Generation | One-link validation; ≤3 sentences; refusal templates; no PII in outputs. |
| Eval harness | Golden queries from `data/eval/golden_queries.json`; PRD §14 thresholds. |

### 14.3 Eval Output

The runner prints:

```text
factual_accuracy: 9/10 PASS
citation_valid: 10/10 PASS
refusal_safety: 6/6 PASS
format_compliance: 10/10 PASS
pii_persistence: 0 violations PASS
```

---

## 15. Deployment / Operations

### 15.1 Local Demo

- Run phase commands once to build `data/`.
- Start Streamlit: `streamlit run app/main.py`.
- Demo the chat first, then open Stage Viewer tabs.

### 15.2 Hosted Prototype

- Streamlit Cloud can host the UI.
- Put secrets in Streamlit Cloud Secrets, not in the repo.
- Because local Chroma persistence may be ephemeral on hosted tiers, either:
  - bundle the generated `data/` directory with the deployment, or
  - run the index build during startup and cache it.
- If hosting is unavailable, record a ≤3-minute demo video locally per the PRD.

### 15.3 Performance Targets

| Operation | Target |
| --- | --- |
| First embedding model load | <10s after install |
| Query embed + Chroma search | <1s |
| LLM response | <5s typical, with one retry on timeout |
| Full index rebuild | <2 minutes for five pages |

---

## 16. Phase-to-Implementation Mapping

| PRD Phase | Architecture Modules | Exit Artifact |
| --- | --- | --- |
| 0 — Skeleton & config | `core/config.py`, `core/paths.py`, `core/logging.py`, `cli.py` | Validated `config.yaml`, `.env.example` |
| 1 — Data Loading | `ingestion/*` | `data/raw/pages/*` |
| 2 — Data Chunking | `chunking/*` | `sections.json`, `chunks.jsonl` |
| 3 — Data Embedding | `embeddings/*` | `embeddings.npy`, `embedding_meta.json` |
| 4 — Vector DB | `vectorstore/*` | Chroma collection |
| 5 — Data Retrieval | `retrieval/router.py`, `retriever.py`, `context.py` | `retrieval.jsonl` |
| 6 — LLM & Guardrails | `generation/*`, `providers/*` | `generation.jsonl`, validator tests |
| 7 — UI + Stage Viewer | `app/main.py`, `ui/*` | Working Streamlit prototype |
| 8 — Eval & Docs | `eval/*`, `tests/*`, docs | Eval report + deliverables |

---

## 17. Architecture Decision Records

| ADR | Decision | Rationale |
| --- | --- | --- |
| ADR-001 | Use Streamlit instead of a custom React app. | Fastest path to the required tiny UI and stage viewer. |
| ADR-002 | Use `section_table_v1` chunking. | Facts are section-scoped and table-heavy; preserves citation context. |
| ADR-003 | Run deterministic PII/intent routing before the LLM. | Safety must not depend on model mood or provider behavior. |
| ADR-004 | Persist ChromaDB locally. | Required by the brief and easy to inspect during the demo. |
| ADR-005 | Single config for embedding model and vector DB. | Prevents ingestion/retrieval drift; fail fast on mismatch. |
| ADR-006 | Provider adapter interface. | Groq default, but Gemini/OpenAI/Anthropic/Mistral can be added cleanly. |
| ADR-007 | Deterministic fallbacks for failed validation. | Guarantees one link and facts-only behavior even if the LLM misformats. |

---

## 18. PRD Traceability

| PRD Requirement | Architecture Coverage |
| --- | --- |
| FR-01 Config | §10, §11; `core/config.py` |
| FR-02 Loading exactly five pages | §5.1–5.2; `ingestion/*` |
| FR-03 Chunking | §5.3; `chunking/*` |
| FR-04 Embedding | §5.4, §7.4; `embeddings/*` |
| FR-05 ChromaDB | §5.4, §7.5; `vectorstore/*` |
| FR-06 Same model/DB for retrieval | §7.4, §11.2; `vectorstore/consistency.py` |
| FR-07 Answer vs. refuse | §6.2, §7.6; `retrieval/router.py` |
| FR-08 Grounded answer + citation | §9, §7.9; `generation/*` |
| FR-09 Stage viewer | §10; `ui/stage_viewer.py` |
| FR-10 Deliverables | §15, §16; docs + CLI |
| FR-11 Multi-provider | §7.8, ADR-006; `providers/*` |
| FR-12 Eval harness | §14; `eval/*` |
| PII / no advice / no returns | §6.2, §9.2, §13 |
| Stage artifacts | §4, §8, §10 |
| Acceptance criteria | §14 |
