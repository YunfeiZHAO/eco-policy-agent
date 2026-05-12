# schema-to-workforce

Build a workforce-style multi-agent pipeline from a hand-designed schema.

## Vision

The goal of this project is to turn a hand-designed schema into an executable multi-agent workflow.

Instead of hard-coding agent roles, routing logic, and tool sequences directly in Python, the user defines a schema that describes:

- the workforce objective
- the available agent roles
- each agent's inputs and outputs
- dependencies between agents
- execution order, fan-out, and merge points
- shared memory, validation, and retry policies

The runtime then compiles that schema into a workforce pipeline that can be executed, inspected, and refined.

## Core Idea

The schema is the source of truth.

Given a hand-designed schema, the system should be able to:

1. parse and validate the schema
2. normalize it into an internal graph
3. instantiate agents from role definitions
4. wire message passing and shared state
5. execute the graph with checkpoints, validation, and retries
6. return both the final artifact and an execution trace

## Target Use Cases

- Generate a research workforce from a domain schema
- Build document-processing pipelines from declarative agent definitions
- Create planning, drafting, reviewing, and QA agent chains from a single config
- Experiment with different workforce topologies without rewriting orchestration code
- Inspect how schema changes affect execution paths, latency, and output quality

## Proposed Architecture

```text
Hand-Designed Schema
        |
        v
Schema Loader
        |
        v
Schema Validator
        |
        v
Workforce Compiler
        |
        v
Execution Graph
        |
        +-------------------+
        |                   |
        v                   v
Agent Factory        Shared State / Memory
        |                   |
        +---------+---------+
                  |
                  v
          Workforce Orchestrator
                  |
        +---------+---------+
        |         |         |
        v         v         v
     Worker A  Worker B  Reviewer
        |         |         |
        +---------+---------+
                  |
                  v
         Aggregation / Validation
                  |
                  v
          Final Output + Trace
```

## Schema Responsibilities

The hand-designed schema should describe the runtime, not just the data model.

Suggested schema sections:

### 1. Workforce metadata

- workflow name
- version
- objective
- default execution policy

### 2. Agent definitions

- agent id
- role name
- system prompt or behavioral contract
- tools available to the agent
- input contract
- output contract

### 3. Topology

- upstream dependencies
- parallel branches
- merge nodes
- approval or review gates

### 4. State and memory

- shared context keys
- per-agent scratchpad fields
- persistent artifacts
- trace and logging settings

### 5. Reliability controls

- validation rules
- retry policy
- timeout policy
- fallback path

## Example Conceptual Schema

```yaml
workflow:
  name: workforce_from_schema
  objective: Produce a reviewed deliverable from an input request

agents:
  - id: planner
    role: plan the work
    outputs: [task_graph]

  - id: researcher
    role: gather supporting context
    inputs: [task_graph]
    outputs: [evidence_pack]

  - id: drafter
    role: produce the first draft
    inputs: [task_graph, evidence_pack]
    outputs: [draft]

  - id: reviewer
    role: validate the draft against requirements
    inputs: [draft]
    outputs: [review]

edges:
  - from: planner
    to: researcher
  - from: planner
    to: drafter
  - from: researcher
    to: drafter
  - from: drafter
    to: reviewer
```

This is not yet the repository's runtime format. It shows the intended design direction.

## Execution Model

The intended execution flow is:

1. Load a schema file.
2. Validate structure, references, and contracts.
3. Compile the schema into an execution graph.
4. Create concrete agent instances from schema definitions.
5. Run the workforce with shared state and per-node outputs.
6. Validate intermediate artifacts.
7. Retry or route to fallback nodes when validation fails.
8. Emit the final result, execution logs, and trace metadata.

## Planned Components

The repository will likely evolve toward components like these:

- `schema/loader.py` to read YAML or JSON workforce schemas
- `schema/validator.py` to validate references, contracts, and topology
- `compiler/workforce_compiler.py` to transform schema into an internal DAG
- `agents/factory.py` to instantiate agents from role definitions
- `runtime/orchestrator.py` to execute the compiled workforce
- `runtime/state.py` to manage shared memory and artifacts
- `runtime/trace.py` to capture execution events and debugging data
- `examples/` to hold sample schemas and runnable workforce demos

## Current Repository State

Right now the codebase still reflects the previous policy-document RAG implementation:

- package name: `schema-to-workforce`
- source package: `src/schema_to_workforce`
- current focus: PDF parsing, retrieval, reranking, and policy Q&A

Useful existing assets that may be repurposed during the transition:

- CLI entry points and application packaging
- agent-oriented integration patterns
- pipeline-style orchestration structure
- evaluation and experimentation scaffolding

Areas that still need to be built for the new project direction:

- schema definition format
- schema parser and validator
- multi-agent graph compiler
- workforce orchestrator
- shared-state model
- execution tracing for workforce runs

## Development Direction

An incremental migration path is:

1. Define the first schema format in YAML.
2. Add schema validation and a small internal graph model.
3. Create a minimal orchestrator for sequential and parallel nodes.
4. Introduce a small set of workforce agents such as planner, worker, reviewer.
5. Add trace output and artifact persistence.
6. Rename package and CLI surfaces once the new runtime exists.

## Local Setup

```bash
make setup
```

This installs both backend Python dependencies and frontend npm dependencies.

For local HuggingFace embeddings (optional — pulls PyTorch):

```bash
uv sync --extra local
```

### Environment Variables

Create a `.env` file or export at least one API key for the agent:

- `OPENAI_API_KEY` — for GPT-4o
- `GOOGLE_API_KEY` — for Gemini
- `ZHIPU_API_KEY` — for GLM-4
- `BACKEND_HOST` — backend bind host, default `0.0.0.0`
- `BACKEND_PORT` — backend port, default `8000`
- `FRONTEND_HOST` — Vite dev server bind host, default `0.0.0.0`
- `FRONTEND_PORT` — Vite dev server port, default `5173`
- `VITE_BACKEND_URL` — frontend API base URL. Leave empty for same-origin serving or Vite proxy; set it for separated frontend/backend deployments.

You can also set keys at runtime via the Settings page in the UI.

## Running the App

Start both the FastAPI backend and Vue.js frontend with one command:

```bash
make run
```

This launches:

- **Backend** → http://localhost:8000 (API docs at `/docs`)
- **Frontend** → http://localhost:5173

Press `Ctrl+C` to stop both.

`make dev` is kept as an alias for the same command.

You can also run them separately:

```bash
# Backend only
make backend

# Frontend only
make frontend
```

### Production Build

Build the Vue frontend and serve it directly from FastAPI:

```bash
make build
make start
```

The built files in `frontend/dist/` are served automatically at `/`.

## CLI

A command-line interface is also available for scripting and headless use:

```bash
# Index PDFs
uv run schema-to-workforce index --input data/raw/*.pdf

# One-shot query
uv run schema-to-workforce query "What are the data protection provisions?"

# Interactive REPL
uv run schema-to-workforce interactive
```

## Run the FastAPI Backend

The project exposes a REST API for querying policy documents, managing databases, and interacting with the CamelAI agent.

The server starts on `http://localhost:8000` by default. Interactive docs are available at:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### API Overview

| Group | Endpoint | Description |
|-------|----------|-------------|
| **Databases** | `GET /api/databases` | List all databases |
| | `POST /api/databases` | Create a new database |
| | `GET /api/databases/{db_id}` | Get database details |
| | `DELETE /api/databases/{db_id}` | Delete a database |
| | `GET /api/databases/{db_id}/stats` | Pipeline statistics |
| | `POST /api/databases/{db_id}/index` | Upload & index PDFs |
| **Retrieval** | `POST /api/databases/{db_id}/query` | RAG query (hybrid/vector/bm25) |
| | `POST /api/databases/{db_id}/context` | Get formatted context |
| | `PUT /api/databases/{db_id}/alpha` | Set hybrid alpha weight |
| | `POST /api/databases/{db_id}/explain` | Query with explanation |
| | `POST /api/databases/{db_id}/compare` | Compare retrieval strategies |
| | `POST /api/databases/{db_id}/cache/clear` | Clear result cache |
| **Agent** | `POST /api/databases/{db_id}/agent/query` | Ask the policy agent |
| | `POST /api/databases/{db_id}/agent/chat` | Chat with the agent |
| | `POST /api/databases/{db_id}/agent/compare` | Compare search methods |
| **History** | `GET /api/databases/{db_id}/history` | Query history |
| | `PUT /api/databases/{db_id}/history/{qid}/results/{rid}/annotate` | Annotate result |
| **System** | `GET /health` | Health check |

### Quick Example

```bash
# Create a database
curl -X POST http://localhost:8000/api/databases \
  -H "Content-Type: application/json" \
  -d '{"name": "Trade Agreements", "chunking_strategy": "hierarchical"}'

# Index a PDF (replace DB_ID with the returned db_id)
curl -X POST http://localhost:8000/api/databases/DB_ID/index \
  -F "files=@data/raw/agreement.pdf"

# Query
curl -X POST http://localhost:8000/api/databases/DB_ID/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the data protection provisions?", "top_k": 5}'

# Ask the agent
curl -X POST http://localhost:8000/api/databases/DB_ID/agent/query \
  -H "Content-Type: application/json" \
  -d '{"question": "Summarize the digital trade chapter"}'
```

### Environment Variables

Set at least one API key for the agent endpoints:

- `OPENAI_API_KEY` — for GPT-4o
- `GOOGLE_API_KEY` — for Gemini
- `ZHIPU_API_KEY` — for GLM-4 (default)

## Tests

```bash
uv run pytest tests/ -v
```

## Project Structure

```
schema_to_workforce/
├── frontend/                  Vue.js UI
│   ├── src/views/             Pages: Home, Database, Ask, Settings
│   ├── src/api.js             API client
│   └── vite.config.js         Dev proxy to backend
├── src/schema_to_workforce/   Python package
│   ├── backend/               FastAPI app + routes
│   ├── rag/                   RAG engine (pipelines, search, caching)
│   ├── agents/                CamelAI policy agent
│   ├── utils/                 PDF parser
│   └── cli.py                 CLI entry point
├── tests/
├── examples/
├── Procfile.dev               honcho process definitions
└── pyproject.toml
```

## Near-Term Goal

The immediate objective for this repository is not another retrieval feature. It is to establish the first working path from:

**hand-designed schema -> validated graph -> instantiated workforce -> executed result**

Once that path exists, the project can grow into richer planning, routing, validation, and multi-agent coordination features.
