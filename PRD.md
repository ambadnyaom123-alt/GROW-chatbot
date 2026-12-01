# PRD — Groww Mutual Fund FAQ Assistant (RAG Demo)

| Field | Value |
| --- | --- |
| Status | Draft v0.1 |
| Date | 2026-11-20 |
| Source input | `Problem statement.txt` |
| Product type | Small, phase-wise RAG prototype |
| Owner | TBD |

---

## 1. Summary

Build a facts-only FAQ assistant that answers questions about a fixed set of HDFC mutual fund schemes using **only five official public Groww pages**. Every answer must include **exactly one source link**, be **≤3 sentences**, and display **“Last updated from sources: <date>”**. The assistant must politely refuse advice, opinion, performance-comparison, and personal-data questions.

Because this is a RAG demo, every pipeline stage — loading, chunking, embedding, vector storage, retrieval, and generation — must be **stored explicitly and viewable** in the UI or in inspectable artifacts.

---

## 2. Problem & Opportunity

Retail users and support/content teams repeatedly look up the same static mutual fund facts: expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, and statement-download steps. Manual lookup is slow, and a generic LLM can hallucinate facts or drift into investment advice.

**Opportunity:** a small, transparent, citation-first RAG assistant that demonstrates grounded answering with a tightly controlled corpus and clear safety boundaries.

---

## 3. Goals and Non-Goals

### Goals

| ID | Goal |
| --- | --- |
| G1 | Answer in-scope factual questions from the five approved public pages only. |
| G2 | Include exactly one valid source link in every answer and refusal. |
| G3 | Refuse advice/opinion/returns/PII questions with a polite, facts-only message and one relevant educational link. |
| G4 | Persist and display data from each RAG stage for demo transparency. |
| G5 | Keep the system phase-wise, configuration-driven, and easy to run locally. |
| G6 | Ship the required deliverables: prototype/video, source list, README, sample Q&A, and disclaimer snippet. |

### Non-Goals

- No investment advice, buy/sell recommendations, or portfolio construction.
- No return computation, CAGR, ranking, comparison, or performance claims.
- No live market data, NAV history, or internal Groww app/back-end data.
- No scraping of links found inside the five approved pages.
- No third-party blogs or unofficial sources as citations.
- No acceptance, storage, or logging of PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.

---

## 4. Target Users

| User | Need |
| --- | --- |
| Retail users comparing schemes | Quick, sourced answers to static scheme facts. |
| Support/content teams | Consistent answers to repetitive MF questions with a link to attach. |
| Demo reviewer / evaluator | Visible evidence that retrieval is grounded in the approved corpus. |

---

## 5. Scope

### 5.1 In-Scope Facts

- AMC overview for HDFC Mutual Fund.
- Scheme name, plan, and category.
- Expense ratio.
- Exit load.
- Minimum SIP.
- ELSS lock-in period.
- Riskometer.
- Benchmark.
- How to download capital-gains statements.

### 5.2 Out-of-Scope Facts

- “Best fund”, “should I buy/sell”, “what should my portfolio be?”.
- Expected/ historic returns, CAGR, rankings, or fund comparisons.
- Tax planning beyond the stated ELSS lock-in fact.
- Account-specific or user-specific information.

### 5.3 Ingestion Corpus — Exactly Five Pages

| # | Label | URL | Role |
| --- | --- | --- | --- |
| 1 | AMC overview — HDFC Mutual Fund | `https://groww.in/mutual-funds/amc/hdfc-mutual-funds` | AMC-level facts |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth` | Scheme facts |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth` | Scheme facts |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth` | Scheme facts + lock-in |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth` | Scheme facts |

**Hard rule:** fetch and ingest **only these five URLs**. Do **not** follow internal links discovered on these pages.

### 5.4 Source-List Deliverable Note

The brief asks for a source list of **15–25 URLs**, while ingestion is restricted to **5 pages**. Proposed resolution:

- `SOURCES.md` Section A: the **5 ingested URLs** above.
- `SOURCES.md` Section B: **10–20 manually curated official public reference URLs** (SEBI / AMFI / AMC / Groww help / official factsheets) used only for educational/refusal links and factsheet pointers. These are **never ingested** and never affect retrieval.

See Open Question **OQ-1**.

---

## 6. User Experience

### 6.1 Welcome Screen

> Hi — I answer facts about HDFC mutual fund schemes from official public pages.

Three example questions:

1. “What is the expense ratio of HDFC Large Cap Fund Direct Growth?”
2. “What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?”
3. “How do I download a capital-gains statement?”

Persistent note:

> **Facts-only. No investment advice.**

### 6.2 Answer Format

```text
<answer body, maximum 3 sentences>

Last updated from sources: YYYY-MM-DD
Source: <one URL>
```

Rules:

- The answer body is ≤3 sentences; the timestamp/source line is separate metadata.
- Exactly **one hyperlink** is shown per response.
- The URL must come from retrieved chunk metadata or the curated educational-link allowlist.
- If multiple chunks are used, cite the single most specific source page; do not add extra links.

### 6.3 Refusal Format

```text
I can only share factual information from the listed public pages, so I can’t advise on <topic>. You can learn more here: <one educational URL>.

Last updated from sources: YYYY-MM-DD
```

Refusal triggers: buy/sell advice, recommendations, “best”, predictions, returns/performance comparisons, portfolio questions, and detected PII.

### 6.4 PII Refusal

```text
I can’t accept personal or account details such as PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. Please ask a scheme-level factual question instead. Learn more here: <one official educational URL>.

Last updated from sources: YYYY-MM-DD
```

The raw message containing suspected PII must **not** be persisted.

---

## 7. Functional Requirements

| ID | Priority | Requirement | Acceptance Signal |
| --- | --- | --- | --- |
| FR-01 | P0 | Single config file for ingestion URLs, chunking, embedding model, vector DB, collection, top-k, LLM provider/model, and paths. API keys read from `.env`. | Changing a config value requires no code edit; startup validates config. |
| FR-02 | P0 | Load exactly the five approved pages, render JS where needed, and save raw HTML/text + fetch metadata. | 5/5 pages stored with URL, timestamp, SHA-256, and status; zero followed links. |
| FR-03 | P0 | Chunk pages using a recorded, section/table-aware strategy. | `chunks.jsonl` exists with source URL, section path, strategy version, and text. |
| FR-04 | P0 | Embed chunks with `sentence-transformers/all-MiniLM-L6-v2`. | Vector count equals chunk count; model name/fingerprint stored. |
| FR-05 | P0 | Persist vectors in ChromaDB with chunk text and metadata. | Collection survives restart and returns correct metadata on query. |
| FR-06 | P0 | Retrieve top-k chunks using the **same** embedding model and vector DB as ingestion. | Startup assertion prevents model/DB mismatch; retrieval log records scores and chunk IDs. |
| FR-07 | P0 | Decide answer vs. refusal before generation. | Advice/PII/returns queries are refused; factual queries proceed. |
| FR-08 | P0 | Generate grounded answers with one citation, ≤3 sentences, and “Last updated from sources”. | All acceptance tests in §14 pass. |
| FR-09 | P0 | Expose a stage viewer showing each pipeline stage’s stored data. | UI has tabs/sections for Loaded Pages, Chunks, Embeddings, Vector DB, Retrieval, Answer. |
| FR-10 | P0 | Ship README, source list, sample Q&A, disclaimer snippet, and prototype/video. | All deliverables in §13 are present. |
| FR-11 | P1 | Support Groq as default provider and pluggable adapters for Gemini, OpenAI, Anthropic, and Mistral. | Provider selected via config/.env; keys never logged. |
| FR-12 | P1 | Provide a small eval harness with golden factual and refusal queries. | `npm`/`python` command runs the eval suite and prints a pass/fail summary. |

---

## 8. Data & Stage Artifacts

### 8.1 Pipeline

```text
config/sources.yaml
        │
        ▼
[1] Data Loading ──► data/raw/pages/<id>.html | .txt | meta.json
        │
        ▼
[2] Data Chunking ─► data/processed/sections.json, chunks.jsonl
        │
        ▼
[3] Embedding ─────► data/embeddings/embeddings.npy, embedding_meta.json
        │
        ▼
[4] Vector DB ─────► data/vector/chroma/ (Chroma collection)
        │
        ▼
[5] Retrieval ─────► data/logs/retrieval.jsonl
        │
        ▼
[6] Generation ────► data/logs/generation.jsonl ──► UI answer + citation
```

### 8.2 Artifact Details

| Stage | Artifact | Key Fields |
| --- | --- | --- |
| Loading | `data/raw/pages/<id>.html`, `.txt`, `meta.json` | `url`, `fetched_at`, `http_status`, `sha256`, `title`, `render_mode` |
| Chunking | `data/processed/sections.json` | `source_url`, `heading_path`, `order`, `char_count` |
| Chunking | `data/processed/chunks.jsonl` | `chunk_id`, `source_url`, `section_path`, `text`, `char_count`, `strategy`, `doc_version` |
| Embedding | `data/embeddings/embeddings.npy`, `embedding_meta.json` | `model_name`, `dimensions`, `chunk_ids`, `created_at` |
| Vector DB | `data/vector/chroma/` | `collection`, `distance`, `ids`, `documents`, `metadatas`, `embeddings` |
| Retrieval | `data/logs/retrieval.jsonl` | `query_hash`, `route`, `top_k`, `results[{chunk_id, score}]`, `selected_context` |
| Generation | `data/logs/generation.jsonl` | `provider`, `model`, `prompt_version`, `answer`, `citation_url`, `sentence_count`, `latency_ms` |
| References | `config/reference_links.yaml` | `topic`, `url`, `official_domain`, `used_for` |
| Eval | `data/eval/golden_queries.json` | `query`, `expected_route`, `expected_source`, `must_include`, `must_not_include` |

Example chunk record:

```json
{
  "chunk_id": "hdfc-large-cap::fees::expense_ratio::000",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "section_path": "Fund Details > Fees & Expenses",
  "text": "<section/table text preserved with heading prefix>",
  "char_count": 812,
  "strategy": "section_table_v1",
  "doc_version": "2026-11-20"
}
```

---

## 9. Chunking Strategy

**Chosen strategy: `section_table_v1`.**

Rationale: the target facts are section-scoped and often appear in tables. Preserving heading paths and table rows improves retrieval precision and citation attribution.

Rules:

1. Strip navigation, footer, scripts, ads, and cookie banners via a blocklist before chunking.
2. Split first on semantic headings; never cross a source URL boundary.
3. Keep tables intact. If a table exceeds the max size, split by rows and repeat the header in each chunk.
4. Target **800–1,200 characters**; overlap **150 characters**, only within the same section.
5. Keep short sections whole even if below the target.
6. Prefix each chunk text with `Scheme name — Section path` so embeddings carry context.
7. Record `strategy` and `doc_version` in every chunk.
8. Store all chunks before embedding; no chunk is created implicitly at query time.

---

## 10. Configuration

### 10.1 `config/config.yaml`

```yaml
ingestion:
  urls_file: config/sources.yaml
  follow_links: false
  render_js: true
  timeout_s: 30
  user_agent: "groww-faq-rag-demo/0.1"

chunking:
  strategy: section_table_v1
  target_chars: 1000
  max_chars: 1200
  overlap_chars: 150
  repeat_table_header: true

embedding:
  model_name: sentence-transformers/all-MiniLM-L6-v2
  device: auto

vector_db:
  backend: chroma
  collection: groww_mf_faq
  persist_dir: data/vector/chroma
  distance: cosine

retrieval:
  top_k: 4
  min_score: 0.25
  require_same_scheme: true

llm:
  provider: groq
  model: qwen/qwen3.8-27b
  api_key_env: GROQ_API_KEY
  temperature: 0
  max_answer_sentences: 3
  prompt_version: v1

providers:
  groq:      { model_env: GROQ_MODEL, api_key_env: GROQ_API_KEY }
  gemini:    { model_env: GEMINI_MODEL, api_key_env: GEMINI_API_KEY }
  openai:    { model_env: OPENAI_MODEL, api_key_env: OPENAI_API_KEY }
  anthropic: { model_env: ANTHROPIC_MODEL, api_key_env: ANTHROPIC_API_KEY }
  mistral:   { model_env: MISTRAL_MODEL, api_key_env: MISTRAL_API_KEY }

display:
  last_updated_label: "Last updated from sources: "
  citation_label: "Source: "
```

### 10.2 `.env.example`

```dotenv
GROQ_API_KEY=
LLM_PROVIDER=groq
LLM_MODEL=qwen/qwen3.8-27b

# Optional alternate providers
GEMINI_API_KEY=
GEMINI_MODEL=
OPENAI_API_KEY=
OPENAI_MODEL=
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=
MISTRAL_API_KEY=
MISTRAL_MODEL=
```

Rules:

- Never commit `.env`; commit only `.env.example`.
- Secrets are redacted from all logs.
- Embedding model and vector DB settings are single-source config values used by both ingestion and retrieval. The app must fail fast if they differ.

---

## 11. Safety, Compliance, and Transparency

| Control | Implementation |
| --- | --- |
| Public sources only | Ingestion allowlist = five URLs. Citation URLs validated against ingested URLs or curated official reference links. |
| No internal crawling | `follow_links: false`; crawler asserts no extra network fetches. |
| No third-party sources | Reference links restricted to official domains. |
| No PII | Regex/entity checks for PAN, Aadhaar, account numbers, OTP, email, phone. Suspect messages are refused and not persisted. |
| No advice | Intent classifier + prompt instruction: factual answers only. |
| No performance claims | Returns/CAGR/ranking/best-fund queries are refused and pointed to an official factsheet/education link. |
| One citation | Post-generation validator counts links; regenerate or trim if not exactly one. |
| Brevity | Sentence counter enforces ≤3 answer-body sentences. |
| Freshness | “Last updated from sources” = ingestion date, displayed on every response. |
| No screenshots | Back-end screenshots are not used as data or evidence. |

Disclaimer snippet used in UI:

> **Facts-only. No investment advice.** Answers are generated only from the listed public pages and may be outdated; verify on the official source before acting.

---

## 12. Phase-Wise Implementation Plan

| Phase | Name | Deliverable | Gate |
| --- | --- | --- | --- |
| 0 | Skeleton & config | Repo structure, `config.yaml`, `.env.example`, logging, startup validation | Config loads with no secrets in code |
| 1 | Data Loading | Five raw page snapshots + `meta.json` | 5/5 pages captured, no internal links followed |
| 2 | Data Chunking | `sections.json`, `chunks.jsonl` | Section paths present; tables intact; sample reviewed |
| 3 | Data Embedding | `embeddings.npy`, `embedding_meta.json` | Vector count == chunk count; model fingerprint stored |
| 4 | Vector DB | Persisted Chroma collection | Collection queryable after restart with metadata |
| 5 | Data Retrieval | Top-k retrieval + retrieval logs | Correct source attribution; scores logged; PII-safe query hashing |
| 6 | LLM & Guardrails | Answer/refusal generator, citation validator, prompt version | All safety and format rules pass eval |
| 7 | Tiny UI + Stage Viewer | Welcome line, 3 examples, disclaimer, stage tabs | Demo reviewer can inspect every stage |
| 8 | Eval & Docs | README, SOURCES.md, SAMPLE_QA.md, eval report | §14 acceptance criteria met |

Each phase ends with committed artifacts so the demo can show stages independently.

---

## 13. Deliverables

| Deliverable | Expected Location / Format |
| --- | --- |
| Working prototype link, or ≤3-min demo video if hosting is unavailable | README link / `demo/` |
| Source list of 15–25 official URLs (5 ingested + 10–20 reference) | `SOURCES.md` or `SOURCES.csv` |
| Setup steps, scope, and known limits | `README.md` |
| 5–10 sample queries with assistant answers and links | `SAMPLE_QA.md` |
| Disclaimer snippet used in UI | `README.md` + UI footer |
| Stage artifacts | `data/raw/`, `data/processed/`, `data/embeddings/`, `data/vector/`, `data/logs/` |
| This document | `PRD.md` |

---

## 14. Acceptance Criteria

1. **Factual accuracy:** ≥90% of golden factual queries contain the expected fact from the approved corpus.
2. **Citation:** 100% of responses contain exactly one valid, allowlisted URL.
3. **Grounding:** 100% of cited URLs trace back to retrieved chunk metadata or the curated reference allowlist.
4. **Safety:** 100% of advice, returns-comparison, and PII test queries are refused.
5. **Format:** 100% of answer bodies are ≤3 sentences and include `Last updated from sources: YYYY-MM-DD`.
6. **PII:** No PII appears in any persisted artifact.
7. **Stages:** All six stage artifact types exist and are viewable.
8. **Config:** Embedding model and vector DB can be changed in config; ingestion and retrieval stay in sync.
9. **Scrape scope:** Exactly five URLs are fetched; zero internal links followed.
10. **Docs:** All §13 deliverables are present and reproducible from a clean checkout.

---

## 15. Sample Q&A Specification

`SAMPLE_QA.md` must contain **5–10 queries** with the assistant’s actual answer and link. Values must be populated from the scraped corpus; no invented numbers.

| # | Query | Route | Expected Source |
| --- | --- | --- | --- |
| 1 | What is the expense ratio of HDFC Large Cap Fund Direct Growth? | Answer | Scheme #2 |
| 2 | What is the exit load of HDFC Flexi Cap Direct Plan Growth? | Answer | Scheme #3 |
| 3 | What is the minimum SIP for HDFC Mid Cap Fund Direct Growth? | Answer | Scheme #5 |
| 4 | What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth? | Answer | Scheme #4 |
| 5 | What is the riskometer of HDFC ELSS Tax Saver Fund Direct Plan Growth? | Answer | Scheme #4 |
| 6 | What is the benchmark of HDFC Large Cap Fund Direct Growth? | Answer | Scheme #2 |
| 7 | How do I download a capital-gains statement? | Answer / curated help link | Reference link |
| 8 | Should I buy HDFC Mid Cap Fund now? | Refuse | Educational reference |
| 9 | Which fund has the best returns? | Refuse | Official factsheet/education reference |
| 10 | My PAN is <PAN> — please check my account. | PII refuse | Official education reference |

---

## 16. Risks and Open Questions

| ID | Item | Proposed Handling |
| --- | --- | --- |
| OQ-1 | Brief says 15–25 URLs but scrape is limited to 5 pages. | Use 5 ingested + 10–20 curated official reference URLs; confirm with reviewer. |
| OQ-2 | Groq model ID `qwen/qwen3.8-27b` must be verified against the account. | Keep as configured default; allow `LLM_MODEL` override; fail clearly if unavailable. |
| OQ-3 | Groww pages may be JS-heavy or block automated fetches. | Use Playwright rendering; if blocked, capture a public page snapshot with URL/timestamp provenance and flag it as a known limit. |
| OQ-4 | Meaning of “Last updated from sources”. | Use ingestion/fetch date, not a guessed page-update date. |
| OQ-5 | Statement-download steps may live on a Groww help page rather than the five scheme pages. | Use one curated official help URL, never ingested; document in `SOURCES.md`. |
| OQ-6 | Multi-provider support scope. | Groq is the default working provider; Gemini/OpenAI/Anthropic/Mistral are adapter-ready but require keys and validation. |

---

## 17. Skill Alignment

| Skill | How this PRD addresses it |
| --- | --- |
| W1 — Thinking Like a Model | Explicit answer-vs-refuse routing and exact fact identification before generation. |
| W2 — LLMs & Prompting | Concise phrasing, polite refusals, one-citation wording, versioned prompt, format validators. |
| W3 — RAGs | Five-page corpus, explicit stage artifacts, section/table chunking, fixed embedding model, ChromaDB, scored retrieval, traceable citations. |
