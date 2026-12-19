# ECO - Policy RAG with Multi-Agent Workforce

A system for coding trade agreements against a codebook (DCA: *Decompose, Collect, Adjudicate*).
It has two execution modes: the **Workflow**, an evidence-bound multi-agent coding pipeline,
and **Workforce**, which decomposes a big task automatically.

The Workflow implements the pipeline described in the paper: three-round hybrid retrieval,
one Relevance screening pass with first-hop context, three independent Judges, and a Final
Result that adjudicates their opinions rather than voting. **Each stage is specified in
[`docs/specs/`](docs/specs/00-overview.md)**, including every place where the code
intentionally differs from the paper.

## Specifications

| Spec | Stage |
|------|-------|
| [00](docs/specs/00-overview.md) | Overview, design principles, changes from the previous pipeline |
| [01](docs/specs/01-document-indexing.md) | Treaty-structure-aware PDF parsing, chunking and coverage checks |
| [02](docs/specs/02-model-providers.md) | Provider registry, Qwen3.6-27B defaults, context budget |
| [03](docs/specs/03-evidence-context.md) | Evidence context: originals, Article handoff, cross-references |
| [04](docs/specs/04-hybrid-retrieval.md) | Fixed three-round query plan and one screening pass |
| [05](docs/specs/05-judges.md) | Judge evidence packet, opinions, disagreement checks |
| [06](docs/specs/06-final-result.md) | Adjudication, null reasons, delivery validation, advisory review |
| [07](docs/specs/07-agents-and-orchestration.md) | Agents and workflow wiring; legacy code removed |
| [08](docs/specs/08-frontend.md) | How the UI presents screening, opinions and the decision |
| [09](docs/specs/09-evaluation.md) | Evaluation runner and scorer (accuracy, κ, weighted κ, Fleiss' κ, tokens) |

## Features

### Two Execution Modes

| Mode | Architecture | Speed | Use Case |
|------|--------------|-------|----------|
| **Workflow** | DCA coding pipeline (Decompose → Retrieve → Screen → 3 Judges → Result) | minutes per question | Codebook coding with audited evidence |
| **Workforce** | Big task auto-decomposition | ~2-3min | Exploratory analysis |

### Model Configuration

- **Provider registry** — preset providers (OpenAI, MiniMax, MiMo, Google, Zhipu, DeepSeek, Qwen) with per-provider API keys and base URLs
- **Global model** — default for all pipeline stages; auto-detects the first configured provider if unset
- **Per-stage overrides** — assign a different model to Retriever, Relevance, Resolver, Result, or Validation
- **Per-judge overrides** — 1–5 parallel judges, each with its own model (or inherit global)
- **Per-database default** — saved model preference per policy database (persisted in `data/databases/`)

### Workflow UI

- Live step-by-step progress with configurable poll interval
- **Relevance evidence** — the original provisions handed to the Judges, with source, heading and pages
- **Judge opinions** — code, reasoning, references and specific uncertainties for each Judge
- **Adjudicated decision** — the Final Result's code (or null reason), reasoning and post-review state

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

### Workflow Mode (DCA pipeline)

```
Decompose → Retriever (3 rounds, hybrid) → Relevance screening + first-hop context
          → Judges ×3 (explicit evidence · institutional interpretation · robustness)
          → Final Result (adjudication) → advisory post-review
```

Judges see only screened original provisions and give independent opinions. The Final
Result adjudicates their opinions against the same evidence; it may return no code with a
`null_reason` (`no_relevant_evidence` or `missing_required_material`). The post-review flags
issues for a human but never changes the code. See [spec 07](docs/specs/07-agents-and-orchestration.md).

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
│   │   ├── agents.py                  Relevance, Judge and Result agents
│   │   ├── multi_agent_workflow.py    DCA pipeline orchestration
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
│   └── rag/                           Indexing, retrieval, evidence context, judge/result inputs and checks
├── scripts/eval/                      Evaluation runner and scorer (spec 09)
├── docs/specs/                        Stage specifications 00–09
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

## Evaluation

```bash
# Run every codebook question on one agreement (gold answers are never read here)
uv run python scripts/eval/run.py --pdf path/to/agreement.pdf --model qwen3.6-27b

# Score one or more runs against gold files
uv run python scripts/eval/score.py --run runs/<name> --gold gold/<name>.json
```

See [spec 09](docs/specs/09-evaluation.md) for options, run layout and scoring rules.

## Tests

```bash
make test
# or
uv run pytest tests/ -v
cd frontend && npx vitest run
```

Tests that need the private agreement PDFs are marked `private_data`. They are skipped
unless a `测试/` folder is found in a parent directory or `DCA_PRIVATE_DATA` points to one.
`test_basic_functionality.py` and `test_rag_system.py` download an embedding model, so they
need network access to Hugging Face.
