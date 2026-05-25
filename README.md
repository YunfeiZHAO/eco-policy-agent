# ECO - Policy RAG with Multi-Agent Workforce

A policy document analysis system with two execution modes: **ChatAgent Pipeline** (fixed 6-stage workflow) and **Workforce** (big task auto-decomposition).

## Features

### Two Execution Modes

| Mode | Architecture | Speed | Use Case |
|------|--------------|-------|----------|
| **Workflow** | Fixed 6-stage pipeline | ~5-6s | Fast, deterministic policy QA |
| **Workforce** | Big task auto-decomposition | ~2-3min | Exploratory analysis |

### Model Configuration

- **Provider registry** — preset providers (OpenAI, MiniMax, MiMo, Google, Zhipu, DeepSeek, Qwen) with per-provider API keys and base URLs
- **Global model** — default for all pipeline stages; auto-detects the first configured provider if unset
- **Per-stage overrides** — assign a different model to Retriever, Relevance, Resolver, Result, or Validation
- **Per-judge overrides** — 1–5 parallel judges, each with its own model (or inherit global)
- **Per-database default** — saved model preference per policy database (persisted in `data/databases/`)

### Workflow UI

- Live step-by-step progress with configurable poll interval
- **Final Answer** panel — validated answer surfaced after the pipeline completes
- **Per-judge cards** — score, rationale, and issues for each judge agent
- Structured judge output parsing (JSON and free-text) via `llm_response` utilities

### Supported LLM Providers

| Provider | API key env | Notes |
|----------|-------------|-------|
| **OpenAI** | `OPENAI_API_KEY` | GPT-4o, o1, o3-mini, etc. |
| **MiniMax** | `MINIMAX_API_KEY` | OpenAI-compatible endpoint (`MINIMAX_BASE_URL`, default `https://api.minimax.io/v1`) |
| **MiMo** (Xiaomi) | `MIMO_API_KEY` | OpenAI-compatible (`MIMO_BASE_URL`, default `https://api.xiaomimimo.com/v1`) |
| **Google** | `GOOGLE_API_KEY` | Gemini 1.5 / 2.0 |
| **Zhipu** | `ZHIPU_API_KEY` | GLM-4 family |
| **DeepSeek** | `DEEPSEEK_API_KEY` | R1, Chat, Coder |
| **Qwen** | `QWEN_API_KEY` | DashScope compatible mode |

Provider presets are stored in `data/providers.json`. Enable or disable providers via `PUT /api/providers/{name}`.

## Quick Start

```bash
# Setup
make setup

# Run backend + frontend (honcho)
make run

# Or run separately
make backend   # http://localhost:8000
make frontend  # http://localhost:5173
```

Copy `.env.example` to `.env` and set at least one provider API key.

### Environment Variables

```bash
# MiniMax (checked first when auto-detecting)
MINIMAX_API_KEY=your-key
MINIMAX_BASE_URL=https://api.minimax.io/v1

# MiMo (Xiaomi)
MIMO_API_KEY=your-key
MIMO_BASE_URL=https://api.xiaomimimo.com/v1

# OpenAI
OPENAI_API_KEY=your-key

# Google Gemini
GOOGLE_API_KEY=your-key

# Zhipu GLM
ZHIPU_API_KEY=your-key

# DeepSeek
DEEPSEEK_API_KEY=your-key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

# Qwen
QWEN_API_KEY=your-key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

See `.env.example` for backend/frontend host, CORS, and ChromaDB settings.

## Docker

```bash
# Build and run (serves API on port 8000)
make docker-build
make docker-run

# Stop and remove container
make docker-stop
```

Mount `data/` for persistent databases and indexes. Pass secrets via `--env-file .env`.

## Architecture

### Workflow Mode (ChatAgent Pipeline)

```
Retriever → Relevance → Resolver → Judges (×N) → Result → Validation → Final Answer
```

Fixed 6-stage pipeline with explicit context passing. Judges run in parallel; each returns a normalized score, body, and issues list.

### Workforce Mode (Big Task)

```
Big Task + Context → Coordinator → Workers (Analyst/Reviewer/Writer) → Result
```

All context provided upfront; the Workforce coordinator handles decomposition.

## API Endpoints

### Workflow

| Endpoint | Description |
|----------|-------------|
| `POST /api/databases/{id}/workflow/start` | Start pipeline in background; returns `run_id` for polling |
| `POST /api/databases/{id}/workflow/run` | Run pipeline synchronously |
| `GET /api/databases/{id}/workflow/run/{run_id}/status` | Poll step status and final result |
| `GET /api/databases/{id}/workflow/run/{run_id}/step/{n}/info` | Step detail |

### Workforce

| Endpoint | Description |
|----------|-------------|
| `POST /api/databases/{id}/workforce/run` | Run Workforce mode |

### System & providers

| Endpoint | Description |
|----------|-------------|
| `GET /api/models` | Available models grouped by provider + auto-detected default |
| `GET /api/providers` | List providers and configuration status |
| `GET /api/providers/{name}` | Provider details |
| `PUT /api/providers/{name}` | Enable/disable provider |
| `GET /api/config` | Embedding models, chunking strategies, LLM models |
| `PATCH /api/databases/{id}` | Update `default_model`, `description` |

## Project Structure

```
├── frontend/                          Vue.js UI
│   ├── src/views/
│   │   ├── Home.vue                   Database list + mode selection
│   │   ├── Workflow.vue               ChatAgent Pipeline UI (judges, Final Answer)
│   │   ├── Workforce.vue              Workforce mode UI
│   │   └── ...
├── src/schema_to_workforce/
│   ├── agents/
│   │   ├── multi_agent.py             ChatAgent Pipeline (6-stage)
│   │   └── workforce_pipeline.py      Workforce mode (big task)
│   ├── backend/
│   │   ├── app.py                     FastAPI app, provider/model APIs
│   │   ├── routes/workflow.py         Pipeline API (sync + async)
│   │   ├── routes/workforce.py        Workforce API
│   │   └── deps.py                    Shared dependencies
│   ├── utils/
│   │   ├── provider_registry.py       Multi-provider presets & registry
│   │   ├── model_utils.py             Model creation & platform detection
│   │   └── llm_response.py            Judge output parsing & normalization
│   └── rag/                           RAG engine
├── data/
│   ├── providers.json                 Provider registry (auto-created)
│   └── databases/                     Per-database configs & indexes
```

## CLI

```bash
# Index PDFs
uv run schema-to-workforce index --input data/raw/*.pdf

# Query
uv run schema-to-workforce query "What are the data protection provisions?"

# Interactive
uv run schema-to-workforce interactive
```

## Tests

```bash
make test
# or
uv run pytest tests/ -v
```
