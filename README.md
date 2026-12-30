# RepoMind – GenAI GitHub Repository Analyzer

RepoMind is a production-minded, end-to-end **AI-powered GitHub repository intelligence platform** built with **FastAPI, LangChain, OpenAI, ChromaDB, Streamlit, and Plotly**.

Submit any public (or token-authenticated private) GitHub repository URL to:
- Safely shallow-clone, filter, and extract source code without executing repository code.
- Automatically detect languages, frameworks, dependencies, entry points, Python AST symbols, and API routes.
- Build a repository-isolated **ChromaDB vector index** with OpenAI embeddings and SHA-256 deduplication caching.
- Generate grounded AI repository overviews, architecture analyses (with Mermaid diagrams), preliminary code quality & security reviews, and developer documentation.
- Ask natural-language questions through a **grounded RAG chatbot** with exact file-path and line-number citations.
- Export complete **Markdown** and **JSON** analysis reports.

---

## Architecture

```text
repomind/
├── backend/
│   ├── main.py                      # FastAPI application entrypoint
│   ├── api/
│   │   ├── dependencies.py          # Dependency injection container
│   │   └── routes/
│   │       ├── health.py            # /health & /api/v1/config/status
│   │       └── repositories.py      # Analyze, status, stats, files, docs, chat, reports
│   ├── core/
│   │   ├── config.py                # Pydantic BaseSettings (.env config)
│   │   ├── exceptions.py            # Domain exception hierarchy
│   │   └── logging_config.py        # Logging with automatic secret redaction
│   ├── models/
│   │   └── schemas.py               # Pydantic domain & API contracts
│   ├── prompts/                     # Reusable external system prompt templates
│   │   ├── repository_analyst.txt
│   │   ├── architecture_analyzer.txt
│   │   ├── rag_assistant.txt
│   │   ├── code_reviewer.txt
│   │   └── documentation_generator.txt
│   ├── services/
│   │   ├── github_loader.py         # URL validation, GitHub API metadata, shallow clone
│   │   ├── repository_processor.py  # Safe traversal, filtering, language detection, redaction
│   │   ├── code_analyzer.py         # Tree, Python AST, routes, manifests, stats
│   │   ├── code_chunker.py          # AST-aware Python & LangChain language-aware chunking
│   │   ├── embedding_service.py     # Batched OpenAI embeddings with retry & SHA-256 cache
│   │   ├── vector_store.py          # Per-repository isolated ChromaDB collections
│   │   ├── llm_engine.py            # LangChain ChatOpenAI analysis & docs workflows
│   │   ├── rag_engine.py            # Grounded RAG Q&A with citations & uncertainty detection
│   │   ├── report_generator.py      # Markdown & JSON report export
│   │   ├── analysis_store.py        # File-backed persistence for records & redacted snapshots
│   │   └── pipeline.py              # End-to-end orchestrator
│   └── utils/
│       ├── security.py              # SecretRedactor, path-traversal guards, token estimation
│       └── prompt_loader.py         # External prompt loader
├── frontend/
│   ├── app.py                       # Streamlit main dashboard entrypoint
│   ├── api_client.py                # Typed HTTP client for FastAPI backend
│   ├── styles.py                    # Dark SaaS theme styling
│   ├── components/                  # Plotly charts, KPI cards, interactive file explorer
│   └── views/                       # Dashboard, Architecture, Chat, Review, Docs, History, Settings
├── tests/                           # Pytest suite with sample repo fixture & mocked APIs
├── .env.example
├── .gitignore
└── pyproject.toml
```

---

## Prerequisites

- **Python 3.11+** (Python 3.12 recommended if any native wheel is unavailable on newer interpreters)
- **[uv](https://docs.astral.sh/uv/)** for fast dependency & virtualenv management
- **Git** available on your system `PATH`
- **OpenAI API key** (required for embeddings, RAG chat, AI insights, and doc generation; deterministic static analysis works even without a key)

---

## Installation

```bash
cd repomind

# Install dependencies (including dev/test extras)
uv sync --extra dev
```

Copy the environment template and configure your keys:

```bash
cp .env.example .env
```

Edit `.env` and set at least:

```env
OPENAI_API_KEY=sk-...
# Optional: default token for private repos / higher GitHub API rate limits
GITHUB_TOKEN=
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | *(required for AI)* | OpenAI API key for chat & embeddings |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Chat model used for insights, review, docs, and RAG |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model used for ChromaDB indexing |
| `OPENAI_TEMPERATURE` | `0.1` | Sampling temperature |
| `GITHUB_TOKEN` | *(optional)* | Default GitHub personal access token |
| `MAX_REPO_SIZE_MB` | `200` | Maximum allowed repository size |
| `MAX_FILE_SIZE_KB` | `512` | Per-file extraction limit |
| `MAX_FILES_ANALYZED` | `500` | Maximum source files processed per repository |
| `CHUNK_SIZE` | `1500` | Target chunk size in characters |
| `CHUNK_OVERLAP` | `200` | Overlap between adjacent chunks |
| `MAX_CHUNK_TOKENS` | `600` | Hard token cap per chunk |
| `RAG_TOP_K` | `8` | Default number of retrieved code chunks per question |
| `BACKEND_HOST` | `127.0.0.1` | FastAPI bind address |
| `BACKEND_PORT` | `8000` | FastAPI port |
| `REPOMIND_API_URL` | `http://127.0.0.1:8000` | Backend URL used by Streamlit frontend |

---

## Running the Application

Start the backend and frontend in two separate terminals:

**Terminal 1 – FastAPI Backend:**
```bash
uv run uvicorn backend.main:app --reload
```
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

**Terminal 2 – React Frontend (Recommended):**
```bash
cd frontend-react
npm install
npm run dev
```
Dashboard URL: `http://127.0.0.1:5173` (proxies `/api` and `/health` to `http://127.0.0.1:8000`)

**Alternative – Streamlit Frontend:**
```bash
uv run streamlit run frontend/app.py
```
Dashboard URL: `http://localhost:8501`

---

## Running Tests

```bash
uv run pytest -v
```

Unit and API integration tests mock external OpenAI and GitHub network calls and use a local sample repository fixture.

---

## Security Practices

- Never executes code, scripts, or install commands from analyzed repositories.
- Strict GitHub HTTPS URL validation and path-traversal guards.
- Private repository tokens are passed via Git HTTP extraheader (never embedded in URLs or logs).
- Automatic secret pattern detection and redaction (`[REDACTED]`) prior to logging, LLM prompts, RAG indexing, file preview, and report export.
- Prompt-injection hardening in all system prompt templates (repository contents are treated strictly as untrusted data).
- Temporary cloned repositories are deleted after analysis completes.
- Preliminary AI code review explicitly disclaims that it is not a replacement for formal SAST/DAST/security audits.

---

## Known Limitations

- Single-process file-backed JSON persistence (`data/analyses`) and background threads (`BackgroundTasks`); for multi-user production deployments, switch to PostgreSQL + Celery/RQ.
- AST symbol extraction is currently deep for Python (`ast` module), with regex route detection for Express/JS/TS and language-aware chunking for all other supported languages.
- Very large monorepos are capped by `MAX_REPO_SIZE_MB` and `MAX_FILES_ANALYZED`.
