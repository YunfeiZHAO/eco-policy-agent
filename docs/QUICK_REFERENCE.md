# Eco-Policy-Agent Quick Reference

Quick command reference and common patterns for Eco-Policy-Agent.

## Installation

```bash
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent
make setup
```

## Essential Commands

### Setup & Validation
```bash
make setup              # Automated setup
make quickstart         # Interactive wizard
make check-env          # Validate environment
make health             # Project health check
```

### Running
```bash
make run                # Interactive CLI
make run-web            # Web UI (http://localhost:8501)
make run-api            # REST API (http://localhost:8000)
```

### Development
```bash
make install            # Install dependencies
make install-dev        # Install dev dependencies
make test               # Run tests
make lint               # Check code quality
make format             # Format code
```

### Operations
```bash
make backup             # Create backup
make backup-list        # List backups
make analytics          # Code statistics
```

## CLI Usage

### Index Documents
```bash
# Index all in directory
uv run eco-policy-agent index data/raw/

# Index specific files
uv run eco-policy-agent index -i doc1.pdf doc2.pdf

# Custom chunking
uv run eco-policy-agent index --chunking-strategy semantic --chunk-size 512
```

### Query Documents
```bash
# Single query
uv run eco-policy-agent query "your query here"

# With options
uv run eco-policy-agent query "query" --top-k 10 --search-method hybrid

# Interactive mode
uv run eco-policy-agent interactive

# Stats
uv run eco-policy-agent stats
```

## Python API

### Basic Pipeline
```python
from eco_policy_agent.rag.pipeline import RAGPipeline

pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
    hybrid_alpha=0.5,
)

pipeline.index_documents(["data/raw/document.pdf"])
results = pipeline.query("your query", top_k=5)
```

### Enhanced Pipeline (Recommended)
```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline(
    use_cache=True,              # 10-100x faster
    use_query_expansion=True,    # +10-15% recall
    use_multi_query=True,        # +15-20% recall
    use_reranking=True,          # +12-18% precision
)

pipeline.index_documents(["data/raw/document.pdf"])
results = pipeline.query("your query")
```

## REST API

### Start Server
```bash
uv run eco-policy-agent-api
# Open http://localhost:8000/docs
```

### Query
```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"query": "tariff elimination", "top_k": 5}'
```

### Endpoints
- `GET /` - API info
- `GET /health` - Health check
- `GET /metrics` - Prometheus metrics
- `GET /api/v1/status` - System status
- `POST /api/v1/query` - Query documents
- `POST /api/v1/index` - Index documents
- `POST /api/v1/upload` - Upload file
- `DELETE /api/v1/index` - Clear index

## Configuration

### Environment Variables (.env)
```bash
LOG_LEVEL=INFO
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHUNK_SIZE=1000
ALPHA=0.5
ENABLE_CACHE=true
```

### Presets
```python
from eco_policy_agent.rag.presets import PRESETS

# Available presets
print(PRESETS.keys())
# Use: preset = PRESETS["precision"]
```

## Performance Tuning

### For Specific Terms (names, numbers)
```python
pipeline.query("Article 15", alpha=0.3)
```

### For Concepts and Themes
```python
pipeline.query("trade liberalization", alpha=0.7)
```

### For Speed
```python
pipeline = EnhancedRAGPipeline(
    use_cache=True,
    use_query_expansion=False,  # Skip expansion
)
```

### For Quality
```python
pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_multi_query=True,
    use_reranking=True,
)
```

## Troubleshooting

### No Results
1. Check documents indexed: `uv run eco-policy-agent stats`
2. Try different alpha: `--alpha 0.3` (specific) or `--alpha 0.7` (concepts)
3. Try BM25: `--search-method bm25`

### Slow Queries
1. Enable caching: `use_cache=True`
2. Reduce top_k: `--top-k 3`
3. Use faster embedding model: `all-MiniLM-L6-v2`

### Import Errors
```bash
# Reinstall dependencies
uv sync

# Check environment
make check-env
```

## Docker

### Build & Run
```bash
# Build
docker build -t eco-policy-agent:latest .

# Run
docker run -p 8501:8501 -v $(pwd)/data:/app/data eco-policy-agent:latest

# Compose
docker-compose up -d
```

## Monitoring

### View Metrics
```bash
# Code analytics
make analytics

# Project health
make health

# Performance test
make perf-test FILE=data/raw/sample.txt
```

## Backup & Restore

```bash
# Create backup
make backup

# List backups
make backup-list

# Restore
make backup-restore
```

## Common Patterns

### Batch Indexing
```python
import glob
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline()
files = glob.glob("data/raw/*.pdf")
pipeline.index_documents(files)
```

### Batch Querying
```python
queries = ["query1", "query2", "query3"]
for query in queries:
    results = pipeline.query(query)
    print(f"{query}: {len(results)} results")
```

### Export Results
```python
import json

results = pipeline.query("query", top_k=10)
with open("results.json", "w") as f:
    json.dump(results, f, indent=2)
```

## Documentation

| Document | Purpose |
|----------|---------|
| [README.md](README.md) | Overview |
| [GETTING_STARTED.md](docs/GETTING_STARTED.md) | Quick start |
| [API_REFERENCE.md](docs/API_REFERENCE.md) | REST API |
| [API.md](docs/API.md) | Python API |
| [USER_GUIDE.md](docs/USER_GUIDE.md) | Complete guide |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Deployment |
| [SUPPORT.md](SUPPORT.md) | Troubleshooting |

## Support

- **Issues**: https://github.com/YunfeiZHAO/eco-policy-agent/issues
- **Discussions**: https://github.com/YunfeiZHAO/eco-policy-agent/discussions
- **Documentation**: docs/

---

**Version**: 0.1.0 | **License**: MIT | **Python**: 3.12+
