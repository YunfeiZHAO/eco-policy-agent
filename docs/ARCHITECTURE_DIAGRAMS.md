# Architecture Diagrams

Visual representations of the eco-policy-agent system architecture.

## Table of Contents

- [System Overview](#system-overview)
- [Data Flow](#data-flow)
- [Component Architecture](#component-architecture)
- [Deployment Architecture](#deployment-architecture)
- [Class Hierarchy](#class-hierarchy)

---

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     Eco-Policy-Agent RAG System                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌─────────────┐    ┌──────────────┐    ┌─────────────────┐   │
│  │   User      │───▶│  Interface   │───▶│   RAG Pipeline   │   │
│  │  Interface  │    │   Layer      │    │                 │   │
│  └─────────────┘    └──────────────┘    └────────┬────────┘   │
│                                                      │             │
│                                                      ▼             │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                     Core Components                         ││
│  ├─────────────────────────────────────────────────────────────┤│
│  │  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐  ││
│  │  │  Document   │  │   Chunking   │  │    Embeddings    │  ││
│  │  │   Parser    │─▶│   Strategy   │─▶│      Model       │  ││
│  │  └─────────────┘  └──────────────┘  └────────┬─────────┘  ││
│  │                                                │            ││
│  │                                                ▼            ││
│  │  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐  ││
│  │  │ Vector Store│◀─│   Hybrid     │◀─│   Query Expand   │  ││
│  │  │ (ChromaDB)  │  │   Search     │  │                  │  ││
│  │  └─────────────┘  └──────────────┘  └──────────────────┘  ││
│  │       │                  │                                 ││
│  │       │                  ▼                                 ││
│  │       │          ┌──────────────┐                         ││
│  │       │          │   Reranker   │                         ││
│  │       │          └──────────────┘                         ││
│  │       │                  │                                 ││
│  │       └──────────────────┼─────────────────┐               ││
│  │                          │                 │               ││
│  │                          ▼                 ▼               ││
│  │                  ┌─────────────┐  ┌──────────────┐       ││
│  │                  │    Cache    │  │   Monitor    │       ││
│  │                  │             │  │   & Metrics  │       ││
│  │                  └─────────────┘  └──────────────┘       ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## Data Flow

### Indexing Flow

```
┌──────────┐
│   PDF    │
│ Document │
└────┬─────┘
     │
     ▼
┌─────────────┐
│  PDF Parser │◀───── Detect Structure
│             │       (Sections, Headers)
└────┬────────┘
     │
     ▼ Parsed Document
┌─────────────┐
│  Chunker    │◀───── Strategy:
│             │       - Hierarchical
└────┬────────┘       - Fixed Size
     │                 - Semantic
     ▼ Chunks
┌─────────────┐
│  Embedding  │◀───── Model:
│   Model     │       - all-MiniLM-L6-v2
└────┬────────┘       - E5-large-v2
     │                 - BGE-large
     ▼ Embeddings
     │
     ├─────────────┐
     │             │
     ▼             ▼
┌──────────┐  ┌──────────┐
│ Vector   │  │  BM25    │
│  Store   │  │  Index   │
└────┬─────┘  └────┬─────┘
     │             │
     └──────┬──────┘
            │
            ▼
       ┌──────────┐
       │ Hybrid   │
       │ Searcher │
       └──────────┘
```

### Query Flow

```
┌──────────┐
│  Query   │
└────┬─────┘
     │
     ▼
┌─────────────────┐
│   Validator     │◀───── Check:
│                 │       - Length
└────┬────────────┘       - Malicious content
     │                    - Type
     ▼
┌─────────────────┐     ┌──────────────┐
│ Query Expansion │────▶│ Cache Check  │
└────┬────────────┘     └──────┬───────┘
     │                         │
     │                    Hit? ├──Yes──▶ Return Cached
     │                         │
     │ No                      │
     ▼                         │
┌─────────────────┐            │
│  Hybrid Search  │            │
│                 │            │
└────┬────────────┘            │
     │                         │
     ├────────────┬────────────┘
     │            │
     ▼            ▼
┌─────────┐  ┌─────────┐
│ Vector  │  │  BM25   │
│ Search  │  │  Search │
└────┬────┘  └────┬────┘
     │            │
     └────┬───────┘
          │
          ▼
    ┌─────────┐
    │  Merge  │
    └────┬────┘
         │
         ▼
    ┌─────────┐
    │Reranker │◀───── Improve relevance
    └────┬────┘
         │
         ├────────────┐
         │            │
         ▼            ▼
    ┌─────────┐  ┌──────────┐
    │ Results │  │   Cache  │
    └────┬────┘  └────┬─────┘
         │            │
         ▼            ▼
      ┌─────────────────┐
      │   Return        │
      └─────────────────┘
```

---

## Component Architecture

### Layer Architecture

```
┌────────────────────────────────────────────────────────────┐
│                    Presentation Layer                      │
├────────────────────────────────────────────────────────────┤
│  CLI  │  Web UI  │  REST API  │  Python API                │
└──────────────────────┬─────────────────────────────────────┘
                       │
┌──────────────────────┴─────────────────────────────────────┐
│                    Application Layer                       │
├────────────────────────────────────────────────────────────┤
│  RAG Pipeline  │  Enhanced Pipeline  │  Agent Integration  │
└──────────────────────┬─────────────────────────────────────┘
                       │
┌──────────────────────┴─────────────────────────────────────┐
│                      Domain Layer                          │
├────────────────────────────────────────────────────────────┤
│  Parsing  │  Chunking  │  Search  │  Caching  │  Eval     │
└──────────────────────┬─────────────────────────────────────┘
                       │
┌──────────────────────┴─────────────────────────────────────┐
│                   Infrastructure Layer                     │
├────────────────────────────────────────────────────────────┤
│  Vector DB  │  Embeddings  │  Logging  │  Monitoring       │
└────────────────────────────────────────────────────────────┘
```

### Module Dependencies

```
                    ┌──────────────┐
                    │   pipeline   │
                    └──────┬───────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
        ▼                  ▼                  ▼
┌───────────────┐  ┌──────────────┐  ┌──────────────┐
│  pdf_parser   │  │   chunker    │  │  embeddings  │
└───────────────┘  └──────┬───────┘  └──────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
        ▼                  ▼                  ▼
┌───────────────┐  ┌──────────────┐  ┌──────────────┐
│ vector_store  │  │    bm25      │  │ hybrid_search│
└───────┬───────┘  └──────────────┘  └──────┬───────┘
        │                                  │
        └──────────────┬───────────────────┘
                       │
                       ▼
              ┌──────────────┐
              │  enhanced_   │
              │   pipeline   │
              └──────┬───────┘
                     │
    ┌────────────────┼────────────────┐
    │                │                │
    ▼                ▼                ▼
┌────────┐    ┌──────────┐    ┌──────────┐
│ cache  │    │ reranker │    │ query_   │
│        │    │          │    │ expand   │
└────────┘    └──────────┘    └──────────┘
```

---

## Deployment Architecture

### Development Deployment

```
┌─────────────────────────────────────────┐
│           Developer Machine             │
├─────────────────────────────────────────┤
│                                         │
│  ┌──────────┐    ┌──────────────────┐  │
│  │   Code   │───▶│  Python Env      │  │
│  │          │    │  (uv/pip)        │  │
│  └──────────┘    └────────┬─────────┘  │
│                           │             │
│                           ▼             │
│  ┌──────────────────────────────────┐  │
│  │  Local ChromaDB                  │  │
│  │  data/chroma_db/                 │  │
│  └──────────────────────────────────┘  │
│                           │             │
│                           ▼             │
│  ┌──────────────────────────────────┐  │
│  │  CLI / Python Script             │  │
│  └──────────────────────────────────┘  │
│                                         │
└─────────────────────────────────────────┘
```

### Production Deployment (Docker)

```
┌────────────────────────────────────────────────────┐
│                   Docker Host                      │
├────────────────────────────────────────────────────┤
│                                                    │
│  ┌──────────────────────────────────────────────┐ │
│  │           Docker Network                      │ │
│  ├──────────────────────────────────────────────┤ │
│  │                                                │ │
│  │  ┌─────────────┐    ┌──────────────────┐     │ │
│  │  │   Web App   │    │   FastAPI        │     │ │
│  │  │ (Streamlit) │    │   REST API       │     │ │
│  │  │   :8501     │    │   :8000          │     │ │
│  │  └──────┬──────┘    └──────┬───────────┘     │ │
│  │         │                  │                 │ │
│  │         └──────────┬───────┘                 │ │
│  │                    │                         │ │
│  │                    ▼                         │ │
│  │  ┌─────────────────────────────────────┐    │ │
│  │  │      RAG Application                │    │ │
│  │  └──────────────┬──────────────────────┘    │ │
│  │                 │                            │ │
│  │                 ▼                            │ │
│  │  ┌─────────────────────────────────────┐    │ │
│  │  │      ChromaDB Volume                │    │ │
│  │  │      /data/chroma_db                │    │ │
│  │  └─────────────────────────────────────┘    │ │
│  │                                                │ │
│  └──────────────────────────────────────────────┘ │
│                                                    │
│  ┌──────────────────────────────────────────────┐ │
│  │         Nginx Reverse Proxy :80/443          │ │
│  └──────────────────────────────────────────────┘ │
│                                                    │
└────────────────────────────────────────────────────┘
```

### Production Deployment (Kubernetes)

```
┌──────────────────────────────────────────────────────────┐
│                   Kubernetes Cluster                     │
├──────────────────────────────────────────────────────────┤
│                                                           │
│  ┌────────────────────────────────────────────────────┐  │
│  │                  Namespace: eco-policy             │  │
│  ├────────────────────────────────────────────────────┤  │
│  │                                                      │  │
│  │  ┌──────────────┐  ┌──────────────┐               │  │
│  │  │ Deployment:  │  │ Deployment:  │               │  │
│  │  │   web-app    │  │    api       │               │  │
│  │  │  Replicas: 3 │  │  Replicas: 3 │               │  │
│  │  └──────┬───────┘  └──────┬───────┘               │  │
│  │         │                   │                       │  │
│  │         └─────────┬─────────┘                       │  │
│  │                   │                                 │  │
│  │                   ▼                                 │  │
│  │         ┌───────────────┐                          │  │
│  │         │ Service: api  │                          │  │
│  │         │    ClusterIP  │                          │  │
│  │         └───────┬───────┘                          │  │
│  │                 │                                  │  │
│  │                 ▼                                  │  │
│  │         ┌───────────────┐                          │  │
│  │         │ Ingress: main │                          │  │
│  │         │    Host: api  │                          │  │
│  │         └───────┬───────┘                          │  │
│  │                  │                                  │  │
│  └──────────────────┼──────────────────────────────────┘  │
│                     │                                      │
│  ┌──────────────────┴──────────────────────────────────┐  │
│  │              StatefulSet: chromadb                  │  │
│  │              Replicas: 1                            │  │
│  │              PVC: chroma-data                       │  │
│  └─────────────────────────────────────────────────────┘  │
│                                                           │
└───────────────────────────────────────────────────────────┘
```

---

## Class Hierarchy

### Core Classes

```
BaseException
    └── EcoPolicyAgentError
            ├── DocumentParsingError
            ├── ChunkingError
            ├── EmbeddingError
            ├── VectorStoreError
            ├── SearchError
            ├── ConfigurationError
            ├── AgentError
            ├── CacheError
            ├── APIError
            ├── FileNotFoundError
            ├── ModelNotAvailableError
            ├── IndexNotFoundError
            ├── QueryTimeoutError
            ├── InvalidQueryError
            └── ResourceExhaustedError

RAGPipeline
    ├── __init__()
    ├── index_documents()
    ├── query()
    ├── get_context()
    └── get_stats()

EnhancedRAGPipeline(RAGPipeline)
    ├── __init__()
    ├── query()  # Extended with caching, expansion, reranking
    └── Advanced features:
        ├── cache
        ├── query_expander
        └── reranker
```

### Component Classes

```
Parsing
    └── PDFParser
            ├── parse()
            └── _extract_sections_from_page()

Chunking
    └── DocumentChunker
            ├── chunk_document()
            ├── _hierarchical_chunk()
            ├── _fixed_size_chunk()
            └── _semantic_chunk()

Search
    ├── VectorStore
    │       ├── query()
    │       ├── add_chunks()
    │       └── count()
    │
    ├── BM25Search
    │       ├── search()
    │       └── index_documents()
    │
    └── HybridSearcher
            ├── search()
            └── _merge_results()

Caching
    ├── ResultCache
    │       ├── get()
    │       ├── set()
    │       └── clear()
    │
    └── SemanticCache(ResultCache)
            ├── get()  # With semantic fallback
            └── _find_similar_cached_results()

Evaluation
    └── RAGEvaluator
            ├── evaluate_retrieval()
            ├── evaluate_latency()
            ├── evaluate_cache_effectiveness()
            └── generate_report()
```

---

## Data Model

### Document Flow

```
PDF Document
    │
    ▼
ParsedDocument
    ├── source_path: str
    ├── title: str
    ├── sections: List[DocumentSection]
    ├── full_text: str
    └── metadata: Dict
        │
        ▼
DocumentChunk
    ├── chunk_id: str
    ├── content: str
    ├── metadata: Dict
    │   ├── source: str
    │   ├── page_num: int
    │   ├── section_title: str
    │   ├── section_level: int
    │   └── chunk_type: str
    └── embedding: Optional[np.ndarray]
        │
        ▼
SearchResult
    ├── id: str
    ├── content: str
    ├── metadata: Dict
    ├── score: float
    └── explanation: Optional[str]
```

### Query Flow

```
User Query
    │
    ▼
Validated Query
    ├── query: str (sanitized)
    ├── top_k: int (validated)
    ├── method: str (validated)
    └── alpha: Optional[float] (validated)
        │
        ▼
Expanded Queries (if enabled)
    ├── original: str
    ├── expanded: List[str]
    └── all_queries: List[str]
        │
        ▼
Search Results
    ├── vector_results: List[SearchResult]
    ├── keyword_results: List[SearchResult]
    └── merged_results: List[SearchResult]
        │
        ▼
Reranked Results (if enabled)
    ├── results: List[SearchResult]
    └── reranked_scores: List[float]
        │
        ▼
Final Output
    ├── results: List[SearchResult]
    ├── cached: bool
    └── metadata: Dict
        ├── query_time: float
        ├── cache_hit: bool
        └── expansion_used: bool
```

---

## Technology Stack

```
┌─────────────────────────────────────────────────────────┐
│                   Application Layer                      │
├─────────────────────────────────────────────────────────┤
│  Python 3.12+  │  FastAPI  │  Streamlit  │  Click      │
└─────────────────────────────────────────────────────────┘
                          │
┌─────────────────────────┴─────────────────────────────┐
│                   Core Libraries                      │
├─────────────────────────────────────────────────────┤
│  ChromaDB  │  sentence-transformers  │  pypdf       │
│  NumPy     │  rank-bm25              │  CamelAI     │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────┴───────────────────────────────┐
│                Infrastructure                       │
├─────────────────────────────────────────────────────┤
│  Docker  │  Kubernetes  │  Prometheus  │  Grafana  │
└─────────────────────────────────────────────────────┘
```

---

## Security Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Security Layers                        │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Input Validation Layer                          │  │
│  │  - Query sanitization                            │  │
│  │  - Path traversal protection                     │  │
│  │  - Parameter validation                          │  │
│  │  - Metadata sanitization                         │  │
│  └──────────────────────────────────────────────────┘  │
│                        │                               │
│                        ▼                               │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Application Security                            │  │
│  │  - Error handling (no sensitive data leakage)    │  │
│  │  - Resource limits (timeout, max size)          │  │
│  │  - Secure defaults                               │  │
│  └──────────────────────────────────────────────────┘  │
│                        │                               │
│                        ▼                               │
│  ┌──────────────────────────────────────────────────┐  │
│  │  Data Security                                   │  │
│  │  - No credentials in logs                        │  │
│  │  - Sensitive key filtering                       │  │
│  │  - Local-first (data stays local)                │  │
│  └──────────────────────────────────────────────────┘  │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

---

## Performance Optimization

```
┌─────────────────────────────────────────────────────────┐
│            Performance Optimization Layers              │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  Level 1: Caching                                       │
│  ├─ Exact match cache                                   │
│  ├─ Semantic similarity cache                           │
│  └─ Configurable TTL                                    │
│                                                          │
│  Level 2: Query Optimization                            │
│  ├─ Query expansion (coverage)                          │
│  ├─ Multi-query (recall)                                │
│  └─ Reranking (precision)                               │
│                                                          │
│  Level 3: Search Strategy                               │
│  ├─ Hybrid search (balance)                             │
│  ├─ Vector-only (semantic)                              │
│  └─ Keyword-only (exact)                                │
│                                                          │
│  Level 4: Chunking Strategy                             │
│  ├─ Hierarchical (structure)                            │
│  ├─ Fixed size (speed)                                  │
│  └─ Semantic (coherence)                                │
│                                                          │
└─────────────────────────────────────────────────────────┘
```
