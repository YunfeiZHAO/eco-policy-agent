# Getting Started Guide

Welcome to Eco-Policy-Agent! This guide will help you get up and running quickly.

## Table of Contents

1. [Installation](#installation)
2. [Quick Start](#quick-start)
3. [Basic Usage](#basic-usage)
4. [Web Interface](#web-interface)
5. [REST API](#rest-api)
6. [Common Workflows](#common-workflows)
7. [Next Steps](#next-steps)
8. [Troubleshooting](#troubleshooting)

## Installation

### Option 1: Automated Setup (Recommended)

The automated setup will handle everything for you:

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Run the setup script
make setup
# OR
python scripts/setup.py
```

The setup script will:
- ✅ Check your Python version (requires 3.12+)
- ✅ Install/verify uv package manager
- ✅ Install all dependencies
- ✅ Create configuration file (.env)
- ✅ Set up data directories
- ✅ Run validation checks

### Option 2: Manual Installation

If you prefer manual installation:

#### Prerequisites

- **Python**: 3.12 or higher
- **uv**: Package manager ([install instructions](https://github.com/astral-sh/uv))
- **Git**: For cloning the repository

#### Step 1: Install uv

```bash
# On macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# On Windows
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# Or with pip
pip install uv
```

#### Step 2: Clone and Install

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install dependencies
uv sync

# Optional: Copy example configuration
cp .env.example .env
```

### Option 3: Docker

If you prefer using Docker:

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Build and run
docker-compose up -d

# Access web UI at http://localhost:8501
```

## Quick Start

### Interactive Quickstart

The quickest way to get started:

```bash
make quickstart
# OR
python scripts/quickstart.py
```

The quickstart wizard will guide you through:
1. Environment validation
2. Configuration setup
3. Data preparation
4. Document indexing
5. Running your first query

### Manual Quick Start

#### Step 1: Prepare Your Documents

Place your PDF documents in the `data/raw/` directory:

```bash
cp /path/to/your/document.pdf data/raw/
```

#### Step 2: Index Documents

```bash
# Using the CLI
uv run eco-policy-agent index data/raw/

# Or using the Python API
python -c "
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
pipeline = EnhancedRAGPipeline()
pipeline.index_documents(['data/raw/document.pdf'])
"
```

#### Step 3: Query Your Documents

```bash
# Interactive mode
uv run eco-policy-agent interactive

# Single query
uv run eco-policy-agent query "What are the tariff elimination provisions?"

# Web UI
uv run eco-policy-agent-web
# Then open http://localhost:8501
```

## Basic Usage

### Command Line Interface (CLI)

The CLI provides four main commands:

#### 1. Index Documents

```bash
# Index all documents in a directory
uv run eco-policy-agent index data/raw/

# Index specific files
uv run eco-policy-agent index -i doc1.pdf doc2.pdf

# Custom chunking
uv run eco-policy-agent index --chunking-strategy semantic --chunk-size 512

# Recursive chunking with metadata
uv run eco-policy-agent index --chunking-strategy recursive --extract-metadata
```

#### 2. Query Documents

```bash
# Basic query
uv run eco-policy-agent query "tariff elimination"

# With parameters
uv run eco-policy-agent query "dispute resolution" --top-k 10 --search-method hybrid

# Vector search only
uv run eco-policy-agent query "Article 15" --search-method vector

# BM25 search only
uv run eco-policy-agent query "dispute" --search-method bm25

# With explanation
uv run eco-policy-agent query "data protection" --explain
```

#### 3. Interactive Mode

```bash
uv run eco-policy-agent interactive
```

In interactive mode, you can:
- Type queries directly
- Use `/stats` to see system statistics
- Use `/help` for available commands
- Use `/quit` or `/exit` to quit

#### 4. System Statistics

```bash
uv run eco-policy-agent stats
```

### Python API

#### Basic Pipeline

```python
from eco_policy_agent.rag.pipeline import RAGPipeline

# Initialize pipeline
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
    hybrid_alpha=0.5,
)

# Index documents
pipeline.index_documents(["data/raw/agreement.pdf"])

# Query
results = pipeline.query(
    "What are the dispute resolution mechanisms?",
    top_k=5,
    search_method="hybrid"
)

# Display results
for i, result in enumerate(results, 1):
    print(f"\nResult {i}:")
    print(f"Score: {result['score']:.3f}")
    print(f"Content: {result['content'][:200]}...")
```

#### Enhanced Pipeline (Recommended)

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Initialize with all enhancements
pipeline = EnhancedRAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
    use_cache=True,              # 10-100x faster for cached queries
    use_query_expansion=True,    # +10-15% recall
    use_multi_query=True,        # +15-20% recall
    use_reranking=True,          # +12-18% precision
    reranking_strategy="adaptive",
)

# Index documents
pipeline.index_documents(["data/raw/agreement.pdf"])

# Query
results = pipeline.query("tariff elimination", top_k=5)

# Compare strategies
comparison = pipeline.compare_strategies("dispute resolution")
print(comparison)
```

## Web Interface

### Starting the Web UI

```bash
# Start the web UI
uv run eco-policy-agent-web
# OR
make run-web

# Open http://localhost:8501
```

### Web UI Features

- **Search Interface**: Query your documents with a clean UI
- **Query History**: View your last 50 queries
- **Export Results**: Download results as JSON, CSV, or TXT
- **Performance Metrics**: View query statistics
- **Configuration**: Adjust search parameters

### Using the Web UI

1. **Enter Query**: Type your question in the search box
2. **Adjust Parameters**:
   - Number of results (top_k)
   - Search method (vector, BM25, hybrid)
   - Alpha for hybrid search
3. **View Results**: Results are displayed with scores and metadata
4. **Export**: Click export to download results

## REST API

### Starting the API Server

```bash
# Install API dependencies
uv sync --extra api

# Start the API server
uv run eco-policy-agent-api
# OR
make run-api

# API available at http://localhost:8000
# API docs at http://localhost:8000/docs
```

### API Endpoints

#### Query Documents

```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "tariff elimination",
    "top_k": 5,
    "search_method": "hybrid"
  }'
```

#### Index Documents

```bash
curl -X POST http://localhost:8000/api/v1/index \
  -H "Content-Type: application/json" \
  -d '{
    "file_paths": ["data/raw/document.pdf"],
    "chunking_strategy": "recursive"
  }'
```

#### System Status

```bash
curl http://localhost:8000/api/v1/status
```

#### Health Check

```bash
curl http://localhost:8000/health
```

### Using the Python Client

```python
from examples.api_client_example import EcoPolicyAgentClient

# Initialize client
client = EcoPolicyAgentClient("http://localhost:8000")

# Query
results = client.query("tariff elimination", top_k=5)

# Index
client.index(["data/raw/document.pdf"])

# Status
status = client.status()
print(f"Documents: {status['documents_indexed']}")
```

## Common Workflows

### Workflow 1: Analyze a Trade Agreement

```bash
# 1. Place documents
cp trade_agreement.pdf data/raw/

# 2. Index
uv run eco-policy-agent index data/raw/trade_agreement.pdf

# 3. Query interactively
uv run eco-policy-agent interactive

# Try queries like:
# - "What are the tariff elimination provisions?"
# - "How are disputes resolved?"
# - "What are the rules of origin?"
```

### Workflow 2: Batch Query Multiple Documents

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Initialize
pipeline = EnhancedRAGPipeline(use_cache=True)

# Index multiple documents
documents = [
    "data/raw/agreement1.pdf",
    "data/raw/agreement2.pdf",
    "data/raw/policy.pdf",
]
pipeline.index_documents(documents)

# Batch queries
queries = [
    "tariff elimination schedule",
    "dispute resolution mechanism",
    "intellectual property protection",
]

for query in queries:
    results = pipeline.query(query, top_k=5)
    print(f"\nQuery: {query}")
    print(f"Results: {len(results)}")
```

### Workflow 3: Compare Search Methods

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline()
pipeline.index_documents(["data/raw/document.pdf"])

# Compare methods
methods = ["vector", "bm25", "hybrid"]
query = "data protection requirements"

for method in methods:
    results = pipeline.query(query, search_method=method, top_k=5)
    print(f"\n{method.upper()}:")
    for i, r in enumerate(results, 1):
        print(f"  {i}. [{r['score']:.3f}] {r['content'][:80]}...")
```

### Workflow 4: Export and Analyze Results

```python
import json
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline()
pipeline.index_documents(["data/raw/document.pdf"])

# Query and export
results = pipeline.query("tariff provisions", top_k=10)

# Export to JSON
with open("results.json", "w") as f:
    json.dump(results, f, indent=2)

# Export to CSV
import csv
with open("results.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=["score", "content", "source"])
    writer.writeheader()
    for r in results:
        writer.writerow({
            "score": r["score"],
            "content": r["content"],
            "source": r["metadata"].get("source", ""),
        })
```

## Next Steps

### Learn More

- **[User Guide](USER_GUIDE.md)** - Complete usage documentation
- **[API Reference](API_REFERENCE.md)** - REST API documentation
- **[API Documentation](API.md)** - Python API reference
- **[Architecture](ARCHITECTURE.md)** - System design details
- **[Enhancements](ENHANCEMENTS.md)** - Advanced features guide

### Examples

- **[Tutorial Notebook](../notebooks/complete_tutorial.ipynb)** - Interactive tutorial
- **[Examples](../examples/)** - Code examples and clients
- **[API Clients](../examples/README.md)** - Python, JavaScript, cURL examples

### Development

- **[Development Guide](DEVELOPMENT.md)** - Contributor guide
- **[Contributing](../CONTRIBUTING.md)** - Contribution guidelines
- **[Deployment Guide](DEPLOYMENT.md)** - Production deployment

### Testing

```bash
# Run tests
make test
# OR
uv run pytest tests/ -v

# Run with coverage
make test-coverage
# OR
uv run pytest tests/ --cov=src/eco_policy_agent --cov-report=html
```

### Monitoring

```bash
# Check environment
make check-env
# OR
python scripts/check_environment.py

# Performance testing
make perf-test FILE=data/raw/sample.txt
# OR
python scripts/performance_test.py data/raw/sample.txt

# Backup data
make backup
```

## Troubleshooting

### Installation Issues

**Problem**: `uv: command not found`
```bash
# Solution: Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Problem**: Python version too old
```bash
# Solution: Install Python 3.12+
# Using pyenv:
pyenv install 3.12
pyenv global 3.12

# Or download from python.org
```

### Indexing Issues

**Problem**: "No documents found"
```bash
# Solution: Check documents are in correct location
ls data/raw/

# Or specify path explicitly
uv run eco-policy-agent index -i /path/to/document.pdf
```

**Problem**: Indexing is slow
```bash
# Solution: Use smaller chunk size or simpler strategy
uv run eco-policy-agent index --chunking-strategy fixed_size --chunk-size 500
```

### Query Issues

**Problem**: No results returned
```bash
# Solution: Try different search method or alpha
uv run eco-policy-agent query "your query" --search-method bm25

# Solution: Check documents are indexed
uv run eco-policy-agent stats
```

**Problem**: Results not relevant
```bash
# Solution: Adjust alpha for hybrid search
# For specific terms (names, numbers):
uv run eco-policy-agent query "Article 15" --alpha 0.3

# For concepts and themes:
uv run eco-policy-agent query "trade liberalization" --alpha 0.7
```

### API Issues

**Problem**: API server won't start
```bash
# Solution: Install API dependencies
uv sync --extra api
```

**Problem**: Connection refused
```bash
# Solution: Check if server is running
curl http://localhost:8000/health

# Solution: Check port is not in use
lsof -i :8000
```

### Getting Help

If you're still stuck:

1. **[SUPPORT.md](../SUPPORT.md)** - Common issues and solutions
2. **[GitHub Issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)** - Bug reports
3. **[Discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions)** - Questions

## Summary

You're now ready to use Eco-Policy-Agent! Here's a quick recap:

**Installation**:
```bash
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent
make setup
```

**Basic Usage**:
```bash
# Index
uv run eco-policy-agent index data/raw/

# Query
uv run eco-policy-agent query "your question"

# Web UI
uv run eco-policy-agent-web
```

**REST API**:
```bash
uv run eco-policy-agent-api
curl http://localhost:8000/health
```

Happy querying! 🎉
