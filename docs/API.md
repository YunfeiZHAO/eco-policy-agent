# API Documentation

This document provides detailed API documentation for the eco-policy-agent RAG system.

## Table of Contents

- [Basic Pipeline API](#basic-pipeline-api)
- [Enhanced Pipeline API](#enhanced-pipeline-api)
- [Component APIs](#component-apis)
- [Agent API](#agent-api)
- [CLI API](#cli-api)
- [Web API](#web-api)

---

## Basic Pipeline API

### RAGPipeline

Main pipeline for document indexing and retrieval.

```python
from eco_policy_agent.rag.pipeline import RAGPipeline, ChunkingStrategy

# Initialize pipeline
pipeline = RAGPipeline(
    embedding_model: str = "all-MiniLM-L6-v2",
    vector_db_path: str = "data/chroma_db",
    collection_name: str = "policy_documents",
    chunking_strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    hybrid_alpha: float = 0.5,
)
```

#### Methods

##### index_documents()

Index PDF documents into the RAG system.

```python
stats = pipeline.index_documents(
    pdf_paths: List[str | Path],
    force_reindex: bool = False,
) -> Dict[str, Any]
```

**Parameters:**
- `pdf_paths`: List of paths to PDF files
- `force_reindex`: Whether to reindex already processed documents

**Returns:**
```python
{
    "total_docs": int,      # Total documents processed
    "parsed": int,          # Successfully parsed
    "chunked": int,         # Total chunks created
    "embedded": int,        # Total embeddings generated
    "errors": List[str],    # List of error messages
}
```

**Example:**
```python
stats = pipeline.index_documents(["data/raw/agreement.pdf"])
print(f"Indexed {stats['parsed']} documents, created {stats['chunked']} chunks")
```

##### query()

Query the RAG system for relevant documents.

```python
results = pipeline.query(
    query: str,
    top_k: int = 5,
    method: str = "hybrid",
) -> List[Dict[str, Any]]
```

**Parameters:**
- `query`: Search query string
- `top_k`: Number of results to return (default: 5)
- `method`: Search method - "hybrid", "vector", or "bm25" (default: "hybrid")

**Returns:**
```python
[
    {
        "id": str,              # Chunk ID
        "content": str,         # Chunk content
        "metadata": Dict,       # Chunk metadata
        "score": float,         # Relevance score
    },
    ...
]
```

**Example:**
```python
results = pipeline.query("What are the tariff elimination provisions?", top_k=3)
for i, result in enumerate(results, 1):
    print(f"{i}. Score: {result['score']:.3f}")
    print(f"   {result['content'][:200]}...")
```

##### search()

Internal search method with direct access.

```python
results = pipeline.search(
    query: str,
    top_k: int = 5,
    method: str = "hybrid",
) -> List[Dict[str, Any]]
```

Same signature and return type as `query()`.

##### get_stats()

Get system statistics.

```python
stats = pipeline.get_stats() -> Dict[str, Any]
```

**Returns:**
```python
{
    "indexed_documents": int,
    "embedding_model": str,
    "chunking_strategy": str,
    "hybrid_alpha": float,
    "vector_store": {
        "count": int,
        "collection": str,
    },
    "bm25": {
        "indexed": bool,
        "num_documents": int,
    },
}
```

##### save_index() / load_index()

Save/load index metadata.

```python
pipeline.save_index(path: str = "data/rag_index.json") -> None
pipeline.load_index(path: str = "data/rag_index.json") -> None
```

---

## Enhanced Pipeline API

### EnhancedRAGPipeline

Advanced pipeline with query expansion, reranking, and caching.

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline(
    # Base parameters (same as RAGPipeline)
    embedding_model: str = "all-MiniLM-L6-v2",
    vector_db_path: str = "data/chroma_db",
    collection_name: str = "policy_documents",
    chunking_strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    hybrid_alpha: float = 0.5,

    # Enhanced features
    use_query_expansion: bool = False,
    use_multi_query: bool = False,
    use_reranking: bool = False,
    reranking_strategy: str = "adaptive",
    use_cache: bool = False,
    cache_type: str = "semantic",
    cache_size: int = 1000,
    cache_ttl: int = 3600,
)
```

#### Enhanced Methods

##### query()

Enhanced query with all features.

```python
results = pipeline.query(
    query: str,
    top_k: int = 5,
    method: str = "hybrid",
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]
```

**Additional Parameters:**
- `filters`: Optional metadata filters

**Filter Examples:**
```python
# Filter by source
results = pipeline.query(
    "tariff provisions",
    filters={"source": "SAFTA.pdf"}
)

# Filter by page range
results = pipeline.query(
    "dispute settlement",
    filters={"page_range": "100-200"}
)

# Filter by section
results = pipeline.query(
    "intellectual property",
    filters={"section": "Chapter 8"}
)

# Multiple filters
results = pipeline.query(
    "data protection",
    filters={
        "source": "SAFTA.pdf",
        "page_range": "50-150",
    }
)
```

##### compare_strategies()

Compare different search strategies.

```python
comparison = pipeline.compare_strategies(
    query: str,
    top_k: int = 5,
) -> Dict[str, Dict[str, Any]]
```

**Returns:**
```python
{
    "basic": {
        "results": List[Dict],
        "avg_score": float,
        "num_results": int,
    },
    "enhanced": {
        "results": List[Dict],
        "avg_score": float,
        "num_results": int,
    },
    "vector": {...},
    "bm25": {...},
}
```

**Example:**
```python
comparison = pipeline.compare_strategies("tariff elimination")
for strategy, data in comparison.items():
    print(f"{strategy}: {data['num_results']} results, avg score: {data['avg_score']:.3f}")
```

##### clear_cache()

Clear query cache.

```python
pipeline.clear_cache() -> None
```

##### get_cache_stats()

Get cache statistics.

```python
stats = pipeline.get_cache_stats() -> Dict[str, Any]
```

**Returns:**
```python
{
    "type": str,           # "exact" or "semantic"
    "size": int,           # Current cache size
    "max_size": int,       # Maximum cache size
    "hit_rate": float,     # Cache hit rate
}
```

---

## Component APIs

### DocumentChunker

Document chunking with multiple strategies.

```python
from eco_policy_agent.rag.chunker import DocumentChunker, ChunkingStrategy

chunker = DocumentChunker(
    strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
)
```

#### Strategies

```python
from eco_policy_agent.rag.chunker import ChunkingStrategy

ChunkingStrategy.HIERARCHICAL  # Preserves document structure
ChunkingStrategy.FIXED_SIZE    # Fixed-size chunks
ChunkingStrategy.SEMANTIC      # Sentence/paragraph boundaries
ChunkingStrategy.HYBRID        # Combines hierarchical + semantic
```

#### Methods

```python
chunks = chunker.chunk_document(
    document: ParsedDocument,
) -> List[DocumentChunk]
```

**DocumentChunk Structure:**
```python
{
    "content": str,           # Chunk text
    "metadata": {
        "source": str,        # Source file
        "page": int,          # Page number
        "section": str,       # Section title (if available)
        "chunk_index": int,   # Chunk index in document
    },
}
```

### VectorStore

Vector database using ChromaDB.

```python
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.rag.embeddings import EmbeddingModel

embedding_model = EmbeddingModel(model_name="all-MiniLM-L6-v2")
vector_store = VectorStore(
    collection_name: str = "policy_documents",
    persist_directory: str = "data/chroma_db",
    embedding_model: EmbeddingModel = embedding_model,
)
```

#### Methods

```python
# Add documents
vector_store.add_documents(
    documents: List[Dict[str, Any]],
) -> None

# Search
results = vector_store.search(
    query: str,
    top_k: int = 5,
    where: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]

# Delete collection
vector_store.delete_collection() -> None

# Get count
count = vector_store.count() -> int
```

### BM25Search

Keyword-based search using BM25 algorithm.

```python
from eco_policy_agent.rag.bm25 import BM25Search

bm25 = BM25Search(
    k1: float = 1.5,
    b: float = 0.75,
)
```

#### Methods

```python
# Index documents
bm25.index_documents(
    documents: List[Dict[str, Any]],
) -> None

# Search
results = bm25.search(
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]

# Get document frequency
freq = bm25.get_document_frequency(term: str) -> int

# Get term frequency
freq = bm25.get_term_frequency(doc_id: str, term: str) -> int

# Get statistics
stats = bm25.get_stats() -> Dict[str, Any]
```

### HybridSearcher

Combines vector and BM25 search.

```python
from eco_policy_agent.rag.hybrid_search import HybridSearcher

hybrid = HybridSearcher(
    vector_store: VectorStore,
    bm25_search: BM25Search,
    alpha: float = 0.5,
)
```

#### Methods

```python
# Search
results = hybrid.search(
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]

# Set alpha (weight for vector search)
hybrid.set_alpha(alpha: float) -> None

# Get alpha
alpha = hybrid.get_alpha() -> float
```

---

## Agent API

### PolicyDocumentAgent

Intelligent agent for answering questions about policy documents.

```python
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent
from camel.types import ModelType, ModelPlatformType

agent = PolicyDocumentAgent(
    rag_pipeline: RAGPipeline,
    model_type: ModelType = ModelType.GLM_4_AIR,
    model_platform: ModelPlatformType = ModelPlatformType.ZHIPU,
)
```

#### Methods

##### query()

Ask a question and get an answer.

```python
answer = agent.query(
    question: str,
    top_k: int = 3,
    max_context_length: int = 2000,
    method: str = "hybrid",
) -> str
```

**Parameters:**
- `question`: Question to ask
- `top_k`: Number of context chunks to retrieve
- `max_context_length`: Maximum context length in characters
- `method`: Search method ("hybrid", "vector", "bm25")

**Returns:** Answer as a string

**Example:**
```python
answer = agent.query("What are the dispute resolution mechanisms?")
print(answer)
```

##### explain_search()

Explain search results without generating answer.

```python
explanation = agent.explain_search(
    question: str,
    top_k: int = 5,
) -> str
```

##### compare_search_methods()

Compare different search methods.

```python
comparison = agent.compare_search_methods(
    question: str,
    top_k: int = 5,
) -> Dict[str, Dict[str, Any]]
```

##### set_hybrid_alpha()

Set the alpha parameter for hybrid search.

```python
agent.set_hybrid_alpha(alpha: float) -> None
```

---

## CLI API

### Command-Line Interface

```bash
# Index documents
eco-policy-agent index [OPTIONS]

# Query documents
eco-policy-agent query "Your question here" [OPTIONS]

# Interactive mode
eco-policy-agent interactive [OPTIONS]

# Show statistics
eco-policy-agent stats [OPTIONS]
```

#### Index Command

```bash
eco-policy-agent index [OPTIONS]

Options:
  -i, --input PATH [PATH...]    # Specific PDF files to index
  --chunking-strategy STRATEGY  # hierarchical, fixed_size, semantic, hybrid
  --chunk-size INT              # Target chunk size in tokens [default: 512]
  --chunk-overlap INT           # Overlap between chunks [default: 50]
  --force-reindex               # Reindex already processed documents
  --embedding-model MODEL       # Embedding model [default: all-MiniLM-L6-v2]
  --vector-db-path PATH         # Path to vector database
  --collection-name NAME        # Collection name
```

**Examples:**
```bash
# Index all PDFs in data/raw
eco-policy-agent index

# Index specific files
eco-policy-agent index -i doc1.pdf doc2.pdf

# Custom chunking
eco-policy-agent index --chunking-strategy semantic --chunk-size 1024
```

#### Query Command

```bash
eco-policy-agent query QUESTION [OPTIONS]

Options:
  --top-k INT                   # Number of results [default: 3]
  --max-context-length INT      # Max context length [default: 2000]
  --search-method METHOD        # hybrid, vector, bm25
  --model-type TYPE             # GLM_4_AIR, GPT_4O, etc.
  --model-platform PLATFORM     # ZHIPU, OPENAI
  --explain                     # Explain search instead of answer
```

**Examples:**
```bash
# Simple query
eco-policy-agent query "What are the tariff provisions?"

# Get more results
eco-policy-agent query "dispute resolution" --top-k 5

# Use specific search method
eco-policy-agent query "Article 15" --search-method bm25

# Explain search
eco-policy-agent query "data protection" --explain
```

#### Interactive Command

```bash
eco-policy-agent interactive [OPTIONS]

Options:
  --top-k INT                   # Number of results [default: 3]
  --model-type TYPE             # LLM model
  --model-platform PLATFORM     # Model platform
```

**Interactive Commands:**
- `/stats` - Show system statistics
- `/alpha <value>` - Set or view hybrid alpha
- `/compare <question>` - Compare search methods
- `/quit` - Exit

#### Stats Command

```bash
eco-policy-agent stats [OPTIONS]

Options:
  --vector-db-path PATH         # Path to vector database
  --collection-name NAME        # Collection name
  --index-metadata PATH         # Path to index metadata
```

---

## Web API

### Web UI

Launch the web interface:

```bash
# Install web dependencies
uv sync --extra web

# Launch web UI
uv run eco-policy-agent-web
```

The web UI provides:
- Query interface with real-time search
- Configurable search parameters
- Document upload and indexing
- System statistics
- Result visualization

### REST API (Future)

The following REST API endpoints are planned for future releases:

```
POST   /api/v1/index          # Index documents
POST   /api/v1/query          # Query documents
GET    /api/v1/stats          # Get statistics
DELETE /api/v1/cache          # Clear cache
GET    /api/v1/health         # Health check
```

---

## Configuration Presets

### Available Presets

```python
from eco_policy_agent.rag.presets import get_preset, PRESETS

# List all presets
print(list(PRESETS.keys()))
# ['default', 'fast', 'quality', 'semantic', 'keyword', 'legal', 'interactive', 'batch', 'research']

# Use a preset
config = get_preset("quality")
pipeline = EnhancedRAGPipeline(**config)
```

### Preset Descriptions

- **default**: Balanced performance for general use
- **fast**: Optimized for speed (cache, smaller chunks)
- **quality**: Optimized for accuracy (all features enabled)
- **semantic**: Best for conceptual queries
- **keyword**: Best for specific terms and citations
- **legal**: Optimized for legal documents
- **interactive**: Best for chat-like interface
- **batch**: Best for bulk processing
- **research**: Best for comprehensive analysis

---

## Error Handling

### Exception Hierarchy

```python
from eco_policy_agent.exceptions import (
    EcoPolicyAgentError,        # Base exception
    DocumentParsingError,       # PDF parsing errors
    ChunkingError,              # Chunking errors
    EmbeddingError,             # Embedding generation errors
    VectorStoreError,           # Vector database errors
    SearchError,                # Search errors
    ConfigurationError,         # Configuration errors
    AgentError,                 # Agent errors
    CacheError,                 # Cache errors
    APIError,                   # API errors
    FileNotFoundError,          # File not found
    ModelNotAvailableError,     # Model unavailable
    IndexNotFoundError,         # Index not found
    QueryTimeoutError,          # Query timeout
    InvalidQueryError,          # Invalid query
    ResourceExhaustedError,     # Resource exhausted
)
```

### Example Error Handling

```python
from eco_policy_agent.exceptions import DocumentParsingError, SearchError
from eco_policy_agent.rag.pipeline import RAGPipeline

pipeline = RAGPipeline()

try:
    stats = pipeline.index_documents(["document.pdf"])
except DocumentParsingError as e:
    print(f"Failed to parse document: {e}")
    if e.details:
        print(f"Details: {e.details}")
except SearchError as e:
    print(f"Search failed: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

---

## Logging

### Setup Logging

```python
from eco_policy_agent.config import setup_logging, get_logger

# Setup logging
setup_logging(
    level: str = "INFO",
    log_file: Optional[str] = "logs/app.log",
    format_type: str = "default",  # or "debug"
)

# Get logger
logger = get_logger(__name__)
logger.info("Application started")
```

### Log Levels

- **DEBUG**: Detailed diagnostic information
- **INFO**: General informational messages
- **WARNING**: Warning messages for unexpected issues
- **ERROR**: Error messages for failures
- **CRITICAL**: Critical issues that prevent operation

### Logging Context Manager

```python
from eco_policy_agent.config import LoggingContext

# Temporary debug logging
with LoggingContext(level="DEBUG"):
    # Debug logging enabled here
    some_function()

# Original logging restored
```

---

## Best Practices

### 1. Pipeline Initialization

```python
# Good: Use context managers for resources
pipeline = RAGPipeline()
try:
    results = pipeline.query("question")
finally:
    # Cleanup if needed
    pass
```

### 2. Error Handling

```python
# Good: Handle specific exceptions
try:
    stats = pipeline.index_documents(pdf_paths)
except DocumentParsingError as e:
    logger.error(f"Parsing failed: {e}")
    # Handle partial failure
else:
    logger.info(f"Successfully indexed {stats['parsed']} documents")
```

### 3. Query Optimization

```python
# Good: Use appropriate top_k and method
specific_query = "Article 15.2"
results = pipeline.query(specific_query, top_k=3, method="bm25")

conceptual_query = "what are the main objectives"
results = pipeline.query(conceptual_query, top_k=5, method="vector")
```

### 4. Caching

```python
# Good: Use enhanced pipeline with caching for repeated queries
pipeline = EnhancedRAGPipeline(use_cache=True, cache_type="semantic")

# First query (slow)
results1 = pipeline.query("tariff provisions")

# Similar query (fast - from cache)
results2 = pipeline.query("tariff elimination provisions")
```

### 5. Resource Management

```python
# Good: Clear cache when done
pipeline.clear_cache()

# Good: Check stats before operations
if pipeline.vector_store.count() == 0:
    logger.warning("No documents indexed")
```

---

## Examples

### Complete Workflow

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent

# 1. Initialize pipeline
pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_reranking=True,
    use_cache=True,
)

# 2. Index documents
stats = pipeline.index_documents(["data/raw/agreement.pdf"])
print(f"Indexed {stats['chunked']} chunks")

# 3. Initialize agent
agent = PolicyDocumentAgent(rag_pipeline=pipeline)

# 4. Query
answer = agent.query("What are the dispute resolution mechanisms?")
print(answer)
```

### Batch Processing

```python
# Process multiple queries
queries = [
    "tariff elimination",
    "dispute resolution",
    "intellectual property",
]

for query in queries:
    results = pipeline.query(query, top_k=3)
    print(f"\nQuery: {query}")
    for i, r in enumerate(results, 1):
        print(f"{i}. [{r['score']:.3f}] {r['content'][:100]}...")
```

### Custom Filters

```python
# Search with filters
results = pipeline.query(
    "data protection",
    filters={
        "source": "SAFTA.pdf",
        "page_range": "50-150",
    }
)
```

---

## Type Hints

All public APIs include type hints for better IDE support and type checking.

```python
# Enable type checking
mypy src/

# Example type-annotated code
def search_pipeline(
    pipeline: RAGPipeline,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = pipeline.query(query, top_k=top_k)
    return results
```
