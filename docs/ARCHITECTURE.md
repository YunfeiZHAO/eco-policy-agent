# Architecture Documentation

## System Architecture Overview

The eco-policy-agent is a RAG (Retrieval-Augmented Generation) system designed for querying policy documents. The architecture follows a modular, layered design that separates concerns and enables easy extension and testing.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                           CLI Interface                             │
│                      (cli.py + PolicyAgent)                         │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        RAG Pipeline Layer                            │
│  ┌─────────────────┐  ┌──────────────────────────────────────────┐ │
│  │ Basic Pipeline  │  │      Enhanced Pipeline                    │ │
│  │  (pipeline.py)  │  │   (enhanced_pipeline.py)                  │ │
│  └─────────────────┘  │  - Query Expansion                        │ │
│                       │  - Multi-Query Retrieval                  │ │
│                       │  - Reranking                              │ │
│                       │  - Semantic Caching                       │ │
│                       └──────────────────────────────────────────┘ │
└────────────────────────────┬────────────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
        ▼                    ▼                    ▼
┌───────────────┐  ┌─────────────────┐  ┌──────────────┐
│ Vector Store  │  │  BM25 Search    │  │   Chunker    │
│  (ChromaDB)   │  │  (rank-bm25)    │  │  Strategies  │
└───────────────┘  └─────────────────┘  └──────────────┘
        │                    │                    │
        └────────────────────┼────────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  PDF Parser     │
                    │ (pdf_parser.py) │
                    └─────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Raw Documents  │
                    └─────────────────┘
```

## Component Details

### 1. CLI Interface (`cli.py`)

**Purpose**: Command-line interface for user interaction

**Responsibilities**:
- Parse command-line arguments
- Route commands to appropriate pipeline methods
- Display results in user-friendly format
- Provide interactive mode for chat-like experience

**Design Decisions**:
- Uses `argparse` for argument parsing
- Supports both single-shot and interactive modes
- Provides `/stats` and `/quit` commands in interactive mode
- Color-coded output for better readability

### 2. RAG Pipeline Layer

#### Basic Pipeline (`pipeline.py`)

**Purpose**: Core RAG workflow orchestration

**Key Methods**:
- `index_documents()`: Process and store documents
- `query()`: Retrieve relevant chunks
- `search()`: Internal search method

**Design Decisions**:
- Strategy pattern for chunking (different chunking strategies)
- Factory pattern for model selection
- Composition over inheritance (uses separate components for BM25, vector store, etc.)

#### Enhanced Pipeline (`enhanced_pipeline.py`)

**Purpose**: Advanced retrieval with optimization techniques

**Enhancements**:
1. **Query Expansion**: Generates query variants to handle vocabulary mismatch
2. **Multi-Query Retrieval**: Aggregates results from multiple query variants
3. **Reranking**: Improves precision with multiple strategies
4. **Semantic Caching**: 10-100x speedup for repeated queries
5. **Adaptive Strategy**: Automatically selects best approach per query

**Design Decisions**:
- Decorator pattern for adding features to base pipeline
- Template method pattern for query workflow
- Strategy pattern for reranking methods

### 3. Vector Store (`vector_store.py`)

**Purpose**: Semantic search using embeddings

**Technology**: ChromaDB (local vector database)

**Design Decisions**:
- Wrapper around ChromaDB for abstraction
- Supports collection management (create, delete, get)
- Batch embedding generation for efficiency
- Metadata filtering support

**Trade-offs**:
- ✅ Local storage (privacy, no external dependencies)
- ✅ Persistent (survives restarts)
- ❌ Single-machine only (no distributed scaling)

### 4. BM25 Search (`bm25.py`)

**Purpose**: Keyword-based exact matching

**Technology**: rank-bm25 library

**Design Decisions**:
- Keeps corpus in memory for fast access
- Supports multiple documents
- Configurable parameters (k1, b)

**Why BM25?**
- Complements semantic search (exact vs. conceptual)
- Handles rare terms well (important for legal citations)
- Industry standard for keyword search

### 5. Hybrid Search (`hybrid_search.py`)

**Purpose**: Combine vector and BM25 results

**Algorithm**: Weighted linear combination with normalized scores

```
final_score = α * vector_score + (1 - α) * bm25_score
```

**Design Decisions**:
- Configurable alpha parameter (0.0 to 1.0)
- Score normalization for fair combination
- Deduplication of results

**Alpha Tuning**:
- `α = 0.7`: Semantic queries (concepts, themes)
- `α = 0.3`: Specific queries (names, numbers, articles)
- `α = 0.5`: Balanced approach (default)

### 6. Chunker (`chunker.py`)

**Purpose**: Split documents into searchable units

**Strategies**:

1. **Hierarchical** (default):
   - Preserves document structure (sections, subsections)
   - Best for policy documents with clear hierarchy
   - Maintains context boundaries

2. **Fixed-size**:
   - Chunks of exact size with overlap
   - Simple and predictable
   - May break semantic boundaries

3. **Semantic**:
   - Respects sentence and paragraph boundaries
   - Better for readability
   - Variable chunk sizes

4. **Hybrid**:
   - Combines hierarchical + semantic
   - Best of both worlds
   - More complex

**Design Decisions**:
- Strategy pattern for easy extension
- Configurable chunk size and overlap
- Metadata preservation (source, page, section)

### 7. Embeddings (`embeddings.py`)

**Purpose**: Generate text embeddings

**Technology**: sentence-transformers

**Supported Models**:
- `all-MiniLM-L6-v2` (default): Fast, lightweight (80MB)
- `all-mpnet-base-v2`: Higher quality, slower (420MB)
- `paraphrase-multilingual-MiniLM-L12-v2`: Multilingual

**Design Decisions**:
- Local models (privacy, no API calls)
- Caching for batch operations
- Model lazy-loading (only load when needed)

### 8. PDF Parser (`pdf_parser.py`)

**Purpose**: Extract text and structure from PDFs

**Features**:
- Text extraction with page numbers
- Section detection (headers, subsections)
- Metadata extraction

**Design Decisions**:
- Uses PyPDF2 for broad compatibility
- Structure detection via regex patterns
- Fallback to plain text if structure detection fails

### 9. Query Expansion (`query_expansion.py`)

**Purpose**: Generate query variants to improve recall

**Techniques**:
- Synonym replacement
- Abbreviation expansion
- Word reordering
- Domain-specific variations

**Design Decisions**:
- LLM-based generation (context-aware)
- Caching to reduce API calls
- Configurable number of variants

### 10. Reranker (`reranker.py`)

**Purpose**: Improve precision of retrieved results

**Strategies**:
1. **Hybrid**: Combines multiple signals
2. **Diversity**: Ensures result variety
3. **Combined**: Best of hybrid + diversity
4. **Adaptive**: Automatically selects strategy

**Design Decisions**:
- Strategy pattern for flexibility
- Configurable number of final results
- Multiple ranking signals (relevance, diversity, coverage)

### 11. Cache (`cache.py`)

**Purpose**: Speed up repeated queries

**Types**:
1. **Exact Cache**: Exact query matching
2. **Semantic Cache**: Similarity-based matching

**Design Decisions**:
- LRU eviction policy
- Configurable TTL
- Vector-based semantic similarity

### 12. Evaluation (`evaluation.py`)

**Purpose**: Measure retrieval quality

**Metrics**:
- Precision@K
- Recall@K
- F1@K
- MRR (Mean Reciprocal Rank)
- NDCG (Normalized Discounted Cumulative Gain)
- MAP (Mean Average Precision)

**Design Decisions**:
- Relevance-based metrics
- Supports multiple cutoff points (K=1, 3, 5, 10)
- Batch evaluation support

### 13. Filters (`filters.py`)

**Purpose**: Metadata-based filtering

**Supported Filters**:
- Source document
- Page range
- Section
- Word count
- Custom metadata

**Design Decisions**:
- Composable filter conditions
- Applied before search (efficiency)
- Type-safe filter operations

## Data Flow

### Indexing Flow

```
1. PDF Documents
   ↓
2. PDF Parser (extract text + structure)
   ↓
3. Chunker (split into chunks)
   ↓
4. Embeddings (generate vectors)
   ↓
5. Vector Store (store in ChromaDB)
   ↓
6. BM25 (build keyword index)
   ↓
7. Indexed (ready for query)
```

### Query Flow

```
1. User Query
   ↓
2. Query Expansion (generate variants)
   ↓
3. Multi-Query Retrieval (parallel search)
   ├─→ Vector Search (semantic)
   └─→ BM25 Search (keyword)
   ↓
4. Hybrid Search (combine results)
   ↓
5. Reranker (improve precision)
   ↓
6. Cache (store for future)
   ↓
7. Return Results
```

## Technology Choices

### Why ChromaDB?
- ✅ Local and open-source
- ✅ Built-in embedding support
- ✅ Metadata filtering
- ✅ Easy integration
- ❌ Limited to single machine

### Why sentence-transformers?
- ✅ Local models (privacy)
- ✅ No API costs
- ✅ High quality embeddings
- ✅ Active community
- ❌ Requires GPU for best performance

### Why CamelAI?
- ✅ Agent framework designed for AI systems
- ✅ Built-in support for RAG
- ✅ Modular and extensible
- ✅ Good documentation
- ❌ Relatively new (less mature)

## Performance Considerations

### Indexing Performance
- **Chunking**: Dominated by PDF parsing (~100-200ms per page)
- **Embedding**: ~50-100ms per chunk (CPU-bound)
- **Storage**: ~10-50ms per chunk (ChromaDB write)

**Optimization Strategies**:
- Batch embedding generation
- Parallel PDF parsing
- Lazy loading of models

### Query Performance
- **Vector Search**: ~50-100ms (ChromaDB)
- **BM25 Search**: ~10-50ms (in-memory)
- **Hybrid Combination**: ~5-10ms
- **Reranking**: ~50-200ms (depends on strategy)

**Optimization Strategies**:
- Semantic caching (10-100x speedup)
- Query result pagination
- Limit chunk count

### Memory Usage
- **Embeddings**: ~80-420MB per model
- **Vector Store**: ~75-300KB per document
- **BM25 Index**: ~5-20MB per document
- **Cache**: Configurable (default: 1000 queries)

## Scalability Limitations

### Current Limitations
1. **Single-machine only**: ChromaDB doesn't support distributed mode
2. **Memory-bound BM25**: Entire corpus in memory
3. **No streaming**: Full document must be loaded
4. **Synchronous operations**: No async support

### Potential Improvements
1. **Distributed vector store**: Replace ChromaDB with Weaviate/Milvus
2. **Streaming chunking**: Process large documents in chunks
3. **Async operations**: Add async/await support
4. **Horizontal scaling**: Multiple indexer instances

## Security Considerations

### Current Security
1. ✅ Local processing (no data leaves the machine)
2. ✅ No external API calls for embeddings
3. ✅ User-controlled document access
4. ⚠️ OpenAI API key stored in environment variable

### Recommendations
1. Add API key encryption
2. Implement rate limiting
3. Add input sanitization
4. Audit logging for queries

## Testing Strategy

### Unit Tests
- Individual component testing (mocked dependencies)
- Edge case coverage
- Parameter validation

### Integration Tests
- End-to-end workflow testing
- Real document processing
- Performance benchmarking

### Evaluation Tests
- Quality metrics (precision, recall, F1)
- A/B testing for strategies
- Regression testing

## Future Enhancements

### Planned Features
1. Multi-modal support (images, tables)
2. Cross-lingual retrieval
3. Real-time document updates
4. Collaborative filtering
5. Query suggestions

### Research Directions
1. LLM-based reranking
2. Knowledge graph integration
3. Few-shot learning for adaptation
4. Active learning for feedback
5. Federated learning for privacy

## Contributing Guidelines

When modifying the architecture:

1. **Maintain separation of concerns**: Each module should have a single responsibility
2. **Use dependency injection**: Pass dependencies as parameters, don't hardcode
3. **Write tests**: Add tests for new functionality
4. **Document changes**: Update this file for architectural changes
5. **Performance testing**: Benchmark before and after optimization

## References

- [RAG Paper](https://arxiv.org/abs/2005.11401)
- [BM25 Algorithm](https://en.wikipedia.org/wiki/Okapi_BM25)
- [sentence-transformers](https://www.sbert.net/)
- [ChromaDB Docs](https://docs.trychroma.com/)
- [CamelAI](https://www.camel-ai.org/)
