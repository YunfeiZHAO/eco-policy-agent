# Eco-Policy-Agent Quick Reference

**Version**: 0.2.0
**Last Updated**: 2025-01-24

## Quick Start

### Installation

```bash
# Clone repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install dependencies (requires uv)
uv sync --dev

# Setup pre-commit hooks
pre-commit install
```

### Basic Usage

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Initialize pipeline
pipeline = EnhancedRAGPipeline(
    use_cache=True,
    use_query_expansion=True,
    use_reranking=True
)

# Index documents
stats = pipeline.index_documents(["document.pdf"])

# Query
results = pipeline.query("What are the trade provisions?", top_k=5)
```

## Common Tasks

### 1. Add Resilience to External Calls

```python
from eco_policy_agent.utils.resilience import retry, circuit_breaker, combine_resilience

# Simple retry
@retry(max_attempts=3, exceptions=(ConnectionError, TimeoutError))
def fetch_data(url):
    return requests.get(url)

# Circuit breaker
@circuit_breaker("external_api", failure_threshold=5)
def call_api():
    return external_service.call()

# Combined
@combine_resilience(
    retry_config=RetryConfig(max_attempts=3),
    circuit_config=CircuitBreakerConfig(failure_threshold=5),
    fallback_func=lambda: {"cached": "data"}
)
def critical_operation():
    return api.call()
```

### 2. Setup Logging

```python
from eco_policy_agent.utils.structured_logging import setup_logging, get_logger, LogContext

# Development (colored console)
setup_logging(level=logging.INFO, colored=True)

# Production (JSON structured)
setup_logging(
    level=logging.INFO,
    structured=True,
    service_name="my-service",
    log_file="/var/log/app.log"
)

logger = get_logger(__name__)

# Add context
with LogContext.context(request_id="123", user_id="456"):
    logger.info("Processing request")
```

### 3. Track Performance

```python
from eco_policy_agent.utils.structured_logging import PerformanceLogger

perf = PerformanceLogger(logger)

# Context manager
with perf.track("database_query"):
    result = db.query("SELECT * FROM documents")

# Decorator
@log_execution_time("index_documents")
def index_documents(paths):
    return pipeline.index(paths)
```

### 4. Create FastAPI App

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
import time

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    initialize_metrics()
    yield
    # Shutdown
    cleanup()

app = FastAPI(lifespan=lifespan)
```

### 5. Parse Different Document Types

```python
from eco_policy_agent.utils.pdf_parser import PDFParser

parser = PDFParser()

# Supports PDF, TXT, MD
doc = parser.parse("document.txt")  # Auto-detects type
print(doc.title)
print(doc.full_text)
```

## Configuration

### Environment Variables

```bash
# Required
OPENAI_API_KEY=sk-...
ZHIPU_API_KEY=...

# Optional
CHUNK_SIZE=512
CHUNK_OVERLAP=50
EMBEDDING_MODEL=all-MiniLM-L6-v2

# Logging
LOG_LEVEL=INFO
LOG_STRUCTURED=false
LOG_FILE=/var/log/app.log

# Cache
CACHE_ENABLED=true
CACHE_TYPE=semantic
CACHE_TTL_HOURS=24
```

### Presets

```python
from eco_policy_agent.rag.presets import get_preset_config

# Quality over speed
config = get_preset_config("quality")

# Balanced
config = get_preset_config("balanced")

# Speed over quality
config = get_preset_config("speed")
```

## Testing

### Run Tests

```bash
# All tests
make test

# Unit tests only
make test-unit

# Integration tests
make test-integration

# With coverage
make test-coverage
```

### Test Markers

```bash
# Run only unit tests
pytest -m unit

# Run only E2E tests
pytest -m e2e

# Exclude slow tests
pytest -m "not slow"
```

## Code Quality

### Linting

```bash
# Check all
make lint

# Auto-fix
make format

# Individual tools
uv run ruff check .
uv run ruff format .
uv run mypy src/
```

### Pre-commit

```bash
# Install hooks
pre-commit install

# Run manually
pre-commit run --all-files
```

## Architecture

### Component Overview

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

### Key Modules

| Module | Purpose | Location |
|--------|---------|----------|
| RAG Pipeline | Query & indexing | `rag/pipeline.py` |
| Enhanced Pipeline | Advanced features | `rag/enhanced_pipeline.py` |
| Vector Store | ChromaDB wrapper | `rag/vector_store.py` |
| BM25 Search | Keyword search | `rag/bm25.py` |
| Chunker | Document chunking | `rag/chunker.py` |
| Embeddings | Vector generation | `rag/embeddings.py` |
| Cache | Query caching | `rag/cache.py` |
| PDF Parser | Document parsing | `utils/pdf_parser.py` |
| Resilience | Fault tolerance | `utils/resilience.py` |
| Logging | Structured logs | `utils/structured_logging.py` |

## Performance

### Expected Latency

| Operation | Latency | Notes |
|-----------|---------|-------|
| Base query | 150ms | Vector + BM25 |
| With expansion | 300-500ms | Multiple queries |
| With reranking | 200-400ms | Post-processing |
| Cached query | 5-10ms | Semantic cache |
| Document indexing | 30-60s | Per 20-page PDF |

### Optimization Tips

1. **Enable caching** for repeated queries
2. **Use appropriate top_k** (5-10 is usually sufficient)
3. **Adjust alpha** based on query type (semantic vs keyword)
4. **Use semantic cache** for similar queries
5. **Batch indexing** for multiple documents

## Troubleshooting

### Common Issues

#### 1. Import Errors

```bash
# Solution: Ensure uv is installed and dependencies are synced
uv sync --dev
```

#### 2. Missing Models

```bash
# Solution: Models download automatically on first use
# Check model cache location:
~/.cache/torch/sentence_transformers/
```

#### 3. ChromaDB Errors

```bash
# Solution: Clear collection
pipeline.vector_store.clear()
```

#### 4. Low Memory

```bash
# Solution: Use smaller batch size
pipeline.index_documents(paths, batch_size=10)
```

### Debug Mode

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Or use structured logging
from eco_policy_agent.utils.structured_logging import setup_logging
setup_logging(level=logging.DEBUG)
```

## API Endpoints

### REST API

```bash
# Start server
make run-api

# Query
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"query": "trade provisions", "top_k": 5}'

# Index
curl -X POST http://localhost:8000/api/v1/index \
  -H "Content-Type: application/json" \
  -d '{"file_paths": ["document.pdf"]}'

# Health
curl http://localhost:8000/health
```

### Web UI

```bash
# Start Streamlit
make run-web

# Access at http://localhost:8501
```

## Resources

### Documentation

- [CLAUDE.md](../CLAUDE.md) - Project guidance
- [ARCHITECTURE_DIAGRAMS.md](ARCHITECTURE_DIAGRAMS.md) - System architecture
- [API_REFERENCE.md](API_REFERENCE.md) - API documentation
- [DEVELOPMENT.md](DEVELOPMENT.md) - Development guide
- [RALPH_LOOP_REPORT.md](RALPH_LOOP_REPORT.md) - Improvement summary

### External Resources

- [ChromaDB Docs](https://docs.trychroma.com/)
- [Sentence Transformers](https://www.sbert.net/)
- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [Pydantic v2](https://docs.pydantic.dev/latest/)

## Support

### Issues

Report bugs and feature requests:
- GitHub Issues: https://github.com/YunfeiZHAO/eco-policy-agent/issues

### Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## License

MIT License - See LICENSE file for details

---

**Quick Reference Version**: 1.0
**Last Updated**: 2025-01-24
**Maintained By**: @YunfeiZHAO
