# ECO - Policy RAG with Multi-Agent Workforce

A policy document analysis system with two execution modes: **ChatAgent Pipeline** (fixed 6-stage workflow) and **Workforce** (big task auto-decomposition).

## Features

### Two Execution Modes

| Mode | Architecture | Speed | Use Case |
|------|--------------|-------|----------|
| **Workflow** | Fixed 6-stage pipeline | ~5-6s | Fast, deterministic policy QA |
| **Workforce** | Big task auto-decomposition | ~2-3min | Exploratory analysis |

### Per-Stage Model Configuration

- Global model selector (default: MiMo v2.5)
- Per-stage model overrides
- Dynamic judge count (1-5)
- Per-judge model configuration

### Supported LLM Platforms
- **MinMax** - via Antropic-compatible
- **MiMo** (Xiaomi) - via OpenAI-compatible endpoint
- **OpenAI** - GPT-4o, etc.
- **Zhipu** - GLM-4

## Quick Start

```bash
# Setup
make setup

# Run
make run

# Backend: http://localhost:8000
# Frontend: http://localhost:5173
```

### Environment Variables

Create `.env`:

```bash
# MiMo (default)
ANTHROPIC_BASE_URL=https://token-plan-ams.xiaomimimo.com/anthropic
ANTHROPIC_AUTH_TOKEN=your-api-key
ANTHROPIC_MODEL=mimo-v2.5

# Or OpenAI
OPENAI_API_KEY=your-openai-key
```

## Architecture

### Workflow Mode (ChatAgent Pipeline)

```
Retriever → Relevance → Resolver → Judges (×N) → Result → Validation
```

Fixed 6-stage pipeline with explicit context passing between stages.

### Workforce Mode (Big Task)

```
Big Task + Context → Coordinator → Workers (Analyst/Reviewer/Writer) → Result
```

All context provided upfront, Workforce coordinator handles decomposition.

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /api/databases/{id}/workflow/run` | Run ChatAgent Pipeline |
| `POST /api/databases/{id}/workforce/run` | Run Workforce mode |

## Project Structure

```
├── frontend/                          Vue.js UI
│   ├── src/views/
│   │   ├── Home.vue                   Database list + mode selection
│   │   ├── Workflow.vue               ChatAgent Pipeline UI
│   │   ├── Workforce.vue              Workforce mode UI
│   │   └── ...
├── src/schema_to_workforce/
│   ├── agents/
│   │   ├── multi_agent.py             ChatAgent Pipeline (6-stage)
│   │   ├── workforce_pipeline.py      Workforce mode (big task)
│   │   └── minimax_model.py           MiMo model adapter
│   ├── backend/
│   │   ├── routes/workflow.py         Pipeline API
│   │   ├── routes/workforce.py        Workforce API
│   │   └── deps.py                    Shared dependencies
│   └── rag/                           RAG engine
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
uv run pytest tests/ -v
```
