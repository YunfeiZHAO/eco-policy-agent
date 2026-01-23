# Development Guide

This guide is for developers who want to contribute to or extend the eco-policy-agent project.

## Table of Contents

1. [Project Structure](#project-structure)
2. [Architecture Overview](#architecture-overview)
3. [Development Setup](#development-setup)
4. [Key Components](#key-components)
5. [Adding New Features](#adding-new-features)
6. [Testing Strategy](#testing-strategy)
7. [Performance Considerations](#performance-considerations)
8. [Debugging Tips](#debugging-tips)
9. [Common Patterns](#common-patterns)

---

## Project Structure

```
eco-policy-agent/
├── src/eco_policy_agent/
│   ├── rag/                      # RAG system components
│   │   ├── pipeline.py           # Main RAG pipeline
│   │   ├── enhanced_pipeline.py  # Enhanced pipeline with advanced features
│   │   ├── chunker.py            # Document chunking strategies
│   │   ├── embeddings.py         # Embedding model wrapper
│   │   ├── vector_store.py       # ChromaDB wrapper
│   │   ├── bm25.py               # BM25 keyword search
│   │   ├── hybrid_search.py      # Hybrid vector + BM25
│   │   ├── query_expansion.py    # Query expansion
│   │   ├── reranker.py           # Result reranking
│   │   ├── cache.py              # Query caching
│   │   ├── filters.py            # Metadata filters
│   │   ├── evaluation.py         # Evaluation metrics
│   │   └── presets.py            # Configuration presets
│   ├── agents/                   # CamelAI agents
│   │   └── policy_agent.py       # Policy document agent
│   ├── utils/                    # Utilities
│   │   └── pdf_parser.py         # PDF parsing
│   ├── config/                   # Configuration
│   │   └── logging.py            # Logging setup
│   ├── exceptions.py             # Custom exceptions
│   ├── cli.py                    # Command-line interface
│   └── web_app.py                # Streamlit web UI
├── tests/                        # Tests
│   ├── test_rag_system.py
│   ├── test_basic_functionality.py
│   ├── test_evaluation.py
│   ├── test_integration_sample_data.py
│   ├── run_tests.py
│   └── benchmark.py
├── docs/                         # Documentation
├── data/                         # Data directory
├── .github/workflows/            # CI/CD workflows
├── Dockerfile                    # Multi-stage Docker build
├── docker-compose.yml            # Docker Compose configuration
├── pyproject.toml                # Project configuration
└── README.md                     # Project overview
```

---

## Architecture Overview

### RAG Pipeline Flow

```
┌─────────────────────────────────────────────────────────────┐
│                      Document Input                          │
│                    (PDF files)                               │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                     PDF Parser                               │
│  - Extract text from PDFs                                    │
│  - Detect document structure (sections, etc.)               │
│  - Return ParsedDocument                                     │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                      Chunker                                 │
│  - Split document into chunks                                │
│  - Strategies: hierarchical, fixed-size, semantic           │
│  - Preserve metadata                                         │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                    Embeddings                                │
│  - Generate vector representations                           │
│  - Using sentence-transformers                               │
│  - Local models (privacy-focused)                            │
└────────────────────────────┬────────────────────────────────┘
                             │
                ┌────────────┴────────────┐
                │                         │
                ▼                         ▼
┌───────────────────────┐   ┌───────────────────────┐
│    Vector Store       │   │     BM25 Index        │
│    (ChromaDB)          │   │    (In-memory)        │
│  - Semantic search     │   │  - Keyword search     │
│  - Persistent storage │   │  - Fast lookup        │
└───────────┬───────────┘   └───────────┬───────────┘
            │                           │
            └──────────────┬────────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │    Hybrid Searcher    │
                │  - Combine results    │
                │  - Weighted scores    │
                │  - Configurable α     │
                └───────────┬──────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │   Enhanced Features   │
                │  (Optional)           │
                │ - Query expansion     │
                │ - Multi-query         │
                │ - Reranking           │
                │ - Caching             │
                └───────────┬──────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │      Results          │
                │  - Ranked chunks      │
                │  - With metadata      │
                │  - Relevance scores   │
                └──────────────────────┘
```

---

## Development Setup

### 1. Clone and Install

```bash
# Clone repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install uv (if needed)
pip install uv

# Install dependencies
uv sync --dev

# Install pre-commit hooks
pre-commit install
```

### 2. Configure Environment

```bash
# Create .env file
cat > .env << EOF
# OpenAI API (for GPT models)
OPENAI_API_KEY=your-key-here

# Zhipu API (for GLM models)
ZHIPU_API_KEY=your-key-here

# Log level
LOG_LEVEL=INFO
EOF
```

### 3. Verify Setup

```bash
# Run tests
uv run pytest tests/ -v

# Run linting
uv run ruff check .
uv run ruff format --check .

# Run benchmark
uv run python tests/benchmark.py
```

---

## Key Components

### RAG Pipeline (`pipeline.py`)

**Purpose**: Main orchestration for indexing and querying.

**Key Methods**:
- `index_documents()`: Index PDF documents
- `query()`: Query for relevant documents
- `search()`: Internal search method
- `get_stats()`: Get system statistics

**Extending**: To add new indexing strategies:
1. Modify `index_documents()` method
2. Add new chunking strategy to `ChunkingStrategy` enum
3. Update chunker to support new strategy

### Chunker (`chunker.py`)

**Purpose**: Split documents into searchable chunks.

**Strategies**:
- `HIERARCHICAL`: Preserves document structure
- `FIXED_SIZE`: Fixed-size chunks with overlap
- `SEMANTIC`: Sentence/paragraph boundaries
- `HYBRID`: Combines hierarchical + semantic

**Extending**: To add new chunking strategy:
1. Add to `ChunkingStrategy` enum
2. Implement chunking logic in `DocumentChunker.chunk_document()`
3. Update documentation

### Vector Store (`vector_store.py`)

**Purpose**: ChromaDB wrapper for semantic search.

**Key Methods**:
- `add_documents()`: Add documents to store
- `search()`: Search by query embedding
- `delete_collection()`: Clear all data

**Extending**: To add new vector store:
1. Create new class implementing same interface
2. Add configuration option
3. Update `RAGPipeline` to support new backend

### BM25 Search (`bm25.py`)

**Purpose**: Keyword-based exact matching.

**Key Methods**:
- `index_documents()`: Build BM25 index
- `search()`: Search by query
- `get_document_frequency()`: Get term stats

**Extending**: To add new keyword search:
1. Implement interface similar to `BM25Search`
2. Add configuration option
3. Update `HybridSearcher` to support new method

### Hybrid Search (`hybrid_search.py`)

**Purpose**: Combine vector and BM25 results.

**Algorithm**:
```
final_score = α * vector_score + (1 - α) * bm25_score
```

**Extending**: To modify combination strategy:
1. Update `search()` method
2. Consider new scoring functions
3. Make configurable via parameters

---

## Adding New Features

### Example: Adding New Embedding Model

1. **Update Embeddings Module** (`embeddings.py`):

```python
class EmbeddingModel:
    SUPPORTED_MODELS = [
        "all-MiniLM-L6-v2",
        "all-mpnet-base-v2",
        "your-new-model",  # Add here
    ]
```

2. **Add Model-Specific Logic** (if needed):

```python
def embed_text(self, text: str) -> List[float]:
    if self.model_name == "your-new-model":
        # Custom logic
        return self._embed_custom(text)
    return self.model.encode(text)
```

3. **Update Documentation**:
- Add to API docs
- Update README with model details
- Document model characteristics

### Example: Adding New Chunking Strategy

1. **Update Enum** (`chunker.py`):

```python
class ChunkingStrategy(str, Enum):
    HIERARCHICAL = "hierarchical"
    FIXED_SIZE = "fixed_size"
    SEMANTIC = "semantic"
    YOUR_STRATEGY = "your_strategy"  # Add here
```

2. **Implement Strategy** (`chunker.py`):

```python
def chunk_document(self, document: ParsedDocument) -> List[DocumentChunk]:
    if self.strategy == ChunkingStrategy.YOUR_STRATEGY:
        return self._your_strategy_chunk(document)
    # ... existing strategies
```

3. **Add Tests**:

```python
def test_your_strategy_chunking():
    chunker = DocumentChunker(strategy=ChunkingStrategy.YOUR_STRATEGY)
    chunks = chunker.chunk_document(sample_doc)
    assert len(chunks) > 0
```

### Example: Adding New Search Method

1. **Create New Search Class**:

```python
class YourSearchMethod:
    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def index_documents(self, documents: List[Dict]):
        # Indexing logic
        pass

    def search(self, query: str, top_k: int) -> List[Dict]:
        # Search logic
        pass
```

2. **Integrate with Pipeline**:

```python
class RAGPipeline:
    def __init__(
        self,
        search_method: str = "hybrid",  # Add option
    ):
        if search_method == "your_method":
            self.searcher = YourSearchMethod(config)
        # ... existing options
```

---

## Testing Strategy

### Unit Tests

Test individual components in isolation:

```python
# tests/test_chunker.py
def test_hierarchical_chunking():
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL)
    chunks = chunker.chunk_document(sample_document)
    assert len(chunks) > 0
    assert all(c.content for c in chunks)
```

### Integration Tests

Test components working together:

```python
# tests/test_integration.py
def test_end_to_end_search():
    pipeline = RAGPipeline()
    pipeline.index_documents([test_pdf])
    results = pipeline.query("test query")
    assert len(results) > 0
```

### Performance Tests

Use benchmarking suite:

```bash
uv run python tests/benchmark.py data/test.pdf
```

### Test Coverage

```bash
# Generate coverage report
pytest tests/ --cov=src/eco_policy_agent --cov-report=html

# View report
open htmlcov/index.html
```

---

## Performance Considerations

### Indexing Performance

**Bottlenecks**:
- PDF parsing: ~100-200ms per page
- Embedding generation: ~50-100ms per chunk
- Vector store writes: ~10-50ms per chunk

**Optimization Strategies**:
1. Batch embedding generation
2. Parallel PDF parsing
3. Lazy model loading

### Query Performance

**Bottlenecks**:
- Vector search: ~50-100ms
- BM25 search: ~10-50ms
- Result combination: ~5-10ms

**Optimization Strategies**:
1. Semantic caching (10-100x speedup)
2. Result pagination
3. Limit chunk count

### Memory Usage

**Typical Usage**:
- Embedding model: ~80-420MB
- Vector store: ~75-300KB per document
- BM25 index: ~5-20MB per document
- Cache: ~50-200MB for 1000 queries

**Optimization Strategies**:
1. Use smaller embedding models
2. Limit cache size
3. Clear unused collections

---

## Debugging Tips

### Enable Debug Logging

```python
from eco_policy_agent.config import setup_logging

setup_logging(level="DEBUG")
```

### Check Pipeline State

```python
stats = pipeline.get_stats()
print(stats)
```

### Test Individual Components

```python
# Test chunker
from eco_policy_agent.rag.chunker import DocumentChunker
chunker = DocumentChunker()
chunks = chunker.chunk_document(doc)
print(f"Created {len(chunks)} chunks")

# Test embeddings
from eco_policy_agent.rag.embeddings import EmbeddingModel
emb = EmbeddingModel()
vector = emb.embed_text("test text")
print(f"Vector size: {len(vector)}")

# Test search
from eco_policy_agent.rag.bm25 import BM25Search
bm25 = BM25Search()
bm25.index_documents(docs)
results = bm25.search("test query")
print(f"Found {len(results)} results")
```

### Common Issues

**Issue**: No documents indexed
```python
# Check
if pipeline.vector_store.count() == 0:
    print("No documents! Need to index first.")
```

**Issue**: Poor search results
```python
# Try different alpha
pipeline.hybrid_searcher.set_alpha(0.3)  # More keyword
pipeline.hybrid_searcher.set_alpha(0.7)  # More semantic

# Try different method
results = pipeline.search(query, method="bm25")
```

**Issue**: Slow queries
```python
# Enable cache
pipeline = EnhancedRAGPipeline(use_cache=True)

# Reduce top_k
results = pipeline.search(query, top_k=3)
```

---

## Common Patterns

### Pipeline Initialization

```python
# Basic
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
)

# Enhanced
pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_reranking=True,
    use_cache=True,
)
```

### Error Handling

```python
from eco_policy_agent.exceptions import SearchError

try:
    results = pipeline.search(query)
except SearchError as e:
    logger.error(f"Search failed: {e}")
    # Handle error
```

### Logging

```python
from eco_policy_agent.config import get_logger

logger = get_logger(__name__)
logger.info("Processing document")
logger.debug(f"Created {len(chunks)} chunks")
```

### Configuration

```python
# Use presets
from eco_policy_agent.rag.presets import get_preset

config = get_preset("quality")
pipeline = EnhancedRAGPipeline(**config)
```

---

## Resources

### Internal Documentation
- [Architecture](ARCHITECTURE.md)
- [API Reference](API.md)
- [User Guide](USER_GUIDE.md)
- [Enhancements](ENHANCEMENTS.md)

### External Resources
- [CamelAI Docs](https://docs.camel-ai.org/)
- [ChromaDB Docs](https://docs.trychroma.com/)
- [sentence-transformers](https://www.sbert.net/)
- [Streamlit Docs](https://docs.streamlit.io/)

### Getting Help
- GitHub Issues: https://github.com/YunfeiZHAO/eco-policy-agent/issues
- GitHub Discussions: https://github.com/YunfeiZHAO/eco-policy-agent/discussions
