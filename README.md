# eco-policy-agent

RAG (Retrieval-Augmented Generation) system for querying economy and policy documents using CamelAI.

## Overview

This project implements a complete RAG pipeline for analyzing policy documents, particularly trade agreements and economic policies. It combines:

- **Semantic Search**: Vector-based similarity search using sentence-transformers
- **Keyword Search**: BM25 algorithm for exact term matching
- **Hybrid Retrieval**: Combines both approaches for optimal results
- **CamelAI Agent**: Intelligent question answering with context awareness
- **Structure-Aware Processing**: Preserves document hierarchy for better retrieval

## Features

### Core Features
- 📄 **PDF Parsing**: Automatic structure detection from policy documents
- 🔪 **Hierarchical Chunking**: Multiple strategies (hierarchical, fixed-size, semantic, hybrid)
- 🔍 **Hybrid Search**: Combines vector similarity + BM25 for better recall
- 🤖 **CamelAI Integration**: Intelligent agent with policy analysis expertise
- 💾 **Local Embeddings**: Privacy-focused local models (sentence-transformers)
- 🌐 **Web UI**: Multi-database Streamlit interface with annotations and query history
- 🎯 **Configurable**: Tunable parameters for different use cases
- 🧪 **Well-Tested**: Comprehensive tests and evaluation scripts

### Enhanced Features
- 🚀 **Query Expansion**: Handles vocabulary mismatch with synonyms and abbreviations
- 🔄 **Multi-Query Retrieval**: Aggregates results from query variants for comprehensive search
- 📊 **Result Reranking**: Improves precision with adaptive reranking strategies
- 💨 **Semantic Caching**: 10-100x faster for repeated/paraphrased queries
- 🎯 **Adaptive Strategy**: Automatically selects best approach per query type
- 🔍 **Metadata Filters**: Advanced filtering by source, page, section, word count, etc.
- 📈 **Evaluation Metrics**: Comprehensive IR metrics (Precision, Recall, F1, MRR, NDCG, MAP)
- ⚙️ **Configuration Presets**: 7 ready-to-use configurations for different scenarios

## Architecture

```
PDF Documents → Parser → Chunker → Embeddings → Vector Store (ChromaDB)
                                                        ↓
                                              BM25 Keyword Index
                                                        ↓
                                          EnsembleRetriever (Hybrid)
                                                        ↓
                                    Query Expansion / Multi-Query (optional)
                                                        ↓
                                         Reranker (optional, via LCEL)
                                                        ↓
                                              Policy Agent (CamelAI)
                                                        ↓
                                              Context-Aware Answers
```

## Prerequisites

- Python 3.12 or higher
- [uv](https://github.com/astral-sh/uv) package manager
- An LLM API key (Zhipu AI, OpenAI, or Google Gemini) for answer generation; retrieval works without one

## Installation

### Install uv (if not already installed)

```bash
pip install uv
```

### Install the project

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install dependencies
uv sync

# Set up an LLM API key (at least one required for answer generation)
export ZHIPU_API_KEY="your-zhipu-key"       # Zhipu GLM models (default)
export OPENAI_API_KEY="your-openai-key"     # OpenAI GPT models
export GOOGLE_API_KEY="your-google-key"     # Google Gemini models
```

### Run the Streamlit web app

```bash
uv run streamlit run src/eco_policy_agent/web_app.py
```

The web app lets you create and manage multiple databases, upload PDFs, run queries with annotation support, and generate AI answers — all in the browser. API keys can be entered directly in the app sidebar or read from environment variables.

## Quick Start

### 1. Index Documents

```bash
# Index all PDFs from data/raw/
uv run eco-policy-agent index

# Index specific files
uv run eco-policy-agent index -i document1.pdf document2.pdf

# Custom chunking strategy
uv run eco-policy-agent index --chunking-strategy semantic --chunk-size 512

# Force re-index already-indexed documents
uv run eco-policy-agent index --force-reindex
```

### 2. Query Documents

```bash
# Single query (uses Zhipu GLM-4-Air by default)
uv run eco-policy-agent query "What are the data protection provisions?"

# Use a specific LLM
uv run eco-policy-agent query "digital trade" --model-platform OPENAI --model-type GPT_4O

# Use a specific search method
uv run eco-policy-agent query "Article 15" --search-method bm25

# Print context/search explanation instead of an LLM answer
uv run eco-policy-agent query "digital trade" --explain

# Interactive mode
uv run eco-policy-agent interactive
```

**Available model platforms:** `ZHIPU`, `OPENAI`

**Available model types:**
- Zhipu: `GLM_4_AIR` (default), `GLM_4`, `GLM_3_TURBO`, `GLM_4_PLUS`, `GLM_4_AIRX`
- OpenAI: `GPT_4O`, `GPT_4O_MINI`, `GPT_3_5_TURBO`

**Interactive mode commands:** `/stats`, `/alpha <value>`, `/compare <question>`, `/quit`

### 3. System Statistics

```bash
uv run eco-policy-agent stats
```

## Usage Examples

### Python API

#### Basic Pipeline

```python
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent
from camel.types import ModelType, ModelPlatformType

# Initialize pipeline
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
    hybrid_alpha=0.5,
)

# Index documents
pipeline.index_documents(["data/raw/agreement.pdf"])

# Query the system
agent = PolicyDocumentAgent(
    rag_pipeline=pipeline,
    model_type=ModelType.GLM_4_AIR,
    model_platform=ModelPlatformType.ZHIPU,
)
answer = agent.query("What are the dispute resolution mechanisms?")
print(answer)
```

#### Enhanced Pipeline

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
    use_query_expansion=True,
    use_multi_query=False,
    use_reranking=True,
    reranking_strategy="adaptive",  # "hybrid" | "diversity" | "combined" | "adaptive"
    use_cache=True,
    cache_type="semantic",           # "semantic" | "exact"
)

pipeline.index_documents(["data/raw/agreement.pdf"])

# Standard query
results = pipeline.query("What are the data protection requirements?")

# Query with explanation of features used
details = pipeline.query_with_explanation("digital trade", top_k=5)

# Compare five retrieval strategies side by side
comparison = pipeline.compare_strategies("digital trade")
```

#### Using Presets

```python
from eco_policy_agent.rag.presets import (
    BALANCED, FAST_PERFORMANCE, HIGH_QUALITY,
    DOMAIN_SPECIFIC, KEYWORD_FOCUSED, SEMANTIC_FOCUSED, MINIMAL,
)
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline(**BALANCED.settings)
```

#### LCEL Integration

`RAGPipeline` exposes LangChain-compatible LCEL runnables:

```python
# Retrieve documents as a runnable
retriever = pipeline.as_langchain_retriever(method="hybrid")

# Build a full RAG chain with your own LLM
from langchain_openai import ChatOpenAI
llm = ChatOpenAI(model="gpt-4o")
rag_chain = pipeline.build_rag_chain(llm, method="hybrid", top_k=5)
answer = rag_chain.invoke("What is the digital trade scope?")
```

#### Multi-Database Manager

```python
from eco_policy_agent.rag.database_manager import DatabaseManager

manager = DatabaseManager(base_path="data/databases")

# Create a named database
config = manager.create_database(
    name="US-Japan Trade Agreement",
    embedding_model="all-MiniLM-L6-v2",
    chunking_strategy="hierarchical",
    chunk_size=512,
    chunk_overlap=50,
    use_enhanced=True,
)

# List all databases
for db in manager.list_databases():
    print(db.name, db.db_id)
```

## Project Structure

```
eco-policy-agent/
├── src/eco_policy_agent/
│   ├── rag/                      # RAG system components
│   │   ├── pipeline.py           # Base RAG pipeline (LCEL chains)
│   │   ├── enhanced_pipeline.py  # Enhanced pipeline with expansion/rerank/cache
│   │   ├── chunker.py            # Chunking strategies
│   │   ├── embeddings.py         # Embedding model wrapper
│   │   ├── vector_store.py       # ChromaDB vector store
│   │   ├── bm25.py               # BM25 keyword index
│   │   ├── hybrid_search.py      # Legacy hybrid search utility
│   │   ├── database_manager.py   # Multi-database management
│   │   ├── query_expansion.py    # Query expansion & multi-query
│   │   ├── reranker.py           # Reranking strategies
│   │   ├── cache.py              # Exact and semantic query cache
│   │   ├── presets.py            # Pipeline configuration presets
│   │   ├── filters.py            # Metadata filters
│   │   └── evaluation.py         # IR evaluation metrics
│   ├── agents/
│   │   └── policy_agent.py       # CamelAI policy document agent
│   ├── utils/
│   │   └── pdf_parser.py         # Structure-aware PDF parser
│   ├── web_app.py                # Streamlit multi-database UI
│   └── cli.py                    # CLI entry point
├── tests/
│   ├── test_rag_system.py        # Unit tests
│   ├── test_basic_functionality.py  # Integration smoke tests
│   ├── test_evaluation.py        # Quality evaluation (requires --pdf)
│   └── e2e/                      # End-to-end tests
├── examples/
│   ├── complete_workflow.py      # Full workflow without LLM
│   ├── enhanced_features_demo.py # Enhanced retrieval demo
│   └── run_australia_singapore.ipynb  # Jupyter notebook example
├── data/
│   ├── raw/                      # Place source PDFs here
│   └── databases/                # Per-database storage (web app)
│       ├── registry.json
│       └── {db_id}/              # config, chroma_db, bm25_index, history
└── pyproject.toml
```

## Configuration

### Chunking Strategies

| Strategy | Description |
|---|---|
| `hierarchical` (default) | Operates section-by-section, preserving document structure |
| `fixed_size` | Fixed character chunks with overlap; fast and predictable |
| `semantic` | Respects sentence and paragraph boundaries |
| `hybrid` | Hierarchical + semantic combined |

### Search Methods

| Method | Description |
|---|---|
| `hybrid` (default) | EnsembleRetriever combining vector + BM25 |
| `vector` | Pure semantic similarity via ChromaDB |
| `bm25` | Pure keyword search |

### Hybrid Alpha

`hybrid_alpha` controls the vector vs. BM25 weighting in the ensemble retriever:

```python
pipeline.set_hybrid_alpha(0.7)  # semantic-heavy (concepts, themes)
pipeline.set_hybrid_alpha(0.3)  # keyword-heavy (names, article numbers)
pipeline.set_hybrid_alpha(0.5)  # balanced (default)
```

### Reranking Strategies

| Strategy | Description |
|---|---|
| `adaptive` (default) | Auto-selects based on query characteristics |
| `hybrid` | Weighted blend: relevance score + keyword coverage + length |
| `diversity` | MMR-based for diverse, non-redundant results |
| `combined` | Applies hybrid scoring then diversity filtering |

### Configuration Presets

| Preset | Name | Best For |
|---|---|---|
| `BALANCED` | `balanced` | General use (recommended starting point) |
| `FAST_PERFORMANCE` | `fast_performance` | Speed-critical applications |
| `HIGH_QUALITY` | `high_quality` | Maximum retrieval quality |
| `DOMAIN_SPECIFIC` | `domain_specific` | Policy and legal documents (BM25-biased) |
| `KEYWORD_FOCUSED` | `keyword_focused` | Article/clause lookups |
| `SEMANTIC_FOCUSED` | `semantic_focused` | Conceptual/thematic questions |
| `MINIMAL` | `minimal` | Baseline RAG without enhanced features |

### Embedding Models

| Model | Size | Notes |
|---|---|---|
| `all-MiniLM-L6-v2` (default) | ~80 MB | Fast, lightweight |
| `all-mpnet-base-v2` | ~420 MB | Higher quality, slower |
| `paraphrase-multilingual-MiniLM-L12-v2` | ~470 MB | Multilingual support |

## Development

### Adding Dependencies

```bash
uv add <package-name>
```

### Running Tests

```bash
# Unit tests
uv run pytest tests/test_rag_system.py -v

# Integration smoke tests
uv run pytest tests/test_basic_functionality.py -v

# Quality evaluation (requires a PDF)
uv run python tests/test_evaluation.py --pdf data/raw/document.pdf
```

### Code Quality

```bash
uv run mypy src/
uv run ruff check src/
```

## Performance

Typical performance on CPU (single 20-page PDF):

- **Indexing**: ~30-60 seconds
- **Query latency**: ~150ms (hybrid search)
- **Answer generation**: ~2-5 seconds (depends on LLM)
- **Cached query**: ~1-5ms (exact cache) / ~50ms (semantic cache)

Storage per database:
- ~75-300 KB for vector embeddings
- ~50-200 chunks per 20-page PDF

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## References

- **CamelAI**: Agent framework for multi-agent AI systems
- **ChromaDB**: Open-source vector database
- **LangChain**: LCEL chains, retrievers, and integrations
- **sentence-transformers**: Pretrained embedding models
- **rank-bm25**: BM25 keyword search implementation

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
