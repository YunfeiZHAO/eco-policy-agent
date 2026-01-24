# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Eco-Policy-Agent is a production-ready RAG (Retrieval-Augmented Generation) system designed for querying and analyzing policy documents, particularly trade agreements and economic policies. The system combines semantic search (vector similarity) with keyword search (BM25) and AI agents (CamelAI) to provide accurate, context-aware answers with source citations.

**Key Design Principle**: Privacy-focused local processing. Embeddings and keyword search run entirely on-device using sentence-transformers and ChromaDB. Only the optional LLM agent requires external API keys (OpenAI/Zhipu).

## Essential Commands

### Development Setup
```bash
# Quick setup (interactive wizard)
make setup

# Manual setup
uv sync --dev
pre-commit install
```

### Testing
```bash
# Run all tests
make test                    # or: uv run pytest tests/ -v

# Run with coverage
make test-coverage           # or: uv run pytest tests/ --cov=src/eco_policy_agent

# Run specific test types
make test-unit               # Unit tests only
make test-integration        # Integration tests

# Run single test file
uv run pytest tests/test_rag_system.py -v
```

### Code Quality
```bash
# Lint and format
make lint                    # Run ruff, mypy, and bandit
make format                  # Auto-fix ruff issues and format

# Individual tools
uv run ruff check .          # Linting
uv run ruff format .         # Format
uv run mypy src/             # Type checking
uv run bandit -r src/        # Security linting
```

### Running the Application
```bash
# CLI interactive mode
make run                     # or: uv run eco-policy-agent interactive

# Web UI (Streamlit)
make run-web                 # or: uv run eco-policy-agent-web

# REST API (FastAPI)
make run-api                 # or: uv run eco-policy-agent-api

# Index documents
uv run eco-policy-agent index

# Query directly
uv run eco-policy-agent query "your question here"
```

### Build and Docker
```bash
make build                   # Build package
docker-compose up            # Run with Docker
```

## High-Level Architecture

The system follows a layered RAG pipeline architecture:

```
CLI/Web/API
    ↓
RAG Pipeline (basic or enhanced)
    ↓
Hybrid Search (vector + BM25)
    ↓
Vector Store (ChromaDB) + BM25 Index
    ↓
Chunker → Embeddings → PDF Parser
    ↓
Raw Documents
```

### Core Data Flows

**Indexing Flow:**
1. PDF Parser extracts text and structure from documents
2. Chunker splits documents using configurable strategies (hierarchical, fixed-size, semantic)
3. Embeddings model generates vector representations (sentence-transformers)
4. Vector Store (ChromaDB) stores embeddings for semantic search
5. BM25 Index builds keyword search index

**Query Flow:**
1. User query enters the pipeline
2. (Enhanced only) Query expansion generates variants for better recall
3. Hybrid search combines vector similarity + BM25 scores
4. (Enhanced only) Reranking improves precision with adaptive strategies
5. (Enhanced only) Semantic cache stores results for 10-100x speedup
6. Policy Agent (CamelAI) generates context-aware answer with citations

## Key Components and Their Relationships

### RAG Pipeline Layer
- **`src/eco_policy_agent/rag/pipeline.py`**: Basic RAG pipeline. Use for simple use cases.
- **`src/eco_policy_agent/rag/enhanced_pipeline.py`**: Enhanced pipeline with query expansion, multi-query retrieval, reranking, and semantic caching. Use for production.

**When modifying the pipeline:** Maintain separation between indexing (offline) and querying (online) operations. The enhanced pipeline wraps the basic pipeline using a decorator pattern.

### Search System
- **`hybrid_search.py`**: Combines vector and BM25 search using weighted linear combination: `score = α * vector_score + (1-α) * bm25_score`
  - α tuning: Use 0.7 for semantic queries, 0.3 for specific queries (names, articles), 0.5 for balanced
- **`vector_store.py`**: ChromaDB wrapper for semantic search. Single-machine only (not distributed).
- **`bm25.py`**: Keyword search using rank-bm25. Keeps entire corpus in memory.

**When modifying search:** Both searchers must be updated together when indexing. The hybrid searcher normalizes scores from both methods before combining.

### Chunking Strategies
- **`chunker.py`**: Four strategies:
  - `HIERARCHICAL` (default): Preserves document structure (sections, subsections). Best for policy docs.
  - `FIXED_SIZE`: Exact size chunks with overlap. Simple but may break boundaries.
  - `SEMANTIC`: Respects sentence/paragraph boundaries. Better readability.
  - `HYBRID`: Combines hierarchical + semantic.

**When adding a new chunking strategy:** Add to `ChunkingStrategy` enum, implement in `DocumentChunker.chunk_document()`, and update docs.

### Evaluation and Enhancement
- **`evaluation.py`**: IR metrics (Precision, Recall, F1, MRR, NDCG, MAP). Use for validating changes.
- **`query_expansion.py`**: Generates query variants using LLM to handle vocabulary mismatch.
- **`reranker.py`**: Multiple strategies (hybrid, diversity, combined, adaptive).
- **`cache.py`**: Exact and semantic caching for performance.

### Configuration
- **`.env` file**: Configure API keys, model paths, chunking parameters, search settings
- **`presets.py`**: Pre-configured settings for different scenarios (speed, balanced, quality)

## Important Technical Constraints

### Scalability Limitations
- **Single-machine only**: ChromaDB doesn't support distributed mode
- **Memory-bound BM25**: Entire keyword corpus in memory
- **No streaming**: Full documents must be loaded

### Performance Characteristics
- Indexing: ~30-60 seconds per 20-page PDF (CPU-bound)
- Query latency: ~150ms hybrid search, ~2-5 seconds with LLM agent
- Storage: ~75-300KB per document for vectors

### Type Checking Configuration
- Mypy is configured for gradual typing (not strict mode)
- External dependencies ignore missing imports
- Core modules prefer typed function signatures but don't require them
- Run `uv run mypy src/` to check

## Common Development Patterns

### Adding a New Feature to the Pipeline

1. **For new search methods**: Create new searcher class with `index_documents()` and `search()` methods, then update `RAGPipeline.__init__()` to support it.

2. **For new chunking strategies**: Add to `ChunkingStrategy` enum, implement in `DocumentChunker.chunk_document()`, add tests in `tests/test_rag_system.py`.

3. **For new embedding models**: Add to `SUPPORTED_MODELS` in `embeddings.py`, handle in `embed_text()` method, update README with model specs.

### Debugging

Enable debug logging:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

Check pipeline state:
```python
stats = pipeline.get_stats()  # Returns indexed doc count, vector store size
```

Test individual components:
```python
from eco_policy_agent.rag.chunker import DocumentChunker
chunker = DocumentChunker()
chunks = chunker.chunk_document(doc)
```

### Error Handling

Use custom exceptions from `src/eco_policy_agent/exceptions.py`:
- `SearchError`: General search failures
- `IndexingError`: Document indexing failures
- `ConfigurationError`: Invalid configuration

## Testing Strategy

- **Unit tests** (`tests/test_rag_system.py`): Individual components with mocked dependencies
- **Integration tests** (`tests/test_basic_functionality.py`, `tests/test_integration_sample_data.py`): End-to-end workflows
- **Evaluation tests** (`tests/test_evaluation.py`): Quality metrics with ground truth

Test coverage target: 80%+. Run `make test-coverage` before submitting changes.

## External Dependencies

- **uv**: Package manager (required, not pip)
- **ChromaDB**: Vector database (local, persistent)
- **sentence-transformers**: Local embedding models (no API calls)
- **CamelAI**: Agent framework for LLM orchestration
- **rank-bm25**: BM25 keyword search

Optional LLM providers (configured via `.env`):
- OpenAI API (for GPT models)
- Zhipu API (for GLM models)
