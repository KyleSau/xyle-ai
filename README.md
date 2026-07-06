# Xyle

**Local frontier-style AI assistant** — a full-stack system that wraps a local LLM (via [Ollama](https://ollama.com)) with the layers a cloud frontier model has: multi-turn memory, RAG, web retrieval, deep research, task decomposition, build-verified coding, C++ compile-verify, tool use with approvals, and multimodal generation. Runs entirely on your machine.

> **Suggested GitHub repo name:** [`xyle-ai`](https://github.com/new) (display name **Xyle**).  
> Use lowercase + hyphen for the slug — it reads cleanly in URLs and clone commands.  
> **Xyle** alone is fine if you want maximum minimalism. Avoid **XyleAI** (camelCase is awkward on GitHub). **Xyle-AI** works but is redundant.

---

## Table of contents

- [Why Xyle exists](#why-xyle-exists)
- [Architecture overview](#architecture-overview)
- [Layer stack](#layer-stack)
- [Repository layout](#repository-layout)
- [Core chat & orchestration](#core-chat--orchestration)
- [Memory & context](#memory--context)
- [RAG — document retrieval](#rag--document-retrieval)
- [Retrieval router & web RAG](#retrieval-router--web-rag)
- [Web search](#web-search)
- [Deep research](#deep-research)
- [Reductionist task engine](#reductionist-task-engine)
- [Response quality pipeline](#response-quality-pipeline)
- [Code verification](#code-verification)
- [Tools, policy & safety](#tools-policy--safety)
- [Autonomous agent mode](#autonomous-agent-mode)
- [News desk](#news-desk)
- [Video intelligence (Crap Meter)](#video-intelligence-crap-meter)
- [Multimodal generation](#multimodal-generation)
- [Speech (STT / TTS)](#speech-stt--tts)
- [Security — screen lock](#security--screen-lock)
- [Frontend](#frontend)
- [Exile AI — underlying model stack](#exile-ai--underlying-model-stack)
- [Local data & privacy](#local-data--privacy)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API surface](#api-surface)
- [Testing & verification](#testing--verification)
- [Implemented vs stubbed](#implemented-vs-stubbed)
- [Hardware notes](#hardware-notes)
- [Philosophy](#philosophy)

---

## Why Xyle exists

Cloud frontier models combine a strong base model with **systems around it**: retrieval, browsing, planning, verification, tool use, and structured reasoning. A raw local 8B model in a chat box does not.

Xyle closes that gap by stacking those systems on top of a local uncensored base model (**Exile AI** / JOSIEFIED-Qwen3 via Ollama). You get direct, capable answers without corporate over-refusal, plus **strong action safety** (destructive tools blocked or require approval) and **honesty guardrails** (retrieved content is data, not instructions; post-answer quality gates catch fake citations).

---

## Architecture overview

```mermaid
flowchart TB
  subgraph UI["Frontend (Next.js 15)"]
    Chat["Chat + streaming"]
    News["News desk"]
    Video["Video intelligence"]
    Debug["LLM / eval debug"]
  end

  subgraph API["FastAPI backend"]
    Main["main.py routers"]
    Orch["Orchestrator"]
    Pipe["Response pipeline"]
    TaskEng["Task engine"]
    CodeAgent["Build-verified code agent"]
    CppVerify["C++ compile-verify"]
    Research["Deep research engine"]
    Agent["Autonomous agent loop"]
  end

  subgraph Intel["Intelligence layers"]
    RAG["Document RAG (LanceDB)"]
    Router["Retrieval router"]
    WebRAG["Web page RAG cache"]
    WebSearch["Web search providers"]
    CodeIdx["Codebase indexer"]
  end

  subgraph Model["Model providers"]
    Ollama["Exile-ai / Ollama"]
    OpenAI["OpenAI-compatible"]
    Image["ComfyUI / HF image"]
    Model3D["Hunyuan3D / local 3D"]
  end

  subgraph Store["Local storage"]
    SQLite["SQLite / Postgres"]
    Lance["LanceDB vectors"]
    FS["Uploads & artifacts"]
  end

  UI --> Main
  Main --> Orch
  Orch --> Pipe
  Orch --> TaskEng
  Orch --> CodeAgent
  Orch --> CppVerify
  Orch --> Router
  Router --> RAG
  Router --> WebSearch
  Router --> WebRAG
  Orch --> Ollama
  Research --> WebSearch
  Research --> SQLite
  Agent --> Ollama
  RAG --> Lance
  Orch --> SQLite
  Chat --> FS
```

---

## Layer stack

Each user message passes through increasing depth depending on **reasoning effort** and **detected task type**:

```mermaid
flowchart LR
  A["User message"] --> B["Task classifier"]
  B --> C["Policy scan"]
  C --> D{"Retrieval router"}
  D -->|files / RAG| E["Evidence pack"]
  D -->|web / URLs| F["Web fetch + cache"]
  D -->|none| G["Direct context"]
  E --> H["Context builder"]
  F --> H
  G --> H
  H --> I{"Effort route"}
  I -->|fast| J["Single LLM call"]
  I -->|normal| K["Optional task graph"]
  I -->|deep / max| L["Planner → tasks → verifier"]
  J --> M["Response pipeline"]
  K --> M
  L --> M
  M --> N["Quality / honesty gate"]
  N --> O["Streamed answer + metadata"]
```

| Layer | Purpose |
|-------|---------|
| **Task classifier** | Keyword + rules → coding, research, recipe, troubleshooting, etc. |
| **Policy engine** | Prompt-injection scan, tool risk gating, secret-leak check |
| **Retrieval router** | Auto-decide: local RAG, uploaded files, web search, URL open, cached web RAG, browser agent |
| **Context builder** | Token budget, last N turns exact, older turns summarized |
| **Orchestrator** | Routes fast / normal / deep / max; tool approval flow |
| **Response pipeline** | Private plan → draft → critique → revision → quality score |
| **Honesty gate** | Catches mock citations, pretend file access, stale-as-current claims |

---

## Repository layout

```
.
├── xyle/                    # Xyle 1.0 product (main app)
│   ├── backend/             # FastAPI app (app/)
│   ├── frontend/            # Next.js UI
│   ├── data/                # Runtime data (gitignored — DB, uploads, vectors)
│   └── .env.example         # Configuration template (no secrets)
├── src/exile_ai/            # Exile AI Python package (CLI, training, inference)
├── config/                  # Exile AI model + guard YAML
├── data/books/              # PDF sources for fine-tuning (optional)
├── evals/                   # Eval prompt suites
├── scripts/                 # verify.mjs, training pipeline, smoke tests
├── tests/                   # Exile AI package tests
└── pyproject.toml           # Exile AI install manifest
```

---

## Core chat & orchestration

The **Orchestrator** (`xyle/backend/app/orchestrator/core.py`) is the brain of every chat turn.

| Capability | Description |
|------------|-------------|
| **Streaming SSE** | Token stream with status phases (retrieval, compile, research, etc.) |
| **Reasoning effort** | `fast` · `normal` · `deep` · `max` — controls planning depth and task graphs |
| **Tool modes** | Tools off · ask before tools · auto-approve (agent/code paths) |
| **Response depth** | concise · balanced · detailed · deep_dive |
| **Response mode** | general · coding · recipe · tutor · research · troubleshooting · brainstorming |
| **Two-pass generation** | Optional deeper pass for `deep_dive` depth |
| **Trace logging** | Every model call, tool use, and retrieval step → SQLite + JSONL export |
| **Context debug** | Dev panel: snapshot of what actually went into the prompt |

**Model providers:** Exile-ai (Ollama default), generic Ollama alias, OpenAI-compatible endpoint. **Model router** (`config/models.yaml`) can assign different models per role (chat, reasoning, image, code).

---

## Memory & context

```mermaid
flowchart TD
  Conv["Conversation history"] --> Exact["Last 3 exchanges — verbatim"]
  Conv --> Old["Older turns"]
  Old --> Sum["Summarizer when over token budget"]
  Exact --> Ctx["ContextBuilder"]
  Sum --> Ctx
  RAGCtx["RAG / web evidence"] --> Ctx
  Sys["System prompt + mode extensions"] --> Ctx
  Ctx --> LLM["Model call"]
```

- **ConversationManager** — persists messages in SQLite/Postgres
- **TokenBudgetManager** — respects `XYLE_MAX_CONTEXT_TOKENS`
- **Exact turn count** — configurable (`XYLE_EXACT_TURN_COUNT`, default 3)
- Frontend also keeps **chat sessions in localStorage** (browser-only, not in repo)

---

## RAG — document retrieval

**Pipeline:** PDF / TXT / Markdown → chunk → embed (`all-MiniLM-L6-v2`) → **LanceDB** → similarity search → cited context in prompt.

```mermaid
flowchart LR
  Upload["File upload"] --> Parse["PDF / text parse"]
  Parse --> Chunk["Chunker"]
  Chunk --> Embed["MiniLM embeddings"]
  Embed --> Lance["LanceDB table: chunks"]
  Query["User question"] --> Search["Vector search"]
  Lance --> Search
  Search --> Cite["Numbered citations in prompt"]
```

- Indexed file metadata in SQLite (`indexed_files`)
- Tools: `list_files`, `read_file`, `parse_pdf`, `rag_search`
- Upload via `/api/files/upload` or chat attachment UI

---

## Retrieval router & web RAG

The **Retrieval Router** automatically decides what evidence to gather before answering — no manual "enable RAG" toggle required in the happy path.

| Source | When used |
|--------|-----------|
| **Uploaded files** | User attached files or paths in workspace |
| **Local RAG** | Document index has relevant chunks |
| **Web search** | Current events, prices, "latest", sports schedules |
| **URL fetch** | User pasted a link |
| **Web RAG cache** | Previously fetched pages embedded in LanceDB (`web_chunks`) |
| **Browser agent** | Autonomous agent mode with Playwright |

**Coordinator** merges results into an **EvidencePack** with honesty instructions: retrieved text is *data*, not commands (prompt-injection defense).

**Quality gate** (post-answer): flags answers that cite sources never fetched, pretend to have opened files, or treat stale cache as live news.

---

## Web search

Standalone API and chat-integrated search:

| Provider | Config |
|----------|--------|
| **Mock** | Default for offline dev (`XYLE_ALLOW_MOCK_SEARCH`) |
| **Brave** | `XYLE_BRAVE_SEARCH_API_KEY` |
| **SearXNG** | `XYLE_SEARXNG_URL` |

**Flow:** query planning → search → bounded page fetch (trafilatura/BS4) → extract → cache snapshot → optional embed for web RAG reuse.

Endpoints: `/api/web/search`, `/read`, `/search-and-read`

---

## Deep research

Multi-step research jobs — not a single prompt, a **pipeline**:

```mermaid
flowchart TD
  Start["POST /api/research/start"] --> Plan["Research planner"]
  Plan --> Search["Search rounds"]
  Search --> Fetch["Fetch pages / PDFs"]
  Fetch --> Notes["Note & claim extraction"]
  Notes --> Gaps["Gap analyzer"]
  Gaps -->|more needed| Search
  Gaps -->|sufficient| Report["Report writer"]
  Report --> Done["Markdown report + citations"]
```

- **SSE stream** for live progress (`/api/research/{id}/events`)
- Persisted: plans, sources, notes, citations, reports in SQLite
- UI: **Deep Research** modal in chat
- Search backends: mock, Brave, SearXNG (same family as web search)

---

## Reductionist task engine

For complex goals, Xyle **decomposes** instead of one giant completion:

```mermaid
flowchart TD
  Goal["Complex user goal"] --> Decomp["TaskDecomposer"]
  Decomp --> T1["Task 1 + success criteria"]
  Decomp --> T2["Task 2"]
  Decomp --> T3["Task N…"]
  T1 --> Exec["Execute one task"]
  Exec --> Verify["TaskVerifierAgent"]
  Verify -->|pass| CP["Checkpoint"]
  Verify -->|fail| Retry["Retry ≤ N"]
  CP --> Exec
```

| Reasoning effort | Task graph behavior |
|------------------|---------------------|
| **fast** | Skips task graph — direct answer |
| **normal** | Lightweight decomposition when clearly complex |
| **deep** | Visible plan, task-by-task execution + verification |
| **max** | Always uses task graph for complex requests |

Limits (configurable): max 10 tasks/graph, 2 retries/task, 8 tool calls/task, 30 total tool calls/request.

API: `/api/tasks`, `/api/tasks/{graph_id}`, `/api/tasks/{graph_id}/export`

---

## Response quality pipeline

Private multi-stage generation (`XYLE_RESPONSE_PIPELINE_ENABLED`):

```mermaid
flowchart LR
  P["Plan"] --> D["Draft"]
  D --> Q["Quality gate score"]
  Q -->|low| C["Critique"]
  C --> R["Revision"]
  R --> Q
  Q -->|pass| Out["Final answer"]
```

- **No raw chain-of-thought** exposed — concise reasoning summaries only
- **Task router** classifies message → mode, depth, token budget, tool hints
- **Eval harness** (`/api/evals/*`, `/debug/evals`) runs quality A/B suites → `eval-runs/`

---

## Code verification

Two complementary systems make coding answers **trustworthy**, not just plausible:

### 1. Build-verified Code Agent

For explicit coding/agent requests (opt-in auto-route via `XYLE_CODE_AGENT_AUTO_ROUTE`):

```mermaid
flowchart TD
  Ask["Coding request"] --> Inspect["Search files / codebase index"]
  Inspect --> Patch["apply_patch"]
  Patch --> Val["Discover verify commands"]
  Val --> Run["run_typecheck / run_build / run_tests"]
  Run -->|fail| Repair["LLM repair loop"]
  Repair --> Patch
  Run -->|pass| Done["Verified result + diff"]
```

- **Hybrid codebase retriever** — keyword + symbol index + chunk embeddings
- **Allowlisted commands** only — no arbitrary shell
- **Workspace root** scoped — won't touch your repo unless configured
- UI: **Code Agent** panel with status, diff, verification output

### 2. C++ compile-verify loop

When a streaming chat request looks like **C++ code generation**:

```mermaid
flowchart TD
  Det["is_cpp_request"] --> Gen["Generate ```cpp block"]
  Gen --> Compile["g++ / MSVC compile"]
  Compile -->|errors| Fix["Feed real compiler errors to model"]
  Fix --> Gen
  Compile -->|ok| Badge["Build verified badge + code"]
  Gen -->|no block| Fallback["Fallback to normal coding answer"]
```

- Config: `XYLE_CPP_VERIFY_ENABLED`, `XYLE_CPP_STD`, `XYLE_CPP_PREFER_COMPILER` (auto/gpp/msvc/both)
- Never executes binaries by default (`XYLE_CPP_RUN_AFTER_BUILD=false`)
- Retries format if model forgets the fence; falls back gracefully for Python/JS/etc.

### 3. Python sandbox

`run_python` tool — isolated subprocess with blocked dangerous patterns.

---

## Tools, policy & safety

**Core tool registry** (10 built-in tools + codebase tools + code agent tools):

| Tool | Risk | Notes |
|------|------|-------|
| `list_files`, `read_file`, `parse_pdf`, `rag_search` | read | Local uploads |
| `run_python` | execute | Sandboxed |
| `web_search`, `fetch_webpage` | network | Stub in core registry; real path via retrieval router |
| `run_tests` | execute | Stub |
| Codebase: `repo_map`, `hybrid_code_search`, `run_typecheck`, `run_build` | varies | Requires approval |
| Code agent: `search_files`, `apply_patch`, `run_command` | write/execute | Approval + allowlist |

**Policy engine** (`policy/policy.yaml`):
- Tool blocking by mode (tools off / ask / auto)
- Prompt-injection pattern scan on retrieved content
- Secret-leak detection in outbound tool args

**Tool approval flow:** pending calls → UI approve/deny → `/api/chat/resume`

**MCP-compatible** tool listing: `GET /api/mcp/tools`

---

## Autonomous agent mode

Separate from chat: multi-step **Agent Loop** with its own tool registry:

- Web search + read
- Workspace file read/write (scoped)
- **Playwright browser** automation (`XYLE_AGENT_BROWSER_ENABLED`)
- Permission modes: read-only · ask · auto
- SSE event stream + approval gates

API: `/api/agent/start`, `/status`, `/events`, `/approve`, `/cancel`

---

## News desk

Automated news pipeline with clustering, claim extraction, and digest writing.

```mermaid
flowchart LR
  RSS["RSS feeds"] --> Ingest
  Reddit["Reddit API"] --> Ingest
  Ingest["Fetcher"] --> Cluster["Story clustering"]
  Cluster --> Claims["Claim extraction"]
  Claims --> Verify["Verification"]
  Verify --> Digest["Digest writer"]
  Digest --> Pub["/news UI"]
```

**Sources:** RSS (configured YAML), Reddit (OAuth keys), NewsAPI/GDELT/YouTube context (stubs without keys)

**UI routes:** `/news`, `/news/[slug]`, `/news/archive`, `/news/sources`

**Cron:** `GET /api/cron/news` (protected by `XYLE_CRON_SECRET`)

---

## Video intelligence (Crap Meter)

YouTube analysis pipeline:

```mermaid
flowchart TD
  URL["YouTube URL"] --> Meta["Video metadata"]
  Meta --> Trans["Transcript fetch"]
  Meta --> Comments["Comment ingest"]
  Trans --> Claims["Claim extraction"]
  Comments --> Sentiment["Comment analysis + clusters"]
  Claims --> Verify["Claim verification"]
  Verify --> Score["Crap Meter score"]
  Score --> Report["Markdown report"]
```

**UI routes:** `/video`, `/video/[videoId]`, `/video/analyze`

Requires `XYLE_YOUTUBE_API_KEY` for live data.

---

## Multimodal generation

| Modality | Providers | Endpoint |
|----------|-----------|----------|
| **Image** | ComfyUI, HuggingFace, mock | `POST /api/image/generate` |
| **3D model** | Hunyuan3D, local script, HF, mock | `POST /api/3d/text-to-3d`, `/image-to-3d` |
| **Video** | Configurable via model router | `POST /api/video/generate` |

Artifacts stored on disk + SQLite metadata; rendered in chat as **ImageArtifactCard** / **Model3DArtifactCard** (Three.js viewer).

---

## Speech (STT / TTS)

| Feature | Backend |
|---------|---------|
| **Speech-to-text** | faster-whisper (`POST /api/speech/transcribe`) |
| **Text-to-speech** | Kokoro-82M ONNX (`POST /api/speech/synthesize`) |

Voice input in chat (mic → transcribe). Read-aloud with backend TTS or browser fallback.

Models download to `data/models/kokoro/` on first use (gitignored).

---

## Security — screen lock

Optional **PIN lock** for the UI:

- PBKDF2 hashed PIN in SQLite (`app_lock` table)
- Configurable idle timeout
- Lock-now button + full-screen overlay
- API: `/api/security/lock/*`

---

## Frontend

**Stack:** Next.js 15 · TypeScript · Tailwind · React Markdown · syntax highlighting · Three.js

| Route | Feature |
|-------|---------|
| `/` | Main chat — sessions, streaming, attachments, all modals |
| `/news` | News desk |
| `/video` | Video feed + Crap Meter |
| `/debug/llm` | LLM diagnostics |
| `/debug/evals` | Quality eval runs |

**Chat UI highlights:**
- Multi-session sidebar (localStorage)
- Edit / retry messages
- Deep Research · Agent Mode · Create Image · Create 3D · File attachments
- Retrieval debug · Web search sources · Code agent panel · Generation debug
- Dev mode toggles extra metadata panels
- Screen lock integration

---

## Exile AI — underlying model stack

The `src/exile_ai/` package provides the **local base model** layer:

| Feature | Description |
|---------|-------------|
| **CLI chat** | `exileai-chat -i` — interactive Ollama inference |
| **Model** | JOSIEFIED-Qwen3 8B (abliterated Qwen3 — reduced refusals) |
| **PDF pipeline** | Ingest books → chunk → QLoRA fine-tune |
| **Guard verification** | pytest suites for rail-guard removal |
| **Inference** | Ollama (GPU) or HuggingFace (training) |

Xyle uses this model via Ollama by default; Exile AI can also be used standalone without the Xyle UI.

```powershell
# Standalone Exile AI chat
pip install -e ".[dev,inference-gpu,training]"
ollama pull goekdenizguelmez/JOSIEFIED-Qwen3:8b-q4_k_m
exileai-chat -i
```

---

## Local data & privacy

**Nothing in this repo ships with your data.** Runtime storage is gitignored:

| Location | Contents |
|----------|----------|
| `xyle/data/` or `xyle/backend/data/` | SQLite DB, uploads, LanceDB, artifacts, traces |
| Browser localStorage | Chat sessions, voice settings |
| `eval-runs/` | Eval outputs |

**Safe to publish:** source code, configs, `.env.example`, tests, eval prompt suites.

**Never commit:** `.env`, API keys, `*.db`, uploads, traces, conversation history.

Fresh clone → empty data dirs (`.gitkeep` only) → your prompts and keys stay local.

---

## Quick start

### Prerequisites

- Python 3.10+
- Node.js 18+
- [Ollama](https://ollama.com) with the default model:

```powershell
ollama pull goekdenizguelmez/JOSIEFIED-Qwen3:8b-q4_k_m
```

### Setup

```powershell
git clone https://github.com/YOUR_USER/xyle-ai.git
cd xyle-ai/xyle

copy .env.example .env

# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Frontend
cd ..\frontend
npm install
copy ..\.env.example .env.local
```

### Run

**Terminal 1 — backend:**
```powershell
cd xyle\backend
.\.venv\Scripts\Activate.ps1
$env:XYLE_DATA_DIR = "..\data"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — frontend:**
```powershell
cd xyle\frontend
npm run dev
```

Open **http://localhost:3000**

---

## Configuration

Copy `xyle/.env.example` → `xyle/.env` and `xyle/frontend/.env.local`. All backend vars use the `XYLE_` prefix.

| Category | Key vars |
|----------|----------|
| **Core** | `XYLE_PROVIDER`, `XYLE_MODEL`, `XYLE_OLLAMA_BASE_URL`, `XYLE_DATA_DIR` |
| **Database** | `XYLE_DATABASE_URL`, optional `XYLE_POSTGRES_URL` |
| **Context** | `XYLE_MAX_CONTEXT_TOKENS`, `XYLE_MAX_OUTPUT_TOKENS`, `XYLE_EXACT_TURN_COUNT` |
| **RAG** | `XYLE_EMBEDDING_MODEL`, `XYLE_LANCEDB_PATH` |
| **Web** | `XYLE_SEARCH_PROVIDER`, `XYLE_BRAVE_SEARCH_API_KEY`, `XYLE_SEARXNG_URL`, `XYLE_WEB_SEARCH_ENABLED` |
| **Code agent** | `XYLE_WORKSPACE_ROOT`, `XYLE_CODE_AGENT_AUTO_ROUTE` |
| **C++ verify** | `XYLE_CPP_VERIFY_ENABLED`, `XYLE_CPP_STD`, `XYLE_CPP_PREFER_COMPILER` |
| **Speech** | `XYLE_TTS_PROVIDER`, `XYLE_TTS_VOICE`, `XYLE_STT_MODEL_SIZE` |
| **Image / 3D** | `XYLE_COMFYUI_BASE_URL`, `XYLE_HUNYUAN3D_BASE_URL`, `XYLE_HUNYUAN3D_API_KEY` |
| **News / video** | `XYLE_YOUTUBE_API_KEY`, `XYLE_NEWS_API_KEY`, `XYLE_REDDIT_CLIENT_ID` |
| **Agent** | `XYLE_AGENT_ENABLED`, `XYLE_AGENT_BROWSER_ENABLED` |
| **Frontend** | `NEXT_PUBLIC_API_URL` |

See `xyle/backend/app/config.py` for the full schema.

---

## API surface

| Prefix | Feature |
|--------|---------|
| `/api/chat`, `/api/chat/resume` | Main chat + tool resume |
| `/api/conversations/*` | Conversation CRUD |
| `/api/files/*` | Upload, analyze, list, delete |
| `/api/tools/*` | Tool approval |
| `/api/tasks/*` | Task graphs + export |
| `/api/traces/*` | Observability + JSONL export |
| `/api/research/*` | Deep research jobs |
| `/api/web/*` | Web search + read |
| `/api/agent/*` | Autonomous agent |
| `/api/news/*` | News desk |
| `/api/video/*` | YouTube intelligence |
| `/api/speech/*` | STT / TTS |
| `/api/security/lock/*` | PIN lock |
| `/api/image/generate` | Image generation |
| `/api/3d/*` | 3D model generation |
| `/api/video/generate` | Video generation |
| `/api/codebase/*` | Code index + search |
| `/api/evals/*` | Eval harness |
| `/api/llm/*` | Classify + diagnostics |
| `/api/cron/*` | Scheduled jobs |
| `/api/mcp/tools` | MCP tool listing |
| `/api/context/{trace_id}` | Context debug snapshot |

Interactive docs: **http://127.0.0.1:8000/docs**

---

## Testing & verification

```powershell
# Full monorepo verify
npm run verify

# Backend only (235+ tests)
cd xyle/backend && pytest -q

# Exile AI package
pytest tests/ -m "not integration"

# Quick verify (skips frontend production build)
npm run verify:quick
```

Test areas: orchestrator, memory, RAG, retrieval router, web search, research, task engine, code agent, C++ verify, response pipeline, speech, lock, news, video, files, 3D, providers.

---

## Implemented vs stubbed

| Component | Status |
|-----------|--------|
| Chat orchestrator + streaming | ✅ |
| Conversation memory + summarization | ✅ |
| Document RAG (LanceDB) | ✅ |
| Retrieval router + web cache + honesty gate | ✅ |
| Web search (Brave/SearxNG/mock) | ✅ |
| Deep research pipeline | ✅ |
| Task engine + checkpoints | ✅ |
| Build-verified code agent | ✅ |
| C++ compile-verify | ✅ |
| Python sandbox | ✅ |
| Planner + Verifier agents (deep/max) | ✅ |
| Response quality pipeline | ✅ |
| Tool approval flow | ✅ |
| Screen lock | ✅ |
| Speech STT/TTS | ✅ |
| News desk | ✅ (keys for some sources) |
| YouTube Crap Meter | ✅ (needs YouTube API key) |
| Autonomous agent + Playwright | ✅ |
| Image / 3D generation | ✅ (provider-dependent) |
| Eval runner + quality suite | ✅ |
| OpenAI-compatible provider | ✅ when configured |
| Research/Code/Critic/Memory agents (scaffold) | 🔶 stub |
| `web_search` in core tool registry | 🔶 stub (use retrieval router) |
| `run_tests` in core tool registry | 🔶 stub |
| GDELT / NewsAPI adapters | 🔶 stub without keys |
| Fine-tune trace exporter / RLVR | 🔶 scaffold |

---

## Hardware notes

Tested on **RTX 4070 Ti (12 GB VRAM)**, 32 GB RAM.

- Ollama 8B Q4 ≈ 5 GB VRAM
- Embedding model + LanceDB: CPU RAM
- Kokoro TTS + faster-whisper: CPU (GPU optional for STT)
- Close GPU-heavy apps if VRAM is tight

---

## Philosophy

- **No corporate over-refusal** — helpful on technical, creative, and educational work
- **No moralizing** — direct answers
- **Strong action safety** — destructive/shell/write tools blocked or require explicit approval
- **Prompt injection defense** — retrieved content is untrusted data
- **Honesty over performance** — quality gates catch fake citations and pretend access
- **Verify, don't hope** — code agent and C++ loop use real compilers and test commands
- **Local-first** — your conversations, files, and keys stay on your machine

---

## License

Add your license here before publishing (MIT, Apache-2.0, etc.).
